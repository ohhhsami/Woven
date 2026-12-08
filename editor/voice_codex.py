"""Ramble's live voice on a ChatGPT plan, through Codex.

The OpenAI voice engine needs an API key. Codex signed in with ChatGPT can open
the same kind of WebRTC voice call on the plan instead, through its app-server
(`thread/realtime/start`, protocol v3). That protocol differs from the
Realtime API in one way that shapes everything here: the voice model takes no
function tools. It hands each request it hears to the CLIENT ("delegation"),
and Codex answers it with a turn on its thread. So Ramble's board tools are
declared as the thread's `dynamicTools`; Codex calls them with the server
request `item/tool/call`, and this module relays each call to the page, which
runs it on the canvas and posts the result back. Codex then reports the result
to the voice model, which speaks it.

One session = one `codex app-server` process with one ephemeral thread (never
listed in the ChatGPT app). The page holds the audio and the data channel; the
daemon only trades the SDP and carries tool calls, over long-polls (no SSE).

Routes (wired in serve.py):
  POST /__voice/codex/session      {sdp, instructions, voicePrompt, tools, model?}
                                   -> {ok, id, sdp, model}
  GET  /__voice/codex/events?id=&since=  -> {ok, events, next, closed}
  POST /__voice/codex/tool_result  {id, callId, result}
  POST /__voice/codex/context      {id, text}   (fresh facts for the thread)
  POST /__voice/codex/stop         {id}

Python 3.9 safe (the daemon's floor).
"""
import json
import os
import queue
import subprocess
import tempfile
import threading
import time
import uuid

MAX_SESSIONS = 2          # a reload can leave one behind for a few seconds
POLL_IDLE_S = 45          # no events poll this long = the page is gone
POLL_WAIT_S = 20          # one long-poll holds at most this long
TOOL_TIMEOUT_S = 120      # an unanswered tool call fails back to Codex
START_TIMEOUT_S = 40      # SDP answer after thread/realtime/start
MAX_TOOLS = 64
MAX_EVENTS = 400          # kept per session for late polls

_sessions = {}
_lock = threading.Lock()


class VoiceError(Exception):
    def __init__(self, message, status=400, needs_login=False):
        Exception.__init__(self, message)
        self.status = status
        self.needs_login = needs_login


def _empty_cwd():
    """A folder with nothing in it: Codex reads AGENTS.md and project files
    from its cwd, none of which a whiteboard turn should carry."""
    path = os.path.join(tempfile.gettempdir(), "woven-codex-voice")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


class CodexVoice:
    def __init__(self, binary, env):
        self.id = uuid.uuid4().hex[:16]
        self.thread_id = None
        self.model = None
        self.closed = False
        self.close_reason = ""
        self.last_poll = time.time()
        self._responses = {}
        self._rlock = threading.Lock()
        self._wlock = threading.Lock()
        self._cond = threading.Condition()
        self._events = []          # (seq, event)
        self._seq = 0
        self._tools = {}           # callId -> (rpc id, deadline)
        self._sdp = queue.Queue(maxsize=4)
        self.proc = subprocess.Popen([binary, "app-server"], cwd=_empty_cwd(), env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
        threading.Thread(target=self._read, daemon=True).start()

    # ── JSON-RPC over stdio ───────────────────────────────────────────────
    def _write(self, packet):
        with self._wlock:
            self.proc.stdin.write((json.dumps(packet) + "\n").encode("utf-8"))
            self.proc.stdin.flush()

    def request(self, method, params, timeout=30):
        key = uuid.uuid4().hex
        box = queue.Queue(maxsize=1)
        with self._rlock:
            self._responses[key] = box
        try:
            self._write({"id": key, "method": method, "params": params})
            try:
                frame = box.get(timeout=timeout)
            except queue.Empty:
                raise VoiceError("Codex did not answer %s in time" % method, 504)
            if "error" in frame:
                err = frame["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                raise VoiceError("Codex refused %s: %s" % (method, str(msg)[:300]), 502)
            return frame.get("result") or {}
        finally:
            with self._rlock:
                self._responses.pop(key, None)

    def _read(self):
        try:
            for line in self.proc.stdout:
                try:
                    frame = json.loads(line)
                except ValueError:
                    continue
                if "id" in frame and "method" not in frame:
                    with self._rlock:
                        box = self._responses.get(frame["id"])
                    if box:
                        box.put(frame)
                elif "id" in frame:
                    self._server_request(frame)
                else:
                    self._notification(frame.get("method") or "", frame.get("params") or {})
        except Exception:
            pass
        finally:
            with self._rlock:
                boxes = list(self._responses.values())
            for box in boxes:
                try:
                    box.put_nowait({"error": {"message": "Codex closed"}})
                except queue.Full:
                    pass
            try:
                self._sdp.put_nowait({"error": "Codex closed before the call was answered"})
            except queue.Full:
                pass
            self._finish("codex-exited")

    def _server_request(self, frame):
        method = frame.get("method") or ""
        params = frame.get("params") or {}
        if method == "item/tool/call":
            call_id = str(params.get("callId") or uuid.uuid4().hex)
            with self._cond:
                self._tools[call_id] = (frame["id"], time.time() + TOOL_TIMEOUT_S)
            self._push({"type": "tool", "callId": call_id, "name": params.get("tool") or "",
                        "args": params.get("arguments") if isinstance(params.get("arguments"), dict) else {}})
            return
        # The thread is a whiteboard hand: no shell, no file edits, no forms.
        if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval",
                      "execCommandApproval", "applyPatchApproval"):
            self._write({"id": frame["id"], "result": {"decision": "decline"}})
        elif method == "item/permissions/requestApproval":
            self._write({"id": frame["id"], "result": {"permissions": {}}})
        elif method == "mcpServer/elicitation/request":
            self._write({"id": frame["id"], "result": {"action": "decline"}})
        else:
            self._write({"id": frame["id"], "error": {"code": -32601, "message": "Unsupported client request"}})

    def _notification(self, method, params):
        if method == "thread/realtime/sdp":
            try:
                self._sdp.put_nowait({"sdp": params.get("sdp") or ""})
            except queue.Full:
                pass
        elif method == "thread/realtime/error":
            msg = str(params.get("message") or "Codex voice error")
            try:
                parsed = json.loads(msg)
                msg = ((parsed.get("error") or {}).get("message") or msg) if isinstance(parsed, dict) else msg
            except ValueError:
                pass
            try:
                self._sdp.put_nowait({"error": msg})
            except queue.Full:
                pass
            self._push({"type": "error", "message": msg[:400]})
        elif method == "thread/realtime/closed":
            reason = str(params.get("reason") or "")
            self._push({"type": "closed", "reason": reason})
            self._finish(reason or "closed")
        elif method == "turn/started":
            self._push({"type": "working", "on": True})
        elif method == "turn/completed":
            self._push({"type": "working", "on": False})

    # ── events for the page ───────────────────────────────────────────────
    def _push(self, event):
        with self._cond:
            self._seq += 1
            self._events.append((self._seq, event))
            if len(self._events) > MAX_EVENTS:
                del self._events[: len(self._events) - MAX_EVENTS]
            self._cond.notify_all()

    def poll(self, since, wait=POLL_WAIT_S):
        self.last_poll = time.time()
        end = time.time() + max(0.0, min(float(wait), POLL_WAIT_S))
        with self._cond:
            while True:
                out = [dict(e, seq=s) for s, e in self._events if s > since]
                if out or self.closed:
                    break
                left = end - time.time()
                if left <= 0:
                    break
                self._cond.wait(min(left, 1.0))
            nxt = self._seq
        self.last_poll = time.time()
        return {"ok": True, "events": out, "next": nxt, "closed": self.closed,
                "reason": self.close_reason if self.closed else ""}

    # ── start / tools / stop ──────────────────────────────────────────────
    def start(self, sdp, instructions, voice_prompt, tools, model=None, effort="low"):
        self.request("initialize", {"clientInfo": {"name": "woven-ramble", "version": "1.0"},
                                    "capabilities": {"experimentalApi": True}})
        self._write({"method": "initialized"})
        acct = (self.request("account/read", {}) or {}).get("account") or {}
        kind = acct.get("type") if isinstance(acct, dict) else None
        if kind != "chatgpt":
            raise VoiceError(
                "Codex is not signed in with a ChatGPT account. Sign Codex in with ChatGPT"
                " to use the ChatGPT plan voice." if not kind else
                "Codex is signed in with an API key, not a ChatGPT plan. Use OpenAI voice instead.",
                400, needs_login=True)
        if not model:
            listed = (self.request("model/list", {}) or {}).get("data") or []
            for m in listed:
                if isinstance(m, dict) and m.get("isDefault"):
                    model = m.get("id") or m.get("model")
                    break
        self.model = model
        params = {
            "ephemeral": True,
            "cwd": _empty_cwd(),
            "sandbox": "read-only",
            "approvalPolicy": "never",
            "environments": [],
            "baseInstructions": instructions,
            "dynamicTools": tools,
            "config": {"model_reasoning_effort": effort},
        }
        if model:
            params["model"] = model
        res = self.request("thread/start", params)
        self.thread_id = ((res or {}).get("thread") or {}).get("id")
        if not self.thread_id:
            raise VoiceError("Codex did not start a thread", 502)
        self.request("thread/realtime/start", {
            "threadId": self.thread_id,
            "version": "v3",
            "outputModality": "audio",
            "transport": {"type": "webrtc", "sdp": sdp},
            "prompt": voice_prompt,
            "includeStartupContext": False,
        })
        try:
            got = self._sdp.get(timeout=START_TIMEOUT_S)
        except queue.Empty:
            raise VoiceError("Codex did not answer the voice call in time", 504)
        if got.get("error"):
            raise VoiceError("Codex voice refused the call: " + str(got["error"])[:300], 502)
        return got.get("sdp") or ""

    def tool_result(self, call_id, result):
        with self._cond:
            entry = self._tools.pop(call_id, None)
        if not entry:
            return False
        res = dict(result) if isinstance(result, dict) else {"result": result}
        image = res.pop("image", None)
        caption = res.pop("imageCaption", None)
        items = [{"type": "inputText", "text": json.dumps(res)[:60000]}]
        if isinstance(image, str) and image.startswith("data:image/"):
            if caption:
                items.append({"type": "inputText", "text": str(caption)[:500]})
            items.append({"type": "inputImage", "imageUrl": image})
        self._write({"id": entry[0], "result": {"success": not res.get("error"), "contentItems": items}})
        return True

    def add_context(self, text):
        """Fresh facts (the prototype list arriving late) for the thread's
        next turns. The voice model's own instructions are fixed at start."""
        if not self.thread_id or not text:
            return
        self.request("thread/inject_items", {"threadId": self.thread_id, "items": [{
            "type": "message", "role": "developer",
            "content": [{"type": "input_text", "text": str(text)[:8000]}],
        }]})

    def expire_tools(self):
        now = time.time()
        with self._cond:
            late = [(cid, rid) for cid, (rid, dl) in self._tools.items() if dl < now]
            for cid, _ in late:
                self._tools.pop(cid, None)
        for _, rid in late:
            try:
                self._write({"id": rid, "result": {"success": False, "contentItems": [
                    {"type": "inputText", "text": '{"error":"the board did not answer in time"}'}]}})
            except Exception:
                pass

    def _finish(self, reason):
        with self._cond:
            if self.closed:
                return
            self.closed = True
            self.close_reason = reason
            self._cond.notify_all()

    def stop(self, reason="requested"):
        if self.thread_id and self.proc.poll() is None:
            try:
                self.request("thread/realtime/stop", {"threadId": self.thread_id}, timeout=3)
            except Exception:
                pass
        self._finish(reason)
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except Exception:
                pass


# ── registry ──────────────────────────────────────────────────────────────

def _reaper():
    while True:
        time.sleep(5)
        with _lock:
            items = list(_sessions.items())
        now = time.time()
        for sid, s in items:
            s.expire_tools()
            if s.closed or now - s.last_poll > POLL_IDLE_S:
                with _lock:
                    _sessions.pop(sid, None)
                s.stop("page-gone" if not s.closed else s.close_reason)


_reaper_started = False


def _ensure_reaper():
    global _reaper_started
    with _lock:
        if _reaper_started:
            return
        _reaper_started = True
    threading.Thread(target=_reaper, daemon=True).start()


def _clean_tools(raw):
    out = []
    for t in (raw or [])[:MAX_TOOLS]:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        out.append({"type": "function", "name": str(t["name"])[:64],
                    "description": str(t.get("description") or "")[:2000],
                    "inputSchema": t.get("inputSchema") or t.get("parameters") or {"type": "object", "properties": {}}})
    return out


def start_session(body, binary, env):
    """Start a voice call; returns {ok, id, sdp, model}. Raises VoiceError."""
    if not binary:
        raise VoiceError("Codex is not installed. Install Codex and sign in with ChatGPT to use this voice.",
                         400, needs_login=True)
    sdp = str(body.get("sdp") or "")
    if not sdp.startswith("v=0") or len(sdp) > 20000:
        raise VoiceError("missing or invalid SDP offer")
    instructions = str(body.get("instructions") or "")[:24000]
    voice_prompt = str(body.get("voicePrompt") or "")[:8000]
    tools = _clean_tools(body.get("tools"))
    model = str(body.get("model") or "").strip() or None
    if model and not all(c.isalnum() or c in ".-_" for c in model):
        raise VoiceError("invalid model id")
    _ensure_reaper()
    with _lock:
        extra = list(_sessions.values())[: max(0, len(_sessions) - MAX_SESSIONS + 1)]
    for old in extra:
        stop_session(old.id)
    s = CodexVoice(binary, env)
    try:
        answer = s.start(sdp, instructions, voice_prompt, tools, model)
    except Exception:
        s.stop("failed")
        raise
    with _lock:
        _sessions[s.id] = s
    return {"ok": True, "id": s.id, "sdp": answer, "model": s.model}


def get(sid):
    with _lock:
        return _sessions.get(str(sid or ""))


def stop_session(sid):
    with _lock:
        s = _sessions.pop(str(sid or ""), None)
    if s:
        s.stop("requested")
    return bool(s)


def stop_all():
    with _lock:
        items = list(_sessions.values())
        _sessions.clear()
    for s in items:
        s.stop("daemon-exit")

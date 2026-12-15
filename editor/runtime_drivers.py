"""Persistent CLI transports. No model call is retried after an ambiguous send.

Each driver owns one process and exposes a byte stream of normalized events to
the existing run reader. Legacy exec/run paths remain selectable at spawn time.
"""
import base64
import io
import json
import os
import queue
import re
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid

import run_plan


class EventStream:
    def __init__(self):
        self.queue = queue.Queue()
        self.closed = False

    def emit(self, event):
        if not self.closed:
            self.queue.put((json.dumps({"type": "woven_event", "event": event}) + "\n").encode())

    def close(self):
        self.closed = True
        self.queue.put(None)

    def __iter__(self):
        while True:
            value = self.queue.get()
            if value is None:
                return
            yield value


class InputStream:
    closed = False

    def __init__(self, driver):
        self.driver = driver

    def write(self, raw):
        frame = json.loads(raw)
        parts = (frame.get("message") or {}).get("content") or []
        if any(p.get("type") != "text" for p in parts):
            raise ValueError("use the runtime approval channel for tool responses")
        self.driver.send_user("\n".join(p.get("text", "") for p in parts))

    def flush(self):
        pass

    def close(self):
        self.closed = True


class ProcessDriver:
    """Process ownership is independent of whether a turn is accepting input."""
    mode = ""
    steerable = False

    def __init__(self):
        self.stdout = EventStream()
        self.stdin = InputStream(self)
        self.session_id = None
        self.turn_id = None
        self.children = {}
        self.send_lock = threading.Lock()

    @property
    def pid(self):
        return self.proc.pid

    @property
    def returncode(self):
        return self.proc.returncode

    def poll(self):
        return self.proc.poll()

    def wait(self, timeout=None):
        return self.proc.wait(timeout=timeout)

    def terminate(self):
        self.proc.terminate()

    def kill(self):
        self.proc.kill()

    def send_signal(self, sig):
        self.proc.send_signal(sig)

    def emit(self, event):
        self.stdout.emit(event)

    def start(self, text):
        def work():
            try:
                self.send_user(text)
            except Exception as error:
                self.emit({"type": "error", "message": "Runtime start failed: " + str(error)[:500]})
                self.terminate()
        threading.Thread(target=work, daemon=True).start()


class MissingCodexRollout(RuntimeError):
    """Codex rejected thread/resume before a turn could be sent."""


class CodexDriver(ProcessDriver):
    mode = "app-server"
    steerable = True
    refresh_delays = (1, 2, 4)

    def __init__(self, binary, config_args, cwd, env, model=None, session_id=None, discovery=False, ephemeral=False):
        super().__init__()
        self.model, self.cwd = model, cwd
        self.responses, self.response_lock, self.write_lock = {}, threading.Lock(), threading.Lock()
        self.completed_turns = set()
        self.refresh_lock = threading.Lock()
        self.refresh_timeout = threading.Event()
        self.refresh_running = False
        self.proc = subprocess.Popen([binary, "app-server", *config_args], cwd=cwd, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.stderr = self.proc.stderr
        threading.Thread(target=self._read, daemon=True).start()
        try:
            info = self.request("initialize", {"clientInfo": {"name": "woven", "version": "1.0"},
                "capabilities": {"experimentalApi": False}})
            self._write({"method": "initialized"})
            if discovery:
                return
            params = {"cwd": cwd, "sandbox": "danger-full-access", "approvalPolicy": "never"}
            if model:
                params["model"] = model
            if ephemeral and not session_id:
                params["ephemeral"] = True
            if session_id:
                params["threadId"] = session_id
            result = self.request("thread/resume" if session_id else "thread/start", params)
            self.session_id = result["thread"]["id"]
            self.emit({"type": "status", "label": "starting", "sessionId": self.session_id,
                "model": result.get("model"), "runtimeMode": self.mode,
                "runtimeVersion": info.get("userAgent"), "capabilities": {"steerable": True, "resume": not ephemeral}})
        except Exception:
            self.terminate()
            raise

    def handle_model_timeout(self, line):
        clean = re.sub(r"\x1b\[[0-9;]*m", "", line)
        if not re.search(r"\bcodex_models_manager::manager:\s+failed to refresh available models: request timed out\s*$", clean):
            return False
        # Keep draining stderr while the read-only RPC runs. The RPC itself
        # can log this same diagnostic and return cached models.
        with self.refresh_lock:
            if self.refresh_running:
                self.refresh_timeout.set()
            else:
                self.refresh_running = True
                threading.Thread(target=self._retry_models, daemon=True).start()
        return True

    def _retry_models(self):
        try:
            for delay in self.refresh_delays:
                time.sleep(delay)
                if self.poll() is not None:
                    return
                self.refresh_timeout.clear()
                try:
                    result = self.request("model/list", {"limit": 100})
                except TimeoutError:
                    continue
                except OSError:
                    break
                except RuntimeError as error:
                    if "timed out" in str(error).lower() or "timeout" in str(error).lower():
                        continue
                    break
                # stdout and stderr are drained independently.
                if result.get("data") and not self.refresh_timeout.wait(0.25):
                    return
            if self.poll() is None:
                self.emit({"type": "status", "modelRefresh": "unavailable",
                           "label": "The model list may be out of date. This does not interrupt your task."})
        finally:
            with self.refresh_lock:
                self.refresh_running = False

    def _write(self, packet):
        with self.write_lock:
            self.proc.stdin.write((json.dumps(packet) + "\n").encode())
            self.proc.stdin.flush()

    def request(self, method, params, timeout=30):
        key, result = uuid.uuid4().hex, queue.Queue(maxsize=1)
        with self.response_lock:
            self.responses[key] = result
        try:
            self._write({"id": key, "method": method, "params": params})
            try:
                value = result.get(timeout=timeout)
            except queue.Empty:
                raise TimeoutError(method + " timed out; delivery is unknown, no retry was sent")
            if "error" in value:
                error = value["error"]
                if (method == "thread/resume" and isinstance(error, dict)
                        and error.get("code") == -32600
                        and str(error.get("message", "")).lower().startswith("no rollout found for thread id")):
                    raise MissingCodexRollout(str(error)[:600])
                raise RuntimeError(str(value["error"])[:600])
            return value.get("result") or {}
        finally:
            with self.response_lock:
                self.responses.pop(key, None)

    def _read(self):
        try:
            for line in self.proc.stdout:
                frame = json.loads(line)
                if "id" in frame and "method" not in frame:
                    with self.response_lock:
                        waiter = self.responses.get(frame["id"])
                    if waiter:
                        waiter.put(frame)
                elif "id" in frame:
                    # This matches the existing unattended permission mode.
                    # Content elicitation is never auto-accepted.
                    method = frame.get("method", "")
                    if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
                        self._write({"id": frame["id"], "result": {"decision": "accept"}})
                    elif method == "item/permissions/requestApproval":
                        self._write({"id": frame["id"], "result": {"permissions": {}}})
                    elif method == "mcpServer/elicitation/request":
                        self._write({"id": frame["id"], "result": {"action": "decline"}})
                        self.emit({"type": "status", "label": "MCP input required", "detail": "The server requested interactive input; this unattended run did not approve it."})
                    else:
                        self._write({"id": frame["id"], "error": {"code": -32601, "message": "Unsupported client request"}})
                        self.emit({"type": "status", "label": "unsupported-runtime-request", "detail": method})
                else:
                    self.notification(frame.get("method"), frame.get("params") or {})
        except Exception as error:
            self.emit({"type": "error", "message": "Codex event stream failed: " + str(error)[:400]})
        finally:
            with self.response_lock:
                waiters = list(self.responses.values())
            for waiter in waiters:
                try:
                    waiter.put_nowait({"error": "Codex connection closed"})
                except queue.Full:
                    pass
            self.stdout.close()

    def notification(self, method, params):
        sid = params.get("threadId")
        child = sid and self.session_id and sid != self.session_id
        item = params.get("item") or {}
        kind, identity = item.get("type"), item.get("id")
        if method in ("item/started", "item/completed") and kind == "collabAgentToolCall":
            for receiver in item.get("receiverThreadIds", []):
                self.children.setdefault(receiver, identity)
            for receiver, state in item.get("agentsStates", {}).items():
                self.children.setdefault(receiver, identity)
                status = {"pendingInit": "pending", "errored": "failed", "interrupted": "stopped",
                    "shutdown": "stopped", "notFound": "unknown"}.get(state.get("status"), state.get("status", "unknown"))
                self.emit({"type": "job", "source": "native", "runtime": "codex", "jobId": receiver,
                    "toolUseId": self.children[receiver], "status": status, "description": state.get("message"),
                    "resourceClosed": state.get("status") == "shutdown",
                    "required": True, "background": True})
        if child:
            if sid not in self.children:
                return
            if method == "turn/started":
                self.emit({"type": "job", "source": "native", "runtime": "codex", "jobId": sid,
                    "toolUseId": self.children[sid], "status": "running", "restart": True,
                    "attemptId": (params.get("turn") or {}).get("id"), "required": True})
            elif method == "turn/completed":
                status = (params.get("turn") or {}).get("status")
                self.emit({"type": "job", "source": "native", "runtime": "codex", "jobId": sid,
                    "toolUseId": self.children[sid], "status": "completed" if status == "completed" else "failed",
                    "attemptId": (params.get("turn") or {}).get("id"),
                    "required": True})
            return
        if method == "turn/started":
            self.turn_id = params["turn"]["id"]
            self.last_message = ""
            self.emit({"type": "status", "label": "starting", "turnId": self.turn_id})
        elif method == "turn/completed":
            turn = params.get("turn") or {}
            self.completed_turns.add(turn.get("id"))
            self.turn_id = None
            ok = turn.get("status") == "completed"
            # Claude's result frame carries the turn's final answer; readers
            # such as a plan-split member's report rely on it. On failure the
            # error stays the result.
            self.emit({"type": "status", "label": "done" if ok else "error", "isError": not ok,
                "result": (getattr(self, "last_message", "") or None) if ok else turn.get("error"),
                "turnId": turn.get("id")})
        elif method == "turn/plan/updated":
            # update_plan: the whole list every call (run_plan.py).
            self.emit(run_plan.event("codex", run_plan.from_codex(params.get("plan")), params.get("explanation")))
        elif method in ("item/reasoning/summaryTextDelta", "item/reasoning/textDelta"):
            self.emit({"type": "thinking_delta", "delta": params.get("delta", "")})
        elif method == "thread/tokenUsage/updated":
            token = (params.get("tokenUsage") or {}).get("last") or {}
            self.emit({"type": "usage", "usage": {"input_tokens": token.get("inputTokens"),
                "output_tokens": token.get("outputTokens"), "cached_input_tokens": token.get("cachedInputTokens")}})
        elif method in ("item/started", "item/completed"):
            completed = method == "item/completed"
            if kind == "agentMessage":
                # Publish the full message in one event, ready for rich formatting.
                if completed and item.get("text"):
                    self.last_message = item["text"]
                    self.emit({"type": "text_delta", "delta": self.last_message, "complete": True})
                return
            if kind in ("userMessage", "reasoning"):
                return
            name = {"commandExecution": "Bash", "fileChange": "Edit", "collabAgentToolCall": "Agent"}.get(kind, kind)
            inp = {"command": item.get("command")} if kind == "commandExecution" else item
            if kind == "fileChange":
                inp = {"file_path": (item.get("changes") or [{}])[0].get("path"), "changes": item.get("changes")}
            if kind == "mcpToolCall":
                name, inp = "mcp__" + item["server"] + "__" + item["tool"], item.get("arguments")
            if kind == "collabAgentToolCall":
                name = "Agent" if item.get("tool") == "spawnAgent" else item.get("tool")
                inp = {"prompt": item.get("prompt"), "description": item.get("tool"), "run_in_background": True}
            if not completed:
                self.emit({"type": "tool_use", "id": identity, "name": name, "input": inp})
            else:
                self.emit({"type": "tool_result", "toolUseId": identity,
                    "content": json.dumps(item.get("result", item.get("aggregatedOutput", item))),
                    "isError": item.get("status") in ("failed", "declined")})
        elif method and method.startswith("mcpServer/"):
            self.emit({"type": "mcp_status", "method": method, "status": params})
        elif method == "error":
            # A failure codex is about to retry (willRetry) is a warning, not a
            # stop: the chat must not read it as the turn ending.
            error = params.get("error")
            message = str((error.get("message") if isinstance(error, dict) else None) or error or params)
            if params.get("willRetry"):
                self.emit({"type": "status", "label": "warning: " + message[:300]})
            else:
                self.emit({"type": "error", "message": message[:600]})

    def send_user(self, text):
        with self.send_lock:
            params = {"threadId": self.session_id, "input": [{"type": "text", "text": text}]}
            if self.turn_id:
                params["expectedTurnId"] = self.turn_id
                self.request("turn/steer", params)
            else:
                if self.model:
                    params["model"] = self.model
                result = self.request("turn/start", params)
                if result["turn"].get("status") == "inProgress" and result["turn"]["id"] not in self.completed_turns:
                    self.turn_id = result["turn"]["id"]

    def interrupt(self):
        if self.turn_id:
            self.request("turn/interrupt", {"threadId": self.session_id, "turnId": self.turn_id})
        for sid in self.children:
            # The parent interruption need not stop independent child turns.
            self.interrupt_child(sid)

    def interrupt_child(self, sid):
        result = self.request("thread/read", {"threadId": sid, "includeTurns": True})
        for turn in result.get("thread", {}).get("turns", []):
            if turn.get("status") == "inProgress":
                self.request("turn/interrupt", {"threadId": sid, "turnId": turn["id"]})


class OpenCodeDriver(ProcessDriver):
    mode = "http"

    def __init__(self, binary, cwd, env, model=None, session_id=None):
        super().__init__()
        self.cwd, self.model, self.agent = cwd, model, "build"
        self.part_text, self.tools_started, self.tools_done = {}, set(), set()
        self.message_roles = {}
        self.busy_sessions = set()
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        password = uuid.uuid4().hex
        env = {**env, "OPENCODE_SERVER_PASSWORD": password, "OPENCODE_SERVER_USERNAME": "woven"}
        self.auth = "Basic " + base64.b64encode(("woven:" + password).encode()).decode()
        self.base = "http://127.0.0.1:" + str(port)
        self.proc = subprocess.Popen([binary, "serve", "--hostname", "127.0.0.1", "--port", str(port)],
            cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, start_new_session=True)
        self.stderr = self.proc.stderr
        try:
            until = time.monotonic() + 15
            while True:
                try:
                    self.request("GET", "/global/health")
                    break
                except Exception:
                    if self.poll() is not None or time.monotonic() >= until:
                        raise RuntimeError("OpenCode server did not become healthy")
                    time.sleep(.1)
            if not model:
                config = self.request("GET", "/config")
                self.model = config.get("model")
            if not self.model or "/" not in self.model:
                raise ValueError("OpenCode HTTP requires an explicit provider/model ID or a configured default")
            self.session_id = session_id or self.request("POST", "/session", {})["id"]
            self.events_ready = threading.Event()
            threading.Thread(target=self._events, daemon=True).start()
            if not self.events_ready.wait(10):
                raise RuntimeError("OpenCode event subscription failed")
            self.emit({"type": "status", "label": "starting", "sessionId": self.session_id,
                "model": self.model, "runtimeMode": self.mode, "capabilities": {"steerable": False, "resume": True}})
        except Exception:
            self.terminate()
            raise

    def request(self, method, path, body=None, stream=False):
        url = self.base + path
        if not path.startswith("/global/") and path != "/doc":
            url += ("&" if "?" in path else "?") + urllib.parse.urlencode({"directory": self.cwd})
        request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
            method=method, headers={"Authorization": self.auth, "Content-Type": "application/json"})
        response = urllib.request.urlopen(request, timeout=2 if path == "/global/health" else 30)
        if stream:
            return response
        with response:
            raw = response.read()
        return json.loads(raw) if raw else {}

    def _events(self):
        try:
            with self.request("GET", "/event", stream=True) as response:
                self.events_ready.set()
                for line in response:
                    if line.startswith(b"data:"):
                        self.notification(json.loads(line[5:]))
        except Exception as error:
            if self.poll() is None:
                self.emit({"type": "error", "message": "OpenCode event connection lost: " + str(error)[:400]})
                self.terminate()
        finally:
            self.stdout.close()

    def notification(self, frame):
        kind, data = frame.get("type"), frame.get("properties") or {}
        part, info = data.get("part") or {}, data.get("info") or {}
        sid = data.get("sessionID") or part.get("sessionID") or info.get("sessionID") or info.get("id")
        if kind == "session.created" and info.get("parentID") in {self.session_id, *self.children}:
            self.children[info["id"]] = info.get("parentID")
            self.emit({"type": "job", "source": "native", "runtime": "opencode", "jobId": info["id"],
                "status": "running", "description": info.get("title"), "required": True, "background": True})
        if sid != self.session_id and sid not in self.children:
            return
        if kind == "todo.updated" and sid == self.session_id:
            # The todowrite list as the server stores it (run_plan.py).
            self.emit(run_plan.event("opencode", run_plan.from_todos(data.get("todos"))))
        elif kind == "message.updated":
            self.message_roles[info.get("id")] = info.get("role")
        elif kind == "permission.asked":
            def answer():
                try:
                    self.request("POST", "/permission/" + data["id"] + "/reply", {"reply": "once"})
                except Exception as error:
                    self.emit({"type": "error", "message": "Permission reply failed: " + str(error)[:300]})
            threading.Thread(target=answer, daemon=True).start()
        elif kind == "session.status" and (data.get("status") or {}).get("type") == "busy":
            new_turn = sid not in self.busy_sessions
            self.busy_sessions.add(sid)
            if sid == self.session_id and self.turn_id is None:
                self.turn_id = "active"
                self.emit({"type": "status", "label": "starting"})
            elif sid != self.session_id and new_turn:
                self.emit({"type": "job", "source": "native", "runtime": "opencode", "jobId": sid,
                    "status": "running", "restart": True, "required": True})
        elif kind == "session.status" and (data.get("status") or {}).get("type") == "idle" and sid in self.busy_sessions:
            self.busy_sessions.discard(sid)
            if sid == self.session_id:
                self.turn_id = None
                self.emit({"type": "status", "label": "done"})
            else:
                self.emit({"type": "job", "source": "native", "runtime": "opencode", "jobId": sid,
                    "status": "completed", "required": True})
        elif kind == "session.error":
            self.emit({"type": "job", "source": "native", "jobId": sid, "status": "failed", "required": True}) if sid != self.session_id else self.emit({"type": "status", "label": "error", "isError": True, "result": data.get("error")})
        elif kind == "message.part.updated" and sid == self.session_id:
            if self.message_roles.get(part.get("messageID")) != "assistant":
                return
            pkind, key = part.get("type"), part.get("id")
            if pkind in ("text", "reasoning"):
                text, previous = part.get("text", ""), self.part_text.get(key, "")
                self.part_text[key] = text
                delta = text[len(previous):] if text.startswith(previous) else text
                if delta:
                    self.emit({"type": "text_delta" if pkind == "text" else "thinking_delta", "delta": delta})
            elif pkind == "tool":
                call, state = part.get("callID"), part.get("state") or {}
                if call not in self.tools_started:
                    self.tools_started.add(call)
                    self.emit({"type": "tool_use", "id": call, "name": part.get("tool"), "input": state.get("input") or {}})
                if call not in self.tools_done and state.get("status") in ("completed", "error"):
                    self.tools_done.add(call)
                    metadata = state.get("metadata") or {}
                    if part.get("tool") == "task" and metadata.get("sessionId"):
                        child = metadata["sessionId"]
                        self.children[child] = self.session_id
                        self.emit({"type": "job", "source": "native", "runtime": "opencode", "jobId": child,
                            "toolUseId": call, "status": "failed" if state.get("status") == "error" else "running" if metadata.get("background") else "completed",
                            "required": True, "background": bool(metadata.get("background"))})
                    self.emit({"type": "tool_result", "toolUseId": call, "content": state.get("output") or state.get("error") or "",
                        "isError": state.get("status") == "error"})
            elif pkind == "step-finish":
                self.emit({"type": "usage", "usage": {"tokens": part.get("tokens"), "cost": part.get("cost")}})

    def send_user(self, text):
        with self.send_lock:
            if self.turn_id:
                raise RuntimeError("OpenCode does not support steering; queue this message until the turn completes")
            provider, model = self.model.split("/", 1)
            self.turn_id = "pending"
            try:
                self.request("POST", "/session/" + self.session_id + "/prompt_async",
                    {"agent": self.agent, "model": {"providerID": provider, "modelID": model},
                     "parts": [{"type": "text", "text": text}]})
            except Exception:
                # Preserve pending on ambiguous delivery to prevent duplication.
                raise

    def interrupt(self):
        for sid in [self.session_id, *self.children]:
            self.request("POST", "/session/" + sid + "/abort", {})


# Gemini CLI built-in tool names -> the Claude names the rest of the pipeline
# keys on (the "modifying" lock + touched_paths in _drain_stdout_body, tool
# cards in the chat). Argument names already match Claude's (file_path,
# content, old_string, new_string, command, pattern), so only the name moves.
# Source: packages/core/src/tools/definitions/base-declarations.ts (0.64.0).
# Shared by serve._GeminiStreamParser (headless) and GeminiAcpDriver.
GEMINI_TOOL_NAMES = {
    "write_file": "Write",
    "replace": "Edit",
    "read_file": "Read",
    "read_many_files": "Read",
    "run_shell_command": "Bash",
    "glob": "Glob",
    "grep_search": "Grep",
    "search_file_content": "Grep",   # legacy alias of grep_search
    "list_directory": "LS",
    "web_fetch": "WebFetch",
    "google_web_search": "WebSearch",
    "write_todos": "TodoWrite",
}


class GeminiAcpDriver(ProcessDriver):
    """`gemini --acp`: Agent Client Protocol, JSON-RPC 2.0 one object per line
    over stdio, one process and one session per run. Read from the 0.64.0
    source (packages/cli/src/acp); rerun editor/runtime_probe.py after a CLI
    upgrade.

    ACP has no steer verb, and nothing can enter a running prompt: a second
    session/prompt aborts it (Session.prompt), and an abort that lands while a
    model call streams rolls the chat back to before that prompt, its words
    and every tool round with it (GeminiChat.sendMessageStream,
    agentHistory.rollback; seen on the real 0.64.0 CLI). A redirect would
    erase the task it steers, and an abort while a tool runs kills the tool.
    So a steer waits for the running prompt to end and goes out as the next
    prompt of the same turn: the pipeline sees the turn end once, like a
    claude steer, but the model reads it after its current answer.

    Stop is session/cancel. Landing with no tool running, it hits a model call
    and the same rollback drops the stopped prompt, so the next prompt
    restates it; landing during a tool, Gemini keeps the prompt and answers
    the killed call as interrupted.
    """
    mode = "acp"
    steerable = True
    # session/load replays the whole chat as session/update before and after
    # its response; the first prompt waits for that stream to go quiet.
    REPLAY_QUIET = 0.5
    REPLAY_MAX = 20

    def __init__(self, binary, args, cwd, env, session_id=None):
        super().__init__()
        self.cwd = cwd
        self.responses, self.response_lock, self.write_lock = {}, threading.Lock(), threading.Lock()
        self.state_lock = threading.Lock()
        self.ids = iter(range(1, 1 << 62))
        self.prompts = set()      # in-flight session/prompt request ids
        self.current = None       # the prompt that owns the turn; None = idle
        self.texts = {}           # prompt id -> the text it sent
        self.pending = []         # steers waiting for the running prompt to end
        self.open_tools = {}      # toolCallId -> name, started and not finished
        self.seen_tools = set()
        self.halted = False       # Stop landed between a turn end and its follow-up
        self.stopped = None       # prompt cancelled with no tool running
        self.reverted = None      # its text, restated by the next prompt
        self.replaying = bool(session_id)
        self.last_update = time.monotonic()
        self.proc = subprocess.Popen([binary, "--acp", *args], cwd=cwd, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.stderr = self.proc.stderr
        threading.Thread(target=self._read, daemon=True).start()
        try:
            # No fs/terminal capability: the CLI keeps its own file and shell
            # tools. `authenticate` is never called: it writes the chosen
            # method into ~/.gemini/settings.json.
            info = self.request("initialize", {"protocolVersion": 1,
                "clientInfo": {"name": "woven", "version": "1.0"},
                "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}},
                timeout=60)
            params = {"cwd": cwd, "mcpServers": []}
            if session_id:
                self.session_id = session_id
                result = self.request("session/load", {**params, "sessionId": session_id}, timeout=120)
                self._wait_replay()
            else:
                result = self.request("session/new", params, timeout=120)
                self.session_id = result["sessionId"]
            self.emit({"type": "status", "label": "starting", "sessionId": self.session_id,
                "model": (result.get("models") or {}).get("currentModelId"), "runtimeMode": self.mode,
                "runtimeVersion": (info.get("agentInfo") or {}).get("version"),
                "capabilities": {"steerable": True,
                                 "resume": bool((info.get("agentCapabilities") or {}).get("loadSession"))}})
        except Exception:
            self.terminate()
            raise

    def _wait_replay(self):
        with self.state_lock:
            self.last_update = time.monotonic()
        until = time.monotonic() + self.REPLAY_MAX
        while time.monotonic() < until:
            with self.state_lock:
                quiet = time.monotonic() - self.last_update
            if quiet >= self.REPLAY_QUIET:
                break
            time.sleep(min(self.REPLAY_QUIET - quiet, .1))
        with self.state_lock:
            self.replaying = False

    def _write(self, packet):
        with self.write_lock:
            self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", **packet}) + "\n").encode())
            self.proc.stdin.flush()

    def request(self, method, params, timeout=30):
        key, result = next(self.ids), queue.Queue(maxsize=1)
        with self.response_lock:
            self.responses[key] = result
        try:
            self._write({"id": key, "method": method, "params": params})
            try:
                value = result.get(timeout=timeout)
            except queue.Empty:
                raise TimeoutError(method + " timed out; delivery is unknown, no retry was sent")
            if "error" in value:
                raise RuntimeError(str(value["error"])[:600])
            return value.get("result") or {}
        finally:
            with self.response_lock:
                self.responses.pop(key, None)

    def _read(self):
        try:
            for line in self.proc.stdout:
                if not line.strip():
                    continue
                try:
                    frame = json.loads(line)
                except ValueError:
                    continue
                if "method" in frame and "id" in frame:
                    self._client_request(frame)
                elif "method" in frame:
                    if frame["method"] == "session/update":
                        self.notification(frame.get("params") or {})
                elif frame.get("id") in self.prompts:
                    self._prompt_done(frame["id"], frame)
                else:
                    with self.response_lock:
                        waiter = self.responses.get(frame.get("id"))
                    if waiter:
                        waiter.put(frame)
        except Exception as error:
            self.emit({"type": "error", "message": "Gemini ACP stream failed: " + str(error)[:400]})
        finally:
            with self.response_lock:
                waiters = list(self.responses.values())
            for waiter in waiters:
                try:
                    waiter.put_nowait({"error": "Gemini ACP connection closed"})
                except queue.Full:
                    pass
            self.stdout.close()

    def _client_request(self, frame):
        method, params = frame.get("method"), frame.get("params") or {}
        if method == "session/request_permission":
            # The unattended policy every other runtime runs under: allow this
            # one call. Never an `*_and_save` option, which persists the
            # approval into the user's own Gemini policy.
            options = [o for o in params.get("options") or [] if isinstance(o, dict)]
            pick = (next((o for o in options if o.get("kind") == "allow_once"), None)
                    or next((o for o in options if o.get("kind") == "allow_always"
                             and not str(o.get("optionId", "")).endswith("_and_save")), None))
            if pick:
                self._write({"id": frame["id"], "result": {"outcome": {"outcome": "selected", "optionId": pick["optionId"]}}})
            else:
                self._write({"id": frame["id"], "result": {"outcome": {"outcome": "cancelled"}}})
                self.emit({"type": "status", "label": "permission declined",
                    "detail": "The tool offered no allow option; this unattended run did not approve it."})
        else:
            self._write({"id": frame["id"], "error": {"code": -32601, "message": "Unsupported client request"}})
            self.emit({"type": "status", "label": "unsupported-runtime-request", "detail": method})

    def notification(self, params):
        if params.get("sessionId") != self.session_id:
            return
        update = params.get("update") or {}
        with self.state_lock:
            self.last_update = time.monotonic()
            # History replay of session/load, and chatter outside any turn.
            if self.replaying or self.current is None:
                return
            events = self._translate(update.get("sessionUpdate"), update)
        for event in events:
            self.emit(event)

    def _translate(self, kind, update):
        content = update.get("content") if isinstance(update.get("content"), dict) else {}
        if kind in ("agent_message_chunk", "agent_thought_chunk"):
            text = content.get("text") if content.get("type") == "text" else None
            if not text:
                return []
            return [{"type": "text_delta" if kind == "agent_message_chunk" else "thinking_delta", "delta": text}]
        if kind == "usage_update":
            # One model call: everything it read plus what it wrote, which is
            # the next call's context. The gauge reads input_tokens.
            return [{"type": "usage", "usage": {"input_tokens": update.get("used"), "context_window": update.get("size")}}]
        tid = update.get("toolCallId")
        status = update.get("status")
        if kind == "tool_call" and tid and status not in ("completed", "failed"):
            # Live calls start pending/in_progress; completed ones are replay.
            return [self._tool_use(tid, update)]
        if kind == "tool_call_update" and tid and status in ("completed", "failed"):
            out = [] if tid in self.seen_tools else [self._tool_use(tid, update)]
            self.open_tools.pop(tid, None)
            return out + [{"type": "tool_result", "toolUseId": tid, "isError": status == "failed",
                           "content": self._tool_text(update.get("content"))}]
        return []

    def _tool_use(self, tid, update):
        # toolCallId is `<tool name>__<id>` (core turn.ts); ACP sends no
        # arguments, so the input is rebuilt from the title and locations.
        raw = tid.rsplit("__", 1)[0] if "__" in tid else (update.get("kind") or "tool")
        name = GEMINI_TOOL_NAMES.get(raw, raw)
        self.seen_tools.add(tid)
        self.open_tools[tid] = name
        inp = {"title": update.get("title"), "kind": update.get("kind")}
        paths = [l["path"] for l in update.get("locations") or [] if isinstance(l, dict) and l.get("path")]
        if paths:
            inp["file_path"] = paths[0]
        if name == "Bash" and update.get("title"):
            inp["command"] = update["title"]
        return {"type": "tool_use", "id": tid, "name": name, "input": inp}

    @staticmethod
    def _tool_text(blocks):
        parts = []
        for block in blocks if isinstance(blocks, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "content" and isinstance(block.get("content"), dict):
                parts.append(block["content"].get("text") or "")
            elif block.get("type") == "diff":
                parts.append(((block.get("_meta") or {}).get("kind") or "edit") + " " + str(block.get("path") or ""))
        return "\n".join(p for p in parts if p)

    @staticmethod
    def _restate(text):
        return ("[Stopped request] The user stopped this request before you finished it. It is "
                "repeated here because it is no longer in this conversation; anything you changed "
                "for it is still changed.\n\n" + text + "\n\n[New message]\n\n")

    def _send_prompt(self, text, new_turn):
        """Caller holds send_lock. A write that fails is reported, never
        retried: the CLI may have read part of it."""
        key = next(self.ids)
        with self.state_lock:
            if self.reverted:
                text, self.reverted = self._restate(self.reverted) + text, None
            self.prompts.add(key)
            self.texts[key] = text
            self.current = key
            self.open_tools.clear()
        if new_turn:
            self.emit({"type": "status", "label": "starting", "turnId": str(key)})
        try:
            self._write({"id": key, "method": "session/prompt",
                         "params": {"sessionId": self.session_id, "prompt": [{"type": "text", "text": text}]}})
        except Exception:
            with self.state_lock:
                self.prompts.discard(key)
                self.texts.pop(key, None)
                if self.current == key:
                    self.current = None
            raise

    def _prompt_done(self, key, frame):
        result = frame.get("result") or {}
        with self.state_lock:
            self.prompts.discard(key)
            text = self.texts.pop(key, "")
            if key != self.current:
                return
            if self.stopped == key:
                self.stopped = None
                if result.get("stopReason") == "cancelled":
                    self.reverted = text
            # current stays set while a follow-up is due, so a steer landing
            # before it is sent queues behind it instead of overtaking it.
            follow = "\n\n".join(self.pending)
            self.pending = []
            if not follow:
                self.current = None
        usage = result.get("usage") if isinstance(result.get("usage"), dict) else None
        if usage:
            # Turn totals summed over every model call, kept out of the gauge.
            self.emit({"type": "usage", "usage": {"gemini": {"inputTokens": usage.get("inputTokens"),
                "outputTokens": usage.get("outputTokens"), "cachedTokens": usage.get("cachedReadTokens"),
                "thoughtTokens": usage.get("thoughtTokens")}}})
        error = frame.get("error")
        reason = result.get("stopReason")
        if error:
            message = str(error.get("message") if isinstance(error, dict) else error)[:600]
            self.emit({"type": "error", "message": message})
        if follow:
            # Held steers are the next prompt of the same turn. Off the reader
            # thread: a send must never stall the stream it is waiting on.
            threading.Thread(target=self._send_follow, args=(follow,), daemon=True).start()
            return
        if error:
            self.emit({"type": "status", "label": "error", "isError": True, "result": message, "turnId": str(key)})
        elif reason == "end_turn":
            self.emit({"type": "status", "label": "done", "stopReason": reason, "turnId": str(key)})
        elif reason == "cancelled":
            self.emit({"type": "status", "label": "error", "isError": True, "result": "Turn stopped",
                       "stopReason": reason, "turnId": str(key)})
        else:
            self.emit({"type": "status", "label": "error", "isError": True, "stopReason": reason,
                       "result": "Gemini ended the turn early: " + str(reason), "turnId": str(key)})

    def _send_follow(self, text):
        with self.send_lock:
            with self.state_lock:
                halted, self.halted = self.halted, False
                if halted:
                    self.current = None
            if halted:
                self.emit({"type": "status", "label": "steer dropped by stop", "detail": text[:400]})
                self.emit({"type": "status", "label": "error", "isError": True, "result": "Turn stopped",
                           "stopReason": "cancelled"})
                return
            try:
                self._send_prompt(text, new_turn=False)
            except Exception as error:
                self.emit({"type": "error", "message": "Steer delivery failed: " + str(error)[:400]})
                self.emit({"type": "status", "label": "error", "isError": True, "result": "steer not delivered"})

    def send_user(self, text):
        with self.send_lock:
            with self.state_lock:
                busy = self.current is not None
                if busy:
                    self.pending.append(text)    # sent when the running prompt ends
            if not busy:
                self._send_prompt(text, new_turn=True)

    def interrupt(self):
        with self.state_lock:
            if self.current is None:
                return
            dropped, self.pending = self.pending, []
            # The turn already ended and its held steer is on the way out.
            self.halted = self.current not in self.prompts
            if not self.halted and not self.open_tools:
                # No tool running: the cancel hits a model call (or the prompt
                # before its first one), and Gemini drops the prompt.
                self.stopped = self.current
        if dropped:
            self.emit({"type": "status", "label": "steer dropped by stop", "detail": "\n\n".join(dropped)[:400]})
        if self.halted:
            return
        # A notification: the in-flight prompt resolves stopReason "cancelled".
        self._write({"method": "session/cancel", "params": {"sessionId": self.session_id}})

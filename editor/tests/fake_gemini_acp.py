"""A stand-in for `gemini --acp` (0.64.0 behaviour) driven by the prompt text.

Speaks newline-delimited JSON-RPC 2.0 on stdio like the real agent: requests
run concurrently, a second session/prompt aborts the one in flight (it
resolves stopReason "cancelled"), session/cancel is a notification, and
session/load replays the chat as session/update around its response.
History keeps the user prompts. Like GeminiChat, an abort while the model
streams rolls the prompt back out of it; an abort while a tool runs keeps it.
Every message received is appended to $FAKE_ACP_LOG as one JSON line.

Prompt keywords (first word of the prompt text):
  hello       thought + text + usage, end_turn
  tool        a write_file call with locations, then text, end_turn
  work        text, a shell call held open until $FAKE_ACP_RELEASE exists,
              then text, then streams until aborted
  toolthenend a shell call held open until $FAKE_ACP_RELEASE exists, then
              end_turn with no further output
  permission  a call that asks session/request_permission, end_turn
  slow        text, then streams until aborted
  talk        text, streams (no tool open) until $FAKE_ACP_RELEASE exists,
              then more text, end_turn
  history     text listing the earlier prompts history holds, end_turn
  fail        JSON-RPC error 429
anything else echoes "echo: <text>" and ends the turn.
"""
import json
import os
import sys
import threading
import time

LOG = os.environ.get("FAKE_ACP_LOG")
RELEASE = os.environ.get("FAKE_ACP_RELEASE", "")
write_lock = threading.Lock()
state = {"pending": None, "sid": None, "next_id": 1000, "history": []}
responses = {}


def log(frame):
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(frame) + "\n")


def send(packet):
    with write_lock:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **packet}) + "\n")
        sys.stdout.flush()


def update(sid, **fields):
    send({"method": "session/update", "params": {"sessionId": sid, "update": fields}})


def chunk(sid, text, kind="agent_message_chunk"):
    update(sid, sessionUpdate=kind, content={"type": "text", "text": text})


def ask(method, params):
    key = state["next_id"] = state["next_id"] + 1
    waiter = responses[key] = {"event": threading.Event()}
    send({"id": key, "method": method, "params": params})
    waiter["event"].wait(10)
    return waiter.get("frame") or {}


def wait_release(abort):
    while not abort.is_set():
        if RELEASE and os.path.exists(RELEASE):
            return True
        time.sleep(.01)
    return False


def run_prompt(key, sid, text, abort):
    word = text.split()[0] if text.split() else ""
    usage = {"inputTokens": 120, "outputTokens": 30, "totalTokens": 150}
    if word == "fail":
        return send({"id": key, "error": {"code": 429, "message": "Rate limit exceeded. Try again later."}})
    history = state["history"]
    before = len(history)
    history.append(text)

    def rolled_back():
        # An abort mid-stream: agentHistory.rollback(promptOriginalHistoryLength).
        del history[before:]
        return send({"id": key, "result": {"stopReason": "cancelled"}})

    if word == "history":
        chunk(sid, "history: " + " | ".join(history[:-1]))
    elif word == "hello":
        chunk(sid, "**Plan**\nsay hi", "agent_thought_chunk")
        chunk(sid, "Hi ")
        chunk(sid, "there")
        update(sid, sessionUpdate="usage_update", used=1500, size=1048576)
    elif word == "tool":
        chunk(sid, "Writing.")
        update(sid, sessionUpdate="tool_call", toolCallId="write_file__abc", status="in_progress",
               title="Writing to a.html", kind="edit", locations=[{"path": "/proj/a.html"}], content=[])
        update(sid, sessionUpdate="tool_call_update", toolCallId="write_file__abc", status="completed",
               content=[{"type": "diff", "path": "/proj/a.html", "oldText": None, "newText": "x",
                         "_meta": {"kind": "add"}}])
        chunk(sid, "Done.")
    elif word in ("work", "toolthenend"):
        if word == "work":
            chunk(sid, "Working")
        update(sid, sessionUpdate="tool_call", toolCallId="run_shell_command__1", status="in_progress",
               title="npm test", kind="execute", content=[])
        if not wait_release(abort):
            return send({"id": key, "result": {"stopReason": "cancelled"}})
        update(sid, sessionUpdate="tool_call_update", toolCallId="run_shell_command__1", status="completed",
               content=[{"type": "content", "content": {"type": "text", "text": "4 passed"}}])
        if word == "work":
            chunk(sid, "after tool")
            while not abort.wait(.02):
                pass
            return rolled_back()
    elif word == "permission":
        update(sid, sessionUpdate="tool_call", toolCallId="replace__p1", status="pending", title="Edit b.css",
               kind="edit", locations=[{"path": "/proj/b.css"}], content=[])
        reply = ask("session/request_permission", {"sessionId": sid, "toolCall": {"toolCallId": "replace__p1"},
                    "options": json.loads(os.environ.get("FAKE_ACP_OPTIONS") or "null") or [
                        {"optionId": "proceed_always", "name": "Allow for this session", "kind": "allow_always"},
                        {"optionId": "proceed_always_and_save", "name": "Always", "kind": "allow_always"},
                        {"optionId": "proceed_once", "name": "Allow", "kind": "allow_once"},
                        {"optionId": "cancel", "name": "Reject", "kind": "reject_once"}]})
        outcome = (reply.get("result") or {}).get("outcome") or {}
        ok = outcome.get("outcome") == "selected"
        update(sid, sessionUpdate="tool_call_update", toolCallId="replace__p1",
               status="completed" if ok else "failed",
               content=[{"type": "content", "content": {"type": "text", "text": "chose " + str(outcome.get("optionId"))}}])
    elif word == "talk":
        chunk(sid, "talking")
        if not wait_release(abort):
            return rolled_back()
        chunk(sid, " done talking")
    elif word == "slow":
        chunk(sid, "thinking about it")
        while not abort.wait(.02):
            pass
        return rolled_back()
    else:
        chunk(sid, "echo: " + text)
    if abort.is_set():
        return send({"id": key, "result": {"stopReason": "cancelled"}})
    send({"id": key, "result": {"stopReason": "end_turn", "usage": usage}})


def handle(frame):
    method, params, key = frame.get("method"), frame.get("params") or {}, frame.get("id")
    if method == "initialize":
        send({"id": key, "result": {"protocolVersion": 1, "agentInfo": {"name": "gemini-cli", "version": "0.64.0-fake"},
              "agentCapabilities": {"loadSession": True}, "authMethods": []}})
    elif method == "session/new":
        state["sid"] = "sess-new-1"
        send({"id": key, "result": {"sessionId": state["sid"], "models": {"currentModelId": "gemini-fake-pro"}}})
    elif method == "session/load":
        sid = state["sid"] = params["sessionId"]
        update(sid, sessionUpdate="user_message_chunk", content={"type": "text", "text": "old question"})
        send({"id": key, "result": {"models": {"currentModelId": "gemini-fake-pro"}}})
        for _ in range(5):
            chunk(sid, "old answer ")
            time.sleep(.01)
        update(sid, sessionUpdate="tool_call", toolCallId="read_file__old", status="completed", title="old", kind="read")
    elif method == "session/prompt":
        previous = state["pending"]
        if previous:
            previous.set()      # what Session.prompt() does with pendingPrompt
        abort = state["pending"] = threading.Event()
        text = "".join(p.get("text", "") for p in params.get("prompt") or [])
        threading.Thread(target=run_prompt, args=(key, params["sessionId"], text, abort), daemon=True).start()
    elif method == "session/cancel":
        if state["pending"]:
            state["pending"].set()
    elif key is not None and method is None:
        waiter = responses.get(key)
        if waiter:
            waiter["frame"] = frame
            waiter["event"].set()
    elif key is not None:
        send({"id": key, "error": {"code": -32601, "message": "Method not found: " + str(method)}})


def main():
    if sys.argv[1:2] != ["--acp"]:
        sys.stderr.write("fake gemini: expected --acp first, got %r\n" % sys.argv[1:])
        return 2
    log({"argv": sys.argv[1:]})
    for line in sys.stdin:
        if line.strip():
            frame = json.loads(line)
            log(frame)
            handle(frame)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

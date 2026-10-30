#!/usr/bin/env python3
"""guard-task-wait.py - PreToolUse(Bash) hook: no open-ended wait on a
background task's output file, and QA calls long enough not to go there.

A Bash call that outlives its timeout (120s by default) is moved to the
background, and its output goes to `.../tasks/<id>.output`. A visual-qa
subagent whose `/__qa/run` call was moved there then waited for that file with
`until [ "$(wc -c < file)" -gt 1000 ]; do sleep 5; done`. The QA printed 132
bytes, so the loop never ended. It was moved to the background as well, kept
running after the subagent returned, and its thread never counted as done: the
plan's next Execute was refused four times (sample-portal 2026-10-30). The QA
doc already asked for a 5-minute timeout; the fast model did not set one. So
this is a hook, not a sentence.

Two rules, Bash only, subagents included (agent_type present):
  - DENY an `until` / `while` loop that sleeps and reads a background task's
    output file. The reason gives the bounded wait to use instead: Claude Code
    ends that file with `[exited with code N]` or `[killed]`.
  - RAISE the timeout to 10 minutes (the Bash maximum) on a `/__qa/run` call,
    and on a wait that sleeps on a task output file, unless it already asks
    for the background. updatedInput keeps every other field as sent.

Must stay a real script file: a bash heredoc replaces stdin and loses the
payload (see require-visual-delegation.py).
"""
import json
import re
import sys

MAX_TIMEOUT_MS = 600000

DENY = (
    "Blocked: this loop waits on a background task's output file. A loop that waits "
    "for a size, a line count or a text you guessed can wait forever: it keeps running "
    "after you finish, and the thread you work for never counts as done (the app refuses "
    "a plan's Execute while it runs). Read the file once to see where it stands. When "
    "the task ends, Claude Code adds a last line to that file, `[exited with code N]` or "
    "`[killed]`. To wait for it, use a loop with a fixed end, in a Bash call with "
    "`timeout` 600000: for i in $(seq 110); do grep -qE '^\\[(exited with code "
    "[0-9]+|killed)\\]' <file> && break; sleep 5; done"
)

_HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n.*?\n\s*\2\s*(?:\n|$)", re.S)
_TASK_OUT_RE = re.compile(r"/tasks/[A-Za-z0-9_-]+\.output\b")
_OPEN_LOOP_RE = re.compile(r"(?:^|[\s;&|(!])(?:until|while)\s")
_SLEEP_RE = re.compile(r"(?:^|[\s;&|(])sleep\s")
_QA_RUN_RE = re.compile(r"/__qa/run\b")


def decide(tool_input: dict):
    """("deny", reason) | ("timeout", updated_input) | None."""
    cmd = str(tool_input.get("command") or "")
    # Heredoc bodies are data (python scripts, docs), not commands.
    body = _HEREDOC_RE.sub("\n", cmd)
    waits_on_task = bool(_TASK_OUT_RE.search(body) and _SLEEP_RE.search(body))
    if waits_on_task and _OPEN_LOOP_RE.search(body):
        return ("deny", DENY)
    if tool_input.get("run_in_background") is True:
        return None
    if waits_on_task or _QA_RUN_RE.search(body):
        try:
            current = int(tool_input.get("timeout") or 0)
        except (TypeError, ValueError):
            current = 0
        if current < MAX_TIMEOUT_MS:
            return ("timeout", dict(tool_input, timeout=MAX_TIMEOUT_MS))
    return None


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return  # unparseable - fail open, never brick the session
    if (payload.get("tool_name") or "") != "Bash":
        print("{}")
        return
    tool_input = payload.get("tool_input") or {}
    verdict = decide(tool_input if isinstance(tool_input, dict) else {})
    if not verdict:
        print("{}")
        return
    kind, value = verdict
    if kind == "deny":
        out = {"permissionDecision": "deny", "permissionDecisionReason": value}
    else:
        out = {"permissionDecision": "allow", "updatedInput": value}
    print(json.dumps({"hookSpecificOutput": dict(out, hookEventName="PreToolUse")}))


if __name__ == "__main__":
    main()

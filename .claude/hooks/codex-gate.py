#!/usr/bin/env python3
"""codex-gate.py - runs Woven's Claude Code hooks for Codex CLI spawns.

Codex (0.166+) has PreToolUse / PostToolUse hooks with the same decision
format as Claude Code (exit 2 + stderr, or hookSpecificOutput.permissionDecision
"deny", or {"decision": "block"}), but different tool names and inputs. This
script is the one hook Woven registers for codex (serve.py:_codex_hook_config).
It translates the codex payload into the Claude shape, runs every hook that
settings-harness.json registers for the same event and tool, and returns the
first deny (PreToolUse) or the block and context (PostToolUse). The Claude
list stays the single source of truth, so the two runtimes cannot drift.

Translation:
    Bash                -> Bash {command}
    apply_patch         -> one Write (added file) or Edit per patched path
    view_image          -> Read {file_path}
    mcp__<server>__<t>  -> unchanged

It also enforces two rules Claude Code gets from an agent's `tools:` line,
which codex has no equivalent for (serve.py sets the env per spawn):
    TH_CAN_DISPATCH=0  the agent has no Task tool: no /__dispatch_planner POST
    TH_REPORT_ONLY=1   the agent has no Write or Edit: no file patches

Planner spawns (TH_SPAWN_KIND=planner) are marked with agent_type, the field
Claude Code sets inside a Task subagent, so the hooks give them subagent
rights. Node runs are not marked: on Claude they are threads of their own. Fails open on any error: a broken gate must never
brick a session.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# The daemon regenerates this file (serve.py:_ensure_harness_settings); tests
# point WOVEN_HARNESS_SETTINGS at their own list.
SETTINGS = os.environ.get("WOVEN_HARNESS_SETTINGS") or os.path.join(os.path.dirname(HERE), "settings-harness.json")
# Hooks written for Claude Code's own tools that mean nothing on codex.
SKIP = {"guard-task-wait.py"}
PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)
DISPATCH = re.compile(r"/__dispatch_planner(?!/result)")


def claude_calls(payload):
    """[(claude tool name, claude tool_input)] for one codex tool call."""
    tool = payload.get("tool_name") or ""
    ti = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    if tool == "Bash":
        return [("Bash", {"command": str(ti.get("command") or "")})]
    if tool in ("apply_patch", "Edit", "Write"):
        text = str(ti.get("command") or ti.get("patch") or ti.get("input") or "")
        calls = []
        for m in PATCH_FILE.finditer(text):
            if m.group(1) == "Delete":
                continue
            path = m.group(2) or m.group(3)
            name = "Write" if m.group(1) == "Add" else "Edit"
            calls.append((name, {"file_path": os.path.normpath(os.path.join(cwd, path))}))
        if not calls and ti.get("file_path"):
            calls.append((tool if tool != "apply_patch" else "Edit", dict(ti)))
        return calls
    if tool == "view_image":
        path = ti.get("path") or ti.get("file_path") or ""
        return [("Read", {"file_path": os.path.normpath(os.path.join(cwd, path))})] if path else []
    if tool.startswith("mcp__"):
        return [(tool, ti)]
    return []


def own_rule(event, calls):
    """The reason a codex-only rule blocks this call, or None."""
    if event != "PreToolUse":
        return None
    if os.environ.get("TH_CAN_DISPATCH") == "0":
        for name, ti in calls:
            command = ti.get("command") or ""
            if name == "Bash" and ("woven_dispatch" in command
                                   or (DISPATCH.search(command) and "POST" in command.upper())):
                return ("Blocked: this run is a worker subagent and cannot start other agents "
                        "(its spec has no Task tool). Do this part of the job yourself in this run, "
                        "or say in your final answer what is missing.")
    if os.environ.get("TH_REPORT_ONLY") == "1":
        for name, ti in calls:
            if name in ("Write", "Edit"):
                return ("Blocked: this run is report-only (its spec has no Write or Edit tool). "
                        "Do not change %s. Put the change you would make in your final answer."
                        % os.path.basename(ti.get("file_path") or "files"))
    return None


def registered(event, name):
    """Commands settings-harness.json registers for this event and Claude tool."""
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            groups = (json.load(f).get("hooks") or {}).get(event) or []
    except Exception:
        return []
    out = []
    for group in groups:
        try:
            if not re.fullmatch(group.get("matcher") or ".*", name):
                continue
        except re.error:
            continue
        for hook in group.get("hooks") or []:
            cmd = hook.get("command") or ""
            if hook.get("type") == "command" and cmd and os.path.basename(cmd) not in SKIP:
                out.append(cmd)
    return out


def run(cmd, payload):
    """(exit code, stdout JSON or {}, stderr) of one Claude hook."""
    try:
        proc = subprocess.run([cmd], input=json.dumps(payload), capture_output=True,
                              text=True, timeout=60)
    except Exception:
        return 0, {}, ""
    try:
        out = json.loads(proc.stdout) if proc.stdout.strip() else {}
    except Exception:
        out = {}
    return proc.returncode, out if isinstance(out, dict) else {}, proc.stderr.strip()


def transcript_shim(payload):
    """A transcript the Claude hooks can read on codex.

    The territory gate looks in the transcript for the editor-mode marker and
    for a Task call that dispatched the owning orchestrator. Codex dispatches
    with curl, so each dispatched type is restated as the Task line the gate
    looks for."""
    path = payload.get("transcript_path")
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    types = set(re.findall(r'__dispatch_planner[^\n]{0,400}?\\*"type\\*"\s*:\s*\\*"([A-Za-z0-9_-]+)', text))
    shim = os.path.join(os.environ.get("TMPDIR") or "/tmp",
                        "woven-codex-transcript-%s.jsonl" % (payload.get("session_id") or "x"))
    try:
        with open(shim, "w", encoding="utf-8") as f:
            f.write(text)
            for t in sorted(types):
                f.write('\n{"name": "Task", "input": {"subagent_type": "%s"}}\n' % t)
    except OSError:
        return None
    return shim


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    event = payload.get("hook_event_name") or "PreToolUse"
    calls = claude_calls(payload)
    if not calls:
        return 0
    reason = own_rule(event, calls)
    if reason:
        sys.stderr.write(reason)
        return 2
    base = dict(payload)
    if os.environ.get("TH_SPAWN_KIND") == "planner":
        # A planner is the codex form of a Task subagent. Node runs are not:
        # on Claude they too delegate looking, so they stay unmarked.
        base["agent_type"] = os.environ.get("TH_PLANNER_TYPE") or "woven-worker"
    shim = transcript_shim(payload)
    if shim:
        base["transcript_path"] = shim
    context, block = [], None
    for name, ti in calls:
        claude = dict(base, tool_name=name, tool_input=ti)
        for cmd in registered(event, name):
            code, out, err = run(cmd, claude)
            spec = out.get("hookSpecificOutput") or {}
            if event == "PreToolUse":
                if code == 2:
                    sys.stderr.write(err or "Blocked by a Woven hook.")
                    return 2
                if spec.get("permissionDecision") == "deny" or out.get("decision") == "block":
                    sys.stderr.write(spec.get("permissionDecisionReason") or out.get("reason")
                                     or "Blocked by a Woven hook.")
                    return 2
            else:
                if out.get("decision") == "block" and not block:
                    block = out.get("reason") or err
                elif code == 2 and err and not block:
                    block = err
                if spec.get("additionalContext"):
                    context.append(spec["additionalContext"])
    if block:
        print(json.dumps({"decision": "block", "reason": block}))
    elif context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event,
                                                 "additionalContext": "\n\n".join(context)}}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)

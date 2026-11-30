#!/usr/bin/env python3
"""cli-gate.py - runs Woven's Claude Code hooks for Codex, Gemini and OpenCode.

The three CLIs have pre/post tool hooks with Claude Code's decision format
(exit 2 + stderr, hookSpecificOutput.permissionDecision "deny", or
{"decision": "block"}) but their own tool names and inputs. This script is the
one hook Woven registers for each of them:
    codex     PreToolUse / PostToolUse in Woven's CODEX_HOME config.toml
              (editor/codex_hooks.py)
    gemini    BeforeTool / AfterTool in Woven's Gemini home settings.json
              (serve.py:_ensure_gemini_home)
    opencode  editor/opencode/woven-plugin.js, which calls this script from
              tool.execute.before / tool.execute.after and throws on exit 2
It translates the call into the Claude shape, runs every hook that
settings-harness.json registers for the same event and tool, and returns the
first deny (before) or the block and context (after). The Claude list stays
the single source of truth, so the runtimes cannot drift.

Translation (tool name -> Claude tool):
    Bash, run_shell_command, bash            -> Bash {command}
    apply_patch, patch                       -> one Write (added) or Edit per file
    write_file, write                        -> Write {file_path}
    replace, edit, Edit, Write               -> Edit / Write {file_path}
    view_image, read_file, read, read_many_files -> Read {file_path}
    any tool whose name ends in preview_screenshot
                                             -> mcp__claude_preview__preview_screenshot
    mcp__<server>__<tool>                    -> unchanged

It also enforces two rules Claude Code gets from an agent's `tools:` line,
which these CLIs have no equivalent for (serve.py sets the env per spawn):
    TH_CAN_DISPATCH=0  the agent has no Task tool: no /__dispatch_planner POST,
                       no woven_dispatch.py, and none of the CLI's own subagent
                       tools (task, invoke_agent, spawn_agent, ...)
    TH_REPORT_ONLY=1   the agent has no Write or Edit: no file changes

Planner spawns (TH_SPAWN_KIND=planner) are marked with agent_type, the field
Claude Code sets inside a Task subagent, so the hooks give them subagent
rights. Node runs are not marked: on Claude they are threads of their own.
Fails open on any error: a broken gate must never brick a session.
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
# Hooks written for Claude Code's own tools that mean nothing elsewhere.
SKIP = {"guard-task-wait.py"}
PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)
DISPATCH = re.compile(r"/__dispatch_planner(?!/result)")
EVENTS = {"BeforeTool": "PreToolUse", "AfterTool": "PostToolUse"}
SHELL = {"Bash", "run_shell_command", "bash", "shell"}
READS = {"view_image", "read_file", "read", "Read"}
# Each CLI's own way to start a subagent; codex also loses multi_agent.
NATIVE_AGENTS = {"task", "Task", "Agent", "spawn_agent", "invoke_agent", "delegate_to_agent",
                 "codebase_investigator"}


def _abs(cwd, path):
    return os.path.normpath(os.path.join(cwd, str(path))) if path else ""


def claude_calls(payload):
    """[(claude tool name, claude tool_input)] for one CLI tool call."""
    tool = payload.get("tool_name") or ""
    ti = payload.get("tool_input") or {}
    if not isinstance(ti, dict):
        ti = {}
    cwd = payload.get("cwd") or os.getcwd()
    path = ti.get("file_path") or ti.get("filePath") or ti.get("absolute_path") or ti.get("path")
    if tool in SHELL:
        return [("Bash", {"command": str(ti.get("command") or "")})]
    if tool in NATIVE_AGENTS:
        return [("Task", ti)]
    if tool in ("write_file", "write"):
        return [("Write", {"file_path": _abs(cwd, path)})] if path else []
    if tool in ("replace", "edit", "multiedit"):
        return [("Edit", {"file_path": _abs(cwd, path)})] if path else []
    if tool in READS:
        return [("Read", {"file_path": _abs(cwd, path)})] if path else []
    if tool == "read_many_files":
        return [("Read", {"file_path": _abs(cwd, p)}) for p in (ti.get("paths") or ti.get("include") or [])
                if isinstance(p, str)]
    if tool.endswith("preview_screenshot"):
        return [("mcp__claude_preview__preview_screenshot", ti)]
    if tool in ("apply_patch", "patch", "Edit", "Write"):
        text = str(ti.get("command") or ti.get("patch") or ti.get("patchText") or ti.get("input") or "")
        calls = []
        for m in PATCH_FILE.finditer(text):
            if m.group(1) == "Delete":
                continue
            path = m.group(2) or m.group(3)
            name = "Write" if m.group(1) == "Add" else "Edit"
            calls.append((name, {"file_path": os.path.normpath(os.path.join(cwd, path))}))
        if not calls and path:
            calls.append((tool if tool in ("Edit", "Write") else "Edit", {"file_path": _abs(cwd, path)}))
        return calls
    if tool.startswith("mcp__"):
        return [(tool, ti)]
    return []


def own_rule(event, calls):
    """The reason a rule from the agent's `tools:` line blocks this call, or None."""
    if event != "PreToolUse":
        return None
    if os.environ.get("TH_CAN_DISPATCH") == "0":
        for name, ti in calls:
            command = ti.get("command") or ""
            if name == "Task" or name == "Bash" and ("woven_dispatch" in command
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
    """A transcript the Claude hooks can read.

    The territory gate looks in the transcript for the editor-mode marker and
    for a Task call that dispatched the owning orchestrator. These CLIs
    dispatch from a shell, so each dispatched type is restated as the Task
    line the gate looks for. (OpenCode has no transcript file; its plugin
    keeps one per run and passes it.)"""
    path = payload.get("transcript_path")
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    types = set(re.findall(r'__dispatch_planner[^\n]{0,400}?\\*"type\\*"\s*:\s*\\*"([A-Za-z0-9_-]+)', text))
    types |= set(re.findall(r'woven_dispatch\.py[^\n]{0,300}?\s([A-Za-z0-9_-]+-[A-Za-z0-9_-]+)\s+<<', text))
    shim = os.path.join(os.environ.get("TMPDIR") or "/tmp",
                        "woven-cli-transcript-%s.jsonl" % (payload.get("session_id") or "x"))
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
    event = EVENTS.get(event, event)
    calls = claude_calls(payload)
    if not calls:
        return 0
    reason = own_rule(event, calls)
    if reason:
        sys.stderr.write(reason)
        return 2
    base = dict(payload)
    if os.environ.get("TH_SPAWN_KIND") == "planner":
        # A planner is these CLIs' form of a Task subagent. Node runs are not:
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

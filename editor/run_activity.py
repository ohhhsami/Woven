"""What a live run is doing right now, for the canvas avatar.

The avatar on the board plays a different animation for each kind of work,
and a small avatar follows it for each subagent the run has dispatched. This
module folds a run's events into that state:

    { "kind": <what the thread itself does now>,
      "subs": [ { "id", "type", "kind", "act" }, ... ] }

`kind` is one of KINDS. A sub's `kind` comes from its agent type (one of
AGENT_KINDS, or "other"), and `act` is the kind of the tool that subagent is
running now, so an agent type with no animation of its own still shows what
it does. The names are the whole contract with the canvas (editor/app.js,
AAB_ANIMS): a kind the canvas does not know plays the default animation.
"""
import re

import run_jobs

# What the thread itself is doing.
KINDS = ("think", "talk", "read", "search", "write", "shell", "web", "look", "delegate", "plan", "other")

# What a subagent is for, by its agent type.
AGENT_KINDS = ("look", "ds", "judge", "research", "orchestrate", "image", "vector", "motion",
               "three-d", "sound", "build", "other")

DISPATCH_TOOLS = ("Agent", "Task", "task", "spawn_agent")

_TOOL_KINDS = {
    "read": "read", "notebookread": "read", "skill": "read", "view": "read",
    "glob": "search", "grep": "search", "ls": "search", "list": "search", "toolsearch": "search",
    "write": "write", "edit": "write", "multiedit": "write", "notebookedit": "write",
    "apply_patch": "write", "patch": "write",
    "bash": "shell", "bashoutput": "shell", "killshell": "shell", "killbash": "shell",
    "shell": "shell", "exec": "shell", "exec_command": "shell",
    "webfetch": "web", "websearch": "web", "fetch": "web", "web_search": "web",
    "agent": "delegate", "task": "delegate", "spawn_agent": "delegate", "taskoutput": "delegate",
    "todowrite": "plan", "taskcreate": "plan", "taskupdate": "plan", "exitplanmode": "plan",
    "enterplanmode": "plan", "askuserquestion": "plan", "update_plan": "plan",
}
_IMAGE_RE = re.compile(r"\.(?:png|jpe?g|gif|webp|avif|bmp)$", re.I)
_LOOK_TOOL_RE = re.compile(r"screenshot|snapshot|preview_|inspect|computer|read_page|get_page_text", re.I)
_FETCH_CMD_RE = re.compile(r"(?:^|[\s;&|(])(?:curl|wget)\s")


def tool_kind(name, tool_input=None) -> str:
    """The kind of work one tool call is."""
    raw = str(name or "")
    inp = tool_input if isinstance(tool_input, dict) else {}
    if raw.startswith("mcp__"):
        return "look" if _LOOK_TOOL_RE.search(raw.rsplit("__", 1)[-1]) else "other"
    kind = _TOOL_KINDS.get(raw.lower(), "other")
    if kind == "read" and _IMAGE_RE.search(str(inp.get("file_path") or "")):
        return "look"
    if kind == "shell" and _FETCH_CMD_RE.search(str(inp.get("command") or "")):
        return "web"
    return kind


# First match wins: the checks and judges are named before the broad suffix
# rules, so a reviewing agent whose name ends in a builder suffix still reads
# as a judge.
_AGENT_RULES = (
    ("look", re.compile(r"^visual-(?:verifier|qa)$")),
    ("ds", re.compile(r"^ds-")),
    ("judge", re.compile(r"-lens$|reviewer|proposer|critic|judge")),
    ("research", re.compile(r"research|^explore$|^web-fetch$|^caretaker-|-guide$")),
    ("orchestrate", re.compile(r"orchestrator$|^plan$")),
    ("sound", re.compile(r"sound|voice|audio|-mic$")),
    ("image", re.compile(r"^raster-|photo|illustration|concept-frames|slice9|scene-composer|composition")),
    ("vector", re.compile(r"^vector-|typography")),
    ("three-d", re.compile(r"^3d$|^shader|^particle-|^s3d-|material|shader-particle|scene-builder")),
    ("motion", re.compile(r"^motion$|^lottie$|^video$|motion|anim|^polish-|interaction")),
    ("build", re.compile(r"author$|builder$|composer$|promoter$|enricher$")),
)


def agent_kind(subagent_type) -> str:
    """The kind of a subagent, by its type. Claude namespaces plugin agents
    (`woven:visual-verifier`): only the last part is read."""
    name = str(subagent_type or "").rsplit(":", 1)[-1].strip().lower()
    if not name:
        return "other"
    for kind, rule in _AGENT_RULES:
        if rule.search(name):
            return kind
    return "other"


def new() -> dict:
    return {"kind": "", "subs": {}}


def _set(act: dict, kind: str) -> bool:
    if act.get("kind") == kind:
        return False
    act["kind"] = kind
    return True


def feed(act: dict, ev) -> bool:
    """Fold one normalised agent event. True when the state changed."""
    if not isinstance(ev, dict):
        return False
    etype = ev.get("type")
    subs = act.setdefault("subs", {})
    parent = ev.get("parentToolUseId")
    changed = False
    if etype == "tool_use":
        name = ev.get("name")
        inp = ev.get("input") if isinstance(ev.get("input"), dict) else {}
        if name in DISPATCH_TOOLS and ev.get("id") and ev["id"] not in subs:
            atype = str(inp.get("subagent_type") or "").rsplit(":", 1)[-1].strip()
            subs[ev["id"]] = {"id": ev["id"], "type": atype or "subagent", "kind": agent_kind(atype),
                              "act": "", "returned": False}
            while len(subs) > 40:
                subs.pop(next(iter(subs)))
            changed = True
        if parent:
            sub = subs.get(parent)
            kind = tool_kind(name, inp)
            if sub is not None and sub.get("act") != kind:
                sub["act"] = kind
                changed = True
            return changed
        return _set(act, tool_kind(name, inp)) or changed
    if etype == "tool_result":
        sub = subs.get(ev.get("toolUseId"))
        if sub is not None and not sub.get("returned"):
            sub["returned"] = True
            changed = True
        if parent:
            return changed
        # The tool answered: the model reads the answer next.
        return _set(act, "think") or changed
    if parent or ev.get("sidechain"):
        return False
    if etype == "thinking_delta" or (etype == "system" and ev.get("subtype") == "thinking_tokens"):
        return _set(act, "think")
    if etype == "text_delta":
        return _set(act, "talk")
    if etype == "status" and ev.get("label") in ("done", "error"):
        return _set(act, "")
    return False


def stream(act: dict, frame) -> bool:
    """Fold one partial frame of the Claude CLI (`stream_event`): the start of
    a block says what the thread begins before the complete message arrives.
    True when the state changed."""
    if not isinstance(frame, dict) or frame.get("parent_tool_use_id"):
        return False
    ev = frame.get("event")
    if not isinstance(ev, dict) or ev.get("type") != "content_block_start":
        return False
    block = ev.get("content_block") if isinstance(ev.get("content_block"), dict) else {}
    btype = block.get("type")
    if btype in ("thinking", "redacted_thinking"):
        return _set(act, "think")
    if btype == "text":
        return _set(act, "talk")
    if btype in ("tool_use", "server_tool_use"):
        return _set(act, tool_kind(block.get("name"), block.get("input")))
    return False


def view(act: dict, jobs=None) -> dict:
    """What the canvas is told. A subagent is live while its job is (a
    backgrounded one answers at once and keeps working), or, with no job
    record, until its call answers."""
    by_tool = {}
    for job in (jobs or {}).values():
        if isinstance(job, dict) and job.get("toolUseId"):
            by_tool[job["toolUseId"]] = job
    subs = []
    for sub in (act.get("subs") or {}).values():
        job = by_tool.get(sub["id"])
        if job is not None:
            if job.get("status") in run_jobs.TERMINAL or job.get("waived"):
                continue
        elif sub.get("returned"):
            continue
        subs.append({"id": sub["id"], "type": sub["type"], "kind": sub["kind"], "act": sub.get("act") or ""})
    return {"kind": act.get("kind") or "", "subs": subs}

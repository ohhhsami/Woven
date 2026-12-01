"""One plan per thread, whatever runtime runs it.

Every agent CLI keeps its own step list, each in its own shape:

  Claude    TaskCreate / TaskUpdate tool calls (one step at a time), or
            TodoWrite (the whole list every call)
  Codex     the app server's `turn/plan/updated` notification (update_plan)
  Gemini    write_todos, renamed TodoWrite by GEMINI_TOOL_NAMES. Headless
            mode only: the ACP driver gets no tool arguments and 0.64.0 sends
            no ACP `plan` update, so an ACP thread has no plan to show.
  OpenCode  the `todowrite` tool, and the server's `todo.updated` event

`observe` folds those into ONE event the chat strip reads:

  {"type": "plan", "runtime": ..., "items": [{id, subject, activeForm, status}]}

Each plan event is a full snapshot: the latest one is the plan, so a reader
never replays the steps and a reopened thread shows the list it ended with.
Statuses are pending / in_progress / completed / cancelled.
"""
import copy
import re

STATUSES = ("pending", "in_progress", "completed", "cancelled")
_STATUS_ALIASES = {"inprogress": "in_progress", "in-progress": "in_progress", "active": "in_progress",
                   "done": "completed", "complete": "completed", "canceled": "cancelled"}


def new_state():
    return {"items": [], "created": {}, "seq": 0}


def status(value):
    s = str(value or "pending").strip().lower()
    s = _STATUS_ALIASES.get(s, s)
    return s if s in STATUSES else "pending"


def _item(ident, subject, active="", state="pending", description=""):
    item = {"id": str(ident), "subject": str(subject or "Step").strip() or "Step",
            "activeForm": str(active or "").strip(), "status": status(state)}
    # The Tasks panel shows a step's longer description under its title.
    if description and str(description).strip() != item["subject"]:
        item["description"] = str(description).strip()
    return item


def from_todos(todos):
    """Claude TodoWrite {content, activeForm, status}, Gemini write_todos
    {description, status} and OpenCode todowrite {content, status, id}."""
    out = []
    for i, t in enumerate(todos or []):
        if not isinstance(t, dict):
            continue
        out.append(_item(t.get("id") or i + 1, t.get("content") or t.get("description") or t.get("subject"),
                         t.get("activeForm"), t.get("status")))
    return out


def from_codex(plan):
    """turn/plan/updated: [{step, status: pending | inProgress | completed}]."""
    return [_item(i + 1, s.get("step"), "", s.get("status"))
            for i, s in enumerate(plan or []) if isinstance(s, dict)]


def event(runtime, items, explanation=None):
    ev = {"type": "plan", "runtime": runtime, "items": items}
    if explanation:
        ev["explanation"] = explanation
    return ev


def _snapshot(plan, runtime, before):
    if plan["items"] == before:
        return None
    return event(runtime, copy.deepcopy(plan["items"]))


def observe(plan, ev, runtime):
    """Fold one run event into `plan`. Returns the plan event to publish when
    the list changed, else None. A subagent's own list (sidechain) is its
    work, not the thread's, and is skipped."""
    if not isinstance(ev, dict) or ev.get("sidechain") or ev.get("parentToolUseId"):
        return None
    kind = ev.get("type")
    before = copy.deepcopy(plan["items"])
    if kind == "plan":
        # A driver that reports the plan natively (codex, opencode server).
        plan["items"] = copy.deepcopy(ev.get("items") or [])
        # A rehydrated thread resumes numbering after its last task.
        plan["seq"] = max([plan["seq"]] + [int(i["id"]) for i in plan["items"] if str(i.get("id")).isdigit()])
        return None
    if kind == "tool_use":
        name = str(ev.get("name") or "")
        inp = ev.get("input") if isinstance(ev.get("input"), dict) else {}
        if name in ("TodoWrite", "todowrite"):
            # The OpenCode server shows a tool before its arguments land
            # (input {}): only a real list replaces the plan.
            if not isinstance(inp.get("todos"), list):
                return None
            plan["items"] = from_todos(inp["todos"])
            return _snapshot(plan, runtime, before)
        if name == "TaskCreate":
            plan["seq"] += 1
            ident = str(plan["seq"])
            plan["created"][ev.get("id")] = ident
            plan["items"] = [i for i in plan["items"] if i["id"] != ident]
            plan["items"].append(_item(ident, inp.get("subject") or inp.get("description"), inp.get("activeForm"),
                                       description=inp.get("description")))
            return _snapshot(plan, runtime, before)
        if name == "TaskUpdate":
            ident = str(inp.get("taskId")) if inp.get("taskId") is not None else None
            hit = next((i for i in plan["items"] if i["id"] == ident), None)
            if not hit:
                return None
            if inp.get("status") == "deleted":
                plan["items"] = [i for i in plan["items"] if i is not hit]
            else:
                if inp.get("status"):
                    hit["status"] = status(inp["status"])
                if inp.get("subject"):
                    hit["subject"] = str(inp["subject"])
                if inp.get("activeForm"):
                    hit["activeForm"] = str(inp["activeForm"])
                if inp.get("description"):
                    hit["description"] = str(inp["description"])
            return _snapshot(plan, runtime, before)
        return None
    if kind == "tool_result":
        # The harness numbers tasks itself ("Task #N created"). Creation
        # order normally matches it; when it does not, its number wins, since
        # TaskUpdate addresses that number.
        ident = plan["created"].pop(ev.get("toolUseId"), None)
        if ident is None:
            return None
        m = re.search(r"Task #(\d+)", str(ev.get("content") or ""))
        if not m or m.group(1) == ident:
            return None
        for i in plan["items"]:
            if i["id"] == ident:
                i["id"] = m.group(1)
        plan["seq"] = max(plan["seq"], int(m.group(1)))
        return _snapshot(plan, runtime, before)
    return None

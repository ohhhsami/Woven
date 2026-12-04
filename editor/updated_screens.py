"""updated_screens.py - the screens an agent says its turn changed.

A reply that changed what a page shows ends with one block:

    <updated-screens>
    [{"page": "source/sample-portal/orders.html", "label": "Orders, filter open",
      "search": "?role=manager", "hash": "#open",
      "steps": [{"t": "click", "sel": "#filter-toggle"}]}]
    </updated-screens>

An entry may also carry `notes`, [{"sel", "text"}], what changed on that
screen and where, and `flow`, [{"sel", "to", "text"}], the ways out of that
screen to another screen of the block (`to` is that screen's position). The
agent writes them only when a message asked for them (NOTES_MESSAGE,
FLOW_MESSAGE; canvas_parts / canvas_message).

The chat draws it as a button per screen that opens the screen in Preview.
The canvas adds a frame for each screen no frame shows. The canvas reads the
list from /__runs, so the daemon folds it out of the run's own text here, one
event at a time (the same shape as the gate tracker in serve.py: no rescan of
the event log per poll).

A turn that names no screen (or names a page with no state) still opened its
pages somewhere: its checks load each page at the address that shows the
change. The tracker keeps the last address per page from the turn's tool
calls (`opened`), and the canvas pins an unnamed page there instead of at a
bare load, which on a page that reads a record from its query shows nothing.

A check (/__qa/run) also says which state the change shows in, as steps: the
tab to press, the dialog to open. `note_check` keeps that state per page, so
the frame opens on the tab or the dialog, not on the page behind it.

feed(tracker, ev_type, data) -> tracker     tracker = {"buf", "screens", "opened", "checked"}
note_check(tracker, page, query, states)    a check ran on a page
parse(text) -> list of cleaned screens (the LAST block in the text wins)
opened(tracker) -> [{"path", "search", "hash", "steps"?, "label"?}], oldest first

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

import json
import re

_BLOCK_RE = re.compile(r"<updated-screens\b[^>]*>([\s\S]*?)</updated-screens>", re.I)
_PAGE_RE = re.compile(r"^source/[A-Za-z0-9_.\-/]+\.html?$")
# The block closes the reply, so the tail of the turn's text is enough.
_BUF_KEEP = 48000
_MAX_SCREENS = 24
_MAX_STEPS = 40
_STEP_KINDS = ("click", "input", "select", "key")
_MAX_NOTES = 6

# Folded into a message when the user has "Annotate" on (Canvas post-update,
# serve.py _mode_send). The canvas draws each note as a box on the element,
# a post-it beside the frame and a line between them.
NOTES_MESSAGE = (
    "\n\n<canvas-notes>\n"
    "The user wants each changed screen annotated on the canvas, and only with what the screen itself "
    "does not show. In your `<updated-screens>` block, give an entry a `notes` array, at most "
    + str(_MAX_NOTES) + " items: "
    '`{"sel": "#order-submit", "text": "Blocked while the customer has an unpaid order: '
    'only one open order per customer is allowed."}`. '
    "A note says the logic behind an element: the rule or condition that shows, hides, enables or blocks it, "
    "a check or calculation it runs, who may use it, what it saves, and what it starts on another screen or "
    "for another role. Do not write a note for what a person sees by looking: a new label, a moved button, "
    "a restyle, a renamed field. An entry with no such logic takes no `notes`. "
    "`sel` is a CSS selector that matches the ONE element the logic belongs to, in the state the entry names: "
    "prefer an id, a `data-testid` or a `name`. `text` is one or two plain sentences. "
    "Logic with no single element (a page-wide rule) takes `sel` \"\".\n"
    "</canvas-notes>"
)

# Folded into a message when the user has "Flow" on (Canvas post-update).
# The canvas lays the screens out in the order a person walks them and draws
# an arrow from the element they press to the screen it opens.
_MAX_FLOW = 6
FLOW_MESSAGE = (
    "\n\n<canvas-flow>\n"
    "The user wants the changed screens shown on the canvas as a flow: how a person moves from one screen to the next. "
    "In your `<updated-screens>` block, list the screens in the order a person walks them, and include an unchanged "
    "screen when it is the step that leads into or out of a changed one (its `label` says it is unchanged). "
    "Give an entry a `flow` array, at most " + str(_MAX_FLOW) + " items, one per way out of that screen to another "
    'screen of the block: `{"sel": "#order-submit", "to": 2, "text": "Submit order"}`. '
    "`to` is the 0-based position of the screen it opens in your block. `sel` is a CSS selector that matches the "
    "ONE element the person presses, in the state the entry names: prefer an id, a `data-testid` or a `name`; "
    "\"\" when no single element does it (a redirect, a timer). `text` is the action in a few words. "
    "A screen opened as a dialog or panel of the same page is its own entry, reached by the press that opens it. "
    "Only real ways the prototype moves between these screens, never invented ones.\n"
    "</canvas-flow>"
)


def canvas_parts(raw) -> set:
    """What a message asks of the canvas (Canvas post-update), from the
    composer's `canvasNotes` field or the canvas poll: True or "1" is
    Annotate alone (older clients), else a comma list of "notes" and "flow"."""
    if raw is True or raw == 1:
        return {"notes"}
    if not isinstance(raw, str):
        return set()
    if raw.strip() == "1":
        return {"notes"}
    return {p.strip() for p in raw.split(",") if p.strip() in ("notes", "flow")}


def canvas_message(parts) -> str:
    """The text folded into a building message for the canvas `parts`."""
    parts = parts or set()
    return (NOTES_MESSAGE if "notes" in parts else "") + (FLOW_MESSAGE if "flow" in parts else "")


# A page address inside a tool call: the path, then a query and/or a hash.
_ADDR_RE = re.compile(
    r"([A-Za-z0-9_.\-/]*[A-Za-z0-9_\-]\.html?)(\?[^\s\"'\\`<>)#]*)?(#[^\s\"'\\`<>)]*)?")
# Query keys that are Woven's own, never the page's.
_OWN_KEYS = ("project", "embed", "run", "node")
_MAX_OPENED = 40


def new_tracker() -> dict:
    return {"buf": "", "screens": [], "opened": {}}


def _page_query(search: str) -> str:
    parts = [p for p in search.lstrip("?").split("&") if p]
    keep = [p for p in parts if p.split("=", 1)[0] not in _OWN_KEYS and not p.startswith("__")]
    return ("?" + "&".join(keep)) if keep else ""


def _scan_opened(seen: dict, text: str) -> None:
    """Record every page address in `text` (last one per page wins)."""
    if ".htm" not in text:
        return
    for m in _ADDR_RE.finditer(text):
        if not (m.group(2) or m.group(3)):
            continue
        path = m.group(1).lstrip("/")
        if path.startswith("source/"):
            path = path[len("source/"):]
        parts = path.split("/")
        if not path or ".." in parts or any(x.startswith(".") for x in parts):
            continue
        search = _page_query(m.group(2) or "")[:300]
        anchor = (m.group(3) or "")[:200]
        if anchor == "#":
            anchor = ""
        if not search and not anchor:
            continue
        seen.pop(path, None)
        seen[path] = {"path": path, "search": search, "hash": anchor}
        while len(seen) > _MAX_OPENED:
            seen.pop(next(iter(seen)))


# A check's step ({"type", "selector"}, tools/qa/visual_qa.py run_step) as
# the step a pinned frame replays (editor/proto-steps.js). A hover or a
# pointer move has no replay and is left out.
_CHECK_STEP = {"click": "click", "check": "click", "fill": "input", "select": "select", "key": "key"}


def _check_steps(steps) -> list:
    out = []
    for step in (steps if isinstance(steps, list) else [])[:_MAX_STEPS]:
        if not isinstance(step, dict):
            continue
        kind = _CHECK_STEP.get(step.get("type"))
        if not kind:
            continue
        one = _clean_step({"t": kind, "sel": step.get("selector"), "value": step.get("value"),
                           "key": step.get("key", "Enter")})
        if one:
            out.append(one)
    return out


def note_check(tracker, page, query, states) -> None:
    """A check ran on `page` (project-relative) at `query`, in the scoped
    `states` ([{label, query, steps}], the states the change shows in). The
    first state that takes steps is where the change is, a tab, a dialog or
    an open panel, so that is the state kept for the page; with none, the
    address alone is kept. The latest check of a page wins."""
    if not isinstance(tracker, dict):
        return
    path = str(page or "").lstrip("/").split("?")[0].split("#")[0]
    if path.startswith("source/"):
        path = path[len("source/"):]
    parts = path.split("/")
    if not re.search(r"\.html?$", path) or ".." in parts or any(x.startswith(".") for x in parts):
        return
    entry = {"path": path, "search": _page_query(str(query or ""))[:300], "hash": ""}
    for st in (states if isinstance(states, list) else []):
        if not isinstance(st, dict):
            continue
        steps = _check_steps(st.get("steps"))
        if not steps:
            continue
        both = "&".join(q for q in (str(query or "").lstrip("?").strip("&"),
                                    str(st.get("query") or "").lstrip("?").strip("&")) if q)
        keys = {}
        for part in both.split("&"):
            if part:
                keys[part.split("=", 1)[0]] = part
        entry["search"] = _page_query("&".join(keys.values()))[:300]
        entry["steps"] = steps
        label = _clip(st.get("label"), 80)
        if label:
            entry["label"] = label
        break
    if not entry["search"] and not entry.get("steps"):
        return
    checked = tracker.get("checked")
    if not isinstance(checked, dict):
        checked = tracker["checked"] = {}
    checked.pop(path, None)
    checked[path] = entry
    while len(checked) > _MAX_OPENED:
        checked.pop(next(iter(checked)))


def opened(tracker) -> list:
    """Where the turn opened its pages, oldest first: {path, search, hash} and,
    from a check's scoped state, {steps, label}. `path` is the page with any
    leading `source/` dropped; it may be only the file name. What a check
    ran on comes last, so it wins over an address seen in a tool call."""
    if not isinstance(tracker, dict):
        return []
    seen = tracker.get("opened") if isinstance(tracker.get("opened"), dict) else {}
    checked = tracker.get("checked") if isinstance(tracker.get("checked"), dict) else {}
    return [v for k, v in seen.items() if k not in checked] + list(checked.values())


def _clip(value, limit: int) -> str:
    return str(value if value is not None else "").strip()[:limit]


def _clean_step(step):
    if not isinstance(step, dict):
        return None
    kind = step.get("t")
    sel = _clip(step.get("sel"), 400)
    if kind not in _STEP_KINDS or not sel:
        return None
    out = {"t": kind, "sel": sel}
    if kind == "input":
        out["value"] = str(step.get("value") if step.get("value") is not None else "")[:2000]
        if step.get("rich"):
            out["rich"] = True
    elif kind == "select":
        value = step.get("value")
        if not isinstance(value, list):
            value = [value]
        out["value"] = [str(v)[:200] for v in value if v is not None][:20]
    elif kind == "key":
        if step.get("key") not in ("Enter", "Escape"):
            return None
        out["key"] = step["key"]
    return out


def _clean_screen(item):
    if not isinstance(item, dict):
        return None
    page = _clip(item.get("page") or item.get("path"), 300).lstrip("/")
    if not _PAGE_RE.match(page) or ".." in page.split("/"):
        return None
    # Dot files are Woven's own (detached copies, drafts), never a screen.
    if any(part.startswith(".") for part in page.split("/")):
        return None
    out = {"page": page, "label": _clip(item.get("label"), 80)}
    search = _clip(item.get("search"), 300)
    if search and search != "?":
        out["search"] = search if search.startswith("?") else "?" + search
    anchor = _clip(item.get("hash"), 200)
    if anchor and anchor != "#":
        out["hash"] = anchor if anchor.startswith("#") else "#" + anchor
    steps = item.get("steps")
    if isinstance(steps, list):
        cleaned = [s for s in (_clean_step(x) for x in steps[:_MAX_STEPS]) if s]
        if cleaned:
            out["steps"] = cleaned
    notes = item.get("notes")
    if isinstance(notes, list):
        kept = []
        for note in notes:
            if not isinstance(note, dict):
                continue
            text = _clip(note.get("text"), 400)
            if text:
                kept.append({"sel": _clip(note.get("sel"), 400), "text": text})
            if len(kept) >= _MAX_NOTES:
                break
        if kept:
            out["notes"] = kept
    flow = item.get("flow")
    if isinstance(flow, list):
        kept = []
        for edge in flow:
            if not isinstance(edge, dict):
                continue
            to = edge.get("to")
            if isinstance(to, bool) or not isinstance(to, int) or to < 0:
                continue
            kept.append({"sel": _clip(edge.get("sel"), 400), "to": to, "text": _clip(edge.get("text"), 80)})
            if len(kept) >= _MAX_FLOW:
                break
        if kept:
            out["flow"] = kept
    return out


def parse(text) -> list:
    """The screens named by the LAST <updated-screens> block in `text`.
    Anything malformed is dropped, never raised: a bad block is no block."""
    if not text or "<updated-screens" not in text:
        return []
    blocks = _BLOCK_RE.findall(text)
    if not blocks:
        return []
    body = blocks[-1].strip()
    body = re.sub(r"^```[^\n]*\n?", "", body)
    body = re.sub(r"\n?```\s*$", "", body).strip()
    try:
        data = json.loads(body)
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get("screens") if isinstance(data.get("screens"), list) else [data]
    if not isinstance(data, list):
        return []
    out, seen = [], {}
    # A flow edge names its target by position in the block; entries dropped
    # or merged here move the positions, so each one is mapped to the kept
    # screen it became (or dropped with it).
    where = {}
    for i, item in enumerate(data):
        screen = _clean_screen(item)
        if not screen:
            continue
        key = json.dumps([screen["page"], screen.get("search"), screen.get("hash"), screen.get("steps")], sort_keys=True)
        if key in seen:
            where[i] = seen[key]
            continue
        if len(out) >= _MAX_SCREENS:
            continue
        seen[key] = where[i] = len(out)
        out.append(screen)
    for k, screen in enumerate(out):
        flow = screen.pop("flow", None)
        if not flow:
            continue
        kept, have = [], set()
        for edge in flow:
            to = where.get(edge["to"])
            if to is None or to == k or (to, edge["sel"]) in have:
                continue
            have.add((to, edge["sel"]))
            kept.append(dict(edge, to=to))
        if kept:
            screen["flow"] = kept
    return out


def feed(tracker, ev_type, data) -> dict:
    """Fold ONE run event into the tracker and return it. A user message
    starts a turn (the last turn's list is dropped), the main thread's text
    is kept by its tail, and the turn's `done` reads the block out of it."""
    t = tracker if isinstance(tracker, dict) else new_tracker()
    d = data if isinstance(data, dict) else {}
    if ev_type == "user_message":
        result = new_tracker()
        context = d.get("turnContext") or t.get("turnContext")
        if context:
            result["turnContext"] = {k: context[k] for k in ("surface", "canvasPost") if k in context}
        return result
    if ev_type != "agent":
        return t
    kind = d.get("type")
    # A check that loads the page usually runs in a subagent, so tool calls
    # count from every thread. The block below is the main thread's only.
    if kind == "tool_use":
        try:
            if not isinstance(t.get("opened"), dict):
                t["opened"] = {}
            _scan_opened(t["opened"], json.dumps(d.get("input"), ensure_ascii=False)[:20000])
        except Exception:
            pass
        return t
    if d.get("sidechain") or d.get("parentToolUseId"):
        return t
    if kind in ("text_delta", "text"):
        chunk = d.get("delta" if kind == "text_delta" else "text") or ""
        if chunk:
            t["buf"] = ((t.get("buf") or "") + str(chunk))[-_BUF_KEEP:]
    elif kind == "status" and d.get("label") in ("done", "error"):
        text = t.get("buf") or ""
        if d.get("result"):
            text += "\n" + str(d.get("result"))
        t["screens"] = parse(text)
        t["buf"] = ""
    return t

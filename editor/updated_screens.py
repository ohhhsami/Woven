"""updated_screens.py - the screens an agent says its turn changed.

A reply that changed what a page shows ends with one block:

    <updated-screens>
    [{"page": "source/sample-portal/orders.html", "label": "Orders, filter open",
      "search": "?role=manager", "hash": "#open",
      "steps": [{"t": "click", "sel": "#filter-toggle"}]}]
    </updated-screens>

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

feed(tracker, ev_type, data) -> tracker     tracker = {"buf", "screens", "opened"}
parse(text) -> list of cleaned screens (the LAST block in the text wins)
opened(tracker) -> [{"path", "search", "hash"}], oldest first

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


def opened(tracker) -> list:
    """The addresses the turn opened its pages at, oldest first. `path` is the
    page with any leading `source/` dropped; it may be only the file name."""
    seen = (tracker or {}).get("opened") if isinstance(tracker, dict) else None
    return list(seen.values()) if isinstance(seen, dict) else []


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
    out, seen = [], set()
    for item in data:
        screen = _clean_screen(item)
        if not screen:
            continue
        key = json.dumps([screen["page"], screen.get("search"), screen.get("hash"), screen.get("steps")], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(screen)
        if len(out) >= _MAX_SCREENS:
            break
    return out


def feed(tracker, ev_type, data) -> dict:
    """Fold ONE run event into the tracker and return it. A user message
    starts a turn (the last turn's list is dropped), the main thread's text
    is kept by its tail, and the turn's `done` reads the block out of it."""
    t = tracker if isinstance(tracker, dict) else new_tracker()
    d = data if isinstance(data, dict) else {}
    if ev_type == "user_message":
        return new_tracker()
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
    if kind == "text_delta":
        chunk = d.get("delta") or ""
        if chunk:
            t["buf"] = ((t.get("buf") or "") + str(chunk))[-_BUF_KEEP:]
    elif kind == "status" and d.get("label") in ("done", "error"):
        text = t.get("buf") or ""
        if d.get("result"):
            text += "\n" + str(d.get("result"))
        t["screens"] = parse(text)
        t["buf"] = ""
    return t

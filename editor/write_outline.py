"""write_outline.py - what an agent's file write holds, as a short outline.

The canvas shows, above the working avatar, the elements an agent is writing:
a heading, a button, an input. The outline of a Write / Edit / MultiEdit
call's new text is an ordered list of [tag, hint] pairs for HTML (hint = an
input's type, or a few words of a heading, button, link or label), or one
[ext, ""] pair for a file that is not HTML. /__runs reports it per live run
as `writing`.

Two sources. The complete call (every runtime): outline(). And, on the Claude
runtime, the call while the model is still typing it: the CLI's partial
frames carry the tool input as pieces of JSON text, stream_feed() reads the
file path and the text so far out of them, and the outline then also names
the element that is half written (`partial`).

outline(tool_name, tool_input) -> list of [tag, hint] (may be empty)
stream_new() / stream_feed(tracker, frame, now) -> None, or
    {toolUseId, name, path, tags, partial} when the outline changed

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

import json
import re

MAX_TAGS = 80
WRITE_TOOLS = ("Write", "Edit", "MultiEdit")
# A partial write is read again at most this often (seconds).
_STREAM_EVERY = 0.25
_HINT_LEN = 18
# Never drawn: document plumbing and inline text runs.
_SKIP = frozenset((
    "html", "head", "body", "meta", "link", "title", "script", "style", "base", "noscript",
    "br", "hr", "wbr", "span", "b", "i", "em", "strong", "small", "u", "s", "code", "sub", "sup",
    "path", "g", "circle", "rect", "line", "polyline", "polygon", "ellipse", "defs", "use",
    "tbody", "thead", "tfoot", "colgroup", "col", "option", "optgroup", "source", "track",
))
_TEXT_HINT = frozenset(("h1", "h2", "h3", "h4", "h5", "h6", "button", "a", "label", "summary", "legend", "th"))
_HIDDEN_RE = re.compile(r"<(script|style)\b[^>]*>[\s\S]*?(?:</\1\s*>|$)|<!--[\s\S]*?(?:-->|$)", re.I)
_TAG_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9-]*)\b([^<>]*)>([^<]*)")
_TYPE_RE = re.compile(r"""\btype\s*=\s*["']?([a-zA-Z-]+)""")


_OPEN_TAIL_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9-]*)[^<>]*$")


def _html_outline(text: str, live: bool = False):
    """[tag, hint] pairs of `text`. With `live` the text is still being
    typed: returns (pairs, partial), where `partial` is the tag of the
    element at the end that is not finished yet (its tag is open, or its
    words still run to the end of the text), else ""."""
    out = []
    body = _HIDDEN_RE.sub(" ", text or "")
    partial = ""
    if live:
        tail = _OPEN_TAIL_RE.search(body)
        if tail:
            partial = tail.group(1).lower()
            body = body[:tail.start()]
    last_end = -1
    for m in _TAG_RE.finditer(body):
        tag = m.group(1).lower()
        if tag in _SKIP:
            continue
        last_end = m.end()
        hint = ""
        if tag == "input":
            t = _TYPE_RE.search(m.group(2) or "")
            hint = (t.group(1).lower() if t else "text")
        elif tag in _TEXT_HINT:
            hint = re.sub(r"\s+", " ", m.group(3) or "").strip()[:_HINT_LEN]
            # A template expression is not a label.
            if "{" in hint or "$" in hint:
                hint = ""
        out.append([tag[:24], hint])
    if not live:
        return out
    # The last element's words are still being typed: it is not done.
    if not partial and out and last_end == len(body) and out[-1][0] in _TEXT_HINT:
        partial = out.pop()[0]
    if partial in _SKIP:
        partial = ""
    return out, partial


def _outline_of(path: str, text: str, live: bool):
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    if ext in ("html", "htm"):
        return _html_outline(text, live) if live else (_html_outline(text), "")
    # An HTML string inside a script still names the elements being built.
    if ext in ("js", "jsx", "ts", "tsx", "mjs") and "<" in text:
        tags, partial = _html_outline(text, True) if live else (_html_outline(text), "")
        if len(tags) >= 2:
            return tags, partial
    return ([[ext[:8], ""]] if ext else []), ""


def outline(tool_name, tool_input) -> list:
    """The outline of one complete write call's new text. Empty when the
    call writes nothing drawable. Not capped: the caller keeps the tail."""
    inp = tool_input if isinstance(tool_input, dict) else {}
    path = str(inp.get("file_path") or inp.get("notebook_path") or "")
    if tool_name == "Write":
        text = inp.get("content")
    elif tool_name == "Edit":
        text = inp.get("new_string")
    elif tool_name == "MultiEdit":
        edits = inp.get("edits") if isinstance(inp.get("edits"), list) else []
        text = "\n".join(str(e.get("new_string") or "") for e in edits if isinstance(e, dict))
    else:
        return []
    return _outline_of(path, text if isinstance(text, str) else "", False)[0]


# ── the call while it is being typed ──────────────────────────────────────
def _field_re(name: str):
    # The string value of a top-level-looking key, as far as it has been
    # typed. Inside a JSON string every quote is escaped, so this never
    # matches the same word quoted in the file's own text.
    return re.compile(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)' % name)


_PATH_RE = re.compile(r'"(?:file_path|notebook_path)"\s*:\s*"((?:[^"\\]|\\.)*)"')
_CONTENT_RE = _field_re("content")
_NEW_RE = _field_re("new_string")


def _unescape(raw: str) -> str:
    """A JSON string body that may stop in the middle of an escape."""
    for cut in range(0, 7):
        body = raw[:len(raw) - cut] if cut else raw
        try:
            return json.loads('"' + body + '"')
        except ValueError:
            continue
    return ""


def stream_new() -> dict:
    return {"blocks": {}}


def _stream_read(block: dict):
    raw = "".join(block["json"])
    m = _PATH_RE.search(raw)
    if not m:
        return None
    path = _unescape(m.group(1))
    if block["name"] == "Write":
        found = _CONTENT_RE.search(raw)
        text = _unescape(found.group(1)) if found else ""
    else:
        text = "\n".join(_unescape(g) for g in _NEW_RE.findall(raw))
    tags, partial = _outline_of(path, text, True)
    return path, tags, partial


def stream_feed(tracker: dict, frame, now: float):
    """Fold ONE `stream_event` frame of the Claude CLI. Returns the write's
    outline when it changed, else None. A frame of any other shape is
    ignored."""
    ev = frame.get("event") if isinstance(frame, dict) else None
    if not isinstance(ev, dict):
        return None
    blocks = tracker.setdefault("blocks", {})
    parent = frame.get("parent_tool_use_id") or ""
    kind = ev.get("type")
    if kind == "message_start":
        for key in [k for k in blocks if k[0] == parent]:
            del blocks[key]
        return None
    key = (parent, ev.get("index"))
    if kind == "content_block_start":
        cb = ev.get("content_block") or {}
        if cb.get("type") == "tool_use" and cb.get("name") in WRITE_TOOLS:
            blocks[key] = {"id": cb.get("id"), "name": cb.get("name"), "json": [], "at": 0.0, "sig": None}
        return None
    block = blocks.get(key)
    if not block:
        return None
    done = kind == "content_block_stop"
    if kind == "content_block_delta":
        delta = ev.get("delta") or {}
        if delta.get("type") != "input_json_delta":
            return None
        block["json"].append(str(delta.get("partial_json") or ""))
        if now - block["at"] < _STREAM_EVERY:
            return None
    elif not done:
        return None
    block["at"] = now
    if done:
        del blocks[key]
    read = _stream_read(block)
    if not read:
        return None
    path, tags, partial = read
    if done:
        partial = ""
    sig = (len(tags), partial)
    if sig == block["sig"] and not done:
        return None
    block["sig"] = sig
    if not tags and not partial:
        return None
    return {"toolUseId": block["id"], "name": block["name"], "path": path, "tags": tags, "partial": partial}

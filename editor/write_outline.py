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

The card also draws the real markup, with the page's own styles. preview()
cuts it out of the same text: the page's style tags and stylesheet links
(`head`), and the end of the body (`body`): the last part that was typed,
with the open tags of its ancestors put back in front so classes and layout
still apply. Scripts and comments are removed. It is pushed to the canvas
with the outline and is never stored on the run or sent on /__runs (it can
be tens of kilobytes).

outline(tool_name, tool_input) -> list of [tag, hint] (may be empty)
preview(tool_name, tool_input) -> {head, body, bodyClass} or None
stream_new() / stream_feed(tracker, frame, now) -> None, or
    {toolUseId, name, path, tags, partial, html, done} when the outline
    changed (`done`: the call is typed to its end)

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


# ── the real markup, for the card to draw ─────────────────────────────────
_BODY_KEEP = 12000
_HEAD_KEEP = 30000
_SCRIPT_RE = re.compile(r"<script\b[^>]*>[\s\S]*?(?:</script\s*>|$)|<!--[\s\S]*?(?:-->|$)", re.I)
_BODY_RE = re.compile(r"<body\b([^>]*)>", re.I)
_HEAD_BITS_RE = re.compile(r"<style\b[^>]*>[\s\S]*?</style\s*>|<link\b[^>]*>", re.I)
_CLASS_RE = re.compile(r"""\bclass\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_ANY_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)\b([^<>]*)>")
_VOID = frozenset(("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"))


def _open_chain(html: str) -> str:
    """The open tags of the elements still open at the end of `html`."""
    stack = []
    for m in _ANY_TAG_RE.finditer(html):
        tag = m.group(2).lower()
        if tag in _VOID or m.group(3).rstrip().endswith("/"):
            continue
        if m.group(1):
            for i in range(len(stack) - 1, -1, -1):
                if stack[i][0] == tag:
                    del stack[i:]
                    break
        else:
            stack.append((tag, m.group(0)))
    return "".join(text for _, text in stack[-12:])


def _preview_of(path: str, text: str, live: bool):
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    if ext not in ("html", "htm"):
        return None
    doc = _SCRIPT_RE.sub("", text or "")
    if live:
        # A tag that is still being typed is not markup yet.
        doc = re.sub(r"<[^<>]*$", "", doc)
    found = _BODY_RE.search(doc)
    low = doc[:400].lower()
    if found:
        head_part, body = doc[:found.start()], doc[found.end():]
        cls = _CLASS_RE.search(found.group(1) or "")
        body_class = (cls.group(1) or cls.group(2) or "") if cls else ""
    elif "<html" in low or "<!doctype" in low or "<head" in low:
        head_part, body, body_class = doc, "", ""      # still in the head
    else:
        head_part, body, body_class = "", doc, ""      # a fragment (an edit)
    body = re.sub(r"</body\s*>[\s\S]*$", "", body, flags=re.I)
    head = "".join(_HEAD_BITS_RE.findall(head_part))[:_HEAD_KEEP]
    if len(body) > _BODY_KEEP:
        cut = body.find("<", len(body) - _BODY_KEEP)
        if cut < 0:
            cut = len(body) - _BODY_KEEP
        body = _open_chain(body[:cut]) + body[cut:]
    if not body.strip():
        return None
    return {"head": head, "body": body, "bodyClass": body_class[:300]}


def _call_text(tool_name, inp):
    if tool_name == "Write":
        return inp.get("content")
    if tool_name == "Edit":
        return inp.get("new_string")
    if tool_name == "MultiEdit":
        edits = inp.get("edits") if isinstance(inp.get("edits"), list) else []
        return "\n".join(str(e.get("new_string") or "") for e in edits if isinstance(e, dict))
    return None


def preview(tool_name, tool_input):
    """The real markup of one complete write call, for the card to draw."""
    inp = tool_input if isinstance(tool_input, dict) else {}
    text = _call_text(tool_name, inp)
    if not isinstance(text, str):
        return None
    return _preview_of(str(inp.get("file_path") or ""), text, False)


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
    return path, tags, partial, _preview_of(path, text, True)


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
    path, tags, partial, html = read
    if done:
        partial = ""
    # Words typed into the same element change the markup, not the outline.
    sig = (len(tags), partial, len(html["body"]) if html else 0)
    if sig == block["sig"] and not done:
        return None
    block["sig"] = sig
    if not tags and not partial:
        return None
    return {"toolUseId": block["id"], "name": block["name"], "path": path, "tags": tags, "partial": partial, "html": html,
            "done": done}

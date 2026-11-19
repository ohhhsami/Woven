"""write_outline.py - what an agent's file write holds, as a short outline.

The canvas shows, above the working avatar, the elements an agent is writing:
a heading, a button, an input. The daemon sees a Write / Edit / MultiEdit
call when it is complete, so the outline is built from that call's new text:
an ordered list of [tag, hint] pairs for HTML (hint = an input's type, or a
few words of a heading, button, link or label), or one [ext, ""] pair for a
file that is not HTML. /__runs reports it per live run as `writing`.

outline(tool_name, tool_input) -> list of [tag, hint] (may be empty)

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

import re

MAX_TAGS = 80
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


def _html_outline(text: str) -> list:
    out = []
    body = _HIDDEN_RE.sub(" ", text or "")
    for m in _TAG_RE.finditer(body):
        tag = m.group(1).lower()
        if tag in _SKIP:
            continue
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
        if len(out) >= MAX_TAGS:
            break
    return out


def outline(tool_name, tool_input) -> list:
    """The outline of one write call's new text. Empty when the call writes
    nothing drawable."""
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
    text = text if isinstance(text, str) else ""
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    if ext in ("html", "htm"):
        return _html_outline(text)
    # An HTML string inside a script still names the elements being built.
    if ext in ("js", "jsx", "ts", "tsx", "mjs") and "<" in text:
        tags = _html_outline(text)
        if len(tags) >= 2:
            return tags
    return [[ext[:8], ""]] if ext else []

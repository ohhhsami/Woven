#!/usr/bin/env python3
"""ds_paste.py - place design-system components by COPYING them, not retyping them.

For a document design system (DESIGN.md + styles.css + gallery.html). Every
specimen in the gallery becomes a snippet; a page asks for one with a
<ds-paste> marker and this script swaps the marker for the snippet's exact
markup, changing only what the marker names. Stdlib only, Python 3.9+, no
Woven needed: a copy of this file ships in design-systems/<id>/paste/ next to
the snippets it reads. Chrome is used only when the gallery renders with JS.

    python3 ds_paste.py snippets                 rebuild snippets.json + SNIPPETS.md from the gallery
    python3 ds_paste.py show c-button/primary    one snippet's markup and parts
    python3 ds_paste.py expand PAGE...           replace <ds-paste> markers with snippet markup
    python3 ds_paste.py update PAGE...           re-paste instances from the current snippets, keeping page content
    python3 ds_paste.py check PAGE...            markers expanded, instances still match their snippet
    add --ds-dir design-systems/<id> when running the copy in editor/tools/ds

Marker:
    <ds-paste ref="c-card/default" title="Orders" link.href="/orders" class="fa-card" remove="footer">
      <template part="body"><p>Page markup, or more ds-paste markers.</p></template>
    </ds-paste>

    key="text"              set a part's text (escaped)
    key.attr="value"        set a content attribute (href, src, alt, placeholder, value, aria-*, data-*, ...)
    key.class="is-active"   set a part's state classes (is-/has-/js-)
    id / class / style / data-* / aria-*      go on the snippet's root; class appends
    remove="key key.attr key.is-x"            drop parts, attributes or state classes
    <template part="key">   fill a part with markup (plain text sets its text). Several templates for
                            one part repeat it; a template's own key="..." / key.attr="..." address
                            parts inside that copy. A part that repeats in the snippet needs templates.

On disk an instance is plain markup: data-ds-paste="ref@version" on its root
and data-ds-fill="key" on parts whose children are page markup. Everything else
is the snippet's own code: `check` verifies it and `update` refreshes it when
the design system changes, carrying the page's text and attributes across.
The Woven editor inserts the same instances; its own data-woven-* / data-th-*
attributes are page state, and its saved edits (the <script data-th-patch>
replay block) are checked and updated like the page markup.

Exit codes: 0 ok, 1 errors, 2 nothing to do / no design system.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import html as htmllib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from urllib.request import pathname2url

FORMAT = 1
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
STATE_RE = re.compile(r"^(is|has|js)-")
BOOL_ATTRS = {"disabled", "checked", "selected", "hidden", "readonly", "required", "open", "multiple", "autofocus", "novalidate"}
CONTENT_ATTRS = {
    "id", "href", "src", "srcset", "sizes", "alt", "title", "placeholder", "value", "name", "for", "form",
    "action", "method", "target", "rel", "download", "poster", "style", "type", "accept", "autocomplete",
    "min", "max", "step", "minlength", "maxlength", "pattern", "rows", "cols", "colspan", "rowspan",
    "tabindex", "lang", "dir", "datetime", "label", "width", "height", "loading", "contenteditable",
} | BOOL_ATTRS
DEMO_ATTRS = {"disabled", "checked", "selected", "aria-disabled", "aria-pressed", "aria-checked", "aria-selected", "aria-expanded", "aria-current"}
DEFAULT_COLUMNS = {"", "default", "rest", "normal", "base", "enabled", "idle"}
URL_RE = re.compile(r"^(?:[a-z][a-z0-9+.\-]*:|/|#|\?|\{|\$)", re.I)
CSS_URL_RE = re.compile(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""")
# the Woven editor's bookkeeping (component link, part keys, element ids, replay keys)
EDITOR_ATTR_RE = re.compile(r"^data-(?:woven|th)-", re.I)
# the editor's saved edits: the same block editor/app.js _extractPatchOps reads back
PATCH_RE = re.compile(r"""(<script\s+data-th-patch="1">\(function\(\)\{var OPS=)(\[[\s\S]*?\])(;if\(!OPS)""", re.I)
# html.parser's own attribute scanner, used to recover attribute-name case (viewBox) it lowercases
ATTR_RE = re.compile(r"""((?<=['"\s/])[^\s/>][^\s/=>]*)(\s*=+\s*('[^']*'|"[^"]*"|(?!['"])[^>\s]*))?(?:\s|/(?!>))*""")
TAG_RE = re.compile(r"<([a-zA-Z][^\t\n\r\f />\x00]*)(?:\s|/(?!>))*")
AUTO_CLOSE = {"li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "tr": {"tr", "td", "th"},
              "td": {"td", "th"}, "th": {"td", "th"}, "option": {"option"}}
P_CLOSERS = {"address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figure", "footer",
             "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre",
             "section", "table", "ul"}


class PasteError(Exception):
    pass


# ---------------------------------------------------------------------------
# A small DOM that keeps source offsets (so pages are spliced, never reformatted)

class Node(object):
    __slots__ = ("tag", "name", "attrs", "children", "parent", "text", "selfclose", "start", "end", "tag_end", "key", "group")

    def __init__(self, tag=None, name=None, attrs=None, text=None):
        self.tag = tag              # lowercase; None = text, "#raw" = comment/doctype, "#root"
        self.name = name or tag     # as written (keeps SVG case)
        self.attrs = attrs or []    # [[name as written, value or None]]
        self.children = []
        self.parent = None
        self.text = text
        self.selfclose = False
        self.start = self.end = self.tag_end = None
        self.key = None
        self.group = None

    def get(self, name, default=None):
        n = name.lower()
        for k, v in self.attrs:
            if k.lower() == n:
                return v
        return default

    def has(self, name):
        n = name.lower()
        return any(k.lower() == n for k, _ in self.attrs)

    def set(self, name, value):
        n = name.lower()
        for a in self.attrs:
            if a[0].lower() == n:
                a[1] = value
                return
        self.attrs.append([name, value])

    def drop(self, name):
        n = name.lower()
        self.attrs = [a for a in self.attrs if a[0].lower() != n]

    def classes(self):
        return (self.get("class") or "").split()

    def elements(self):
        return [c for c in self.children if c.tag not in (None, "#raw")]

    def is_el(self):
        return self.tag not in (None, "#raw", "#root")


class Group(object):
    __slots__ = ("key", "members")

    def __init__(self, members):
        self.key = None
        self.members = members


def _written(raw, tag, attrs):
    m = TAG_RE.match(raw)
    name = m.group(1) if m and m.group(1).lower() == tag else tag
    names, k = [], m.end() if m else len(raw)
    while k < len(raw):
        a = ATTR_RE.match(raw, k)
        if not a:
            break
        names.append(a.group(1))
        k = a.end()
    if len(names) == len(attrs) and all(n.lower() == a[0] for n, a in zip(names, attrs)):
        return name, [[n, a[1]] for n, a in zip(names, attrs)]
    return name, [[a[0], a[1]] for a in attrs]


class _Builder(HTMLParser):
    def __init__(self, src):
        HTMLParser.__init__(self, convert_charrefs=False)
        self.src = src
        self.lines = [0] + [m.end() for m in re.finditer("\n", src)]
        self.root = Node("#root")
        self.stack = [self.root]

    def _pos(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def _append(self, node):
        node.parent = self.stack[-1]
        self.stack[-1].children.append(node)

    def _close_top(self, at):
        self.stack.pop().end = at

    def _element(self, tag, attrs):
        raw = self.get_starttag_text() or ""
        start = self._pos()
        cur = self.stack[-1].tag
        if cur in AUTO_CLOSE.get(tag, ()) or (tag in P_CLOSERS and cur == "p"):
            self._close_top(start)
        name, written = _written(raw, tag, attrs)
        node = Node(tag, name, written)
        node.start, node.tag_end = start, start + len(raw)
        self._append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self._element(tag, attrs)
        if tag in VOID:
            node.end = node.tag_end
        else:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = self._element(tag, attrs)
        node.selfclose = tag not in VOID
        node.end = node.tag_end

    def handle_endtag(self, tag):
        start = self._pos()
        gt = self.src.find(">", start)
        end = gt + 1 if gt >= 0 else len(self.src)
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                for n in self.stack[i + 1:]:
                    n.end = start
                    if n.tag == "ds-paste":
                        _lift_unclosed(n)
                self.stack[i].end = end
                del self.stack[i:]
                return

    def _text(self, s):
        kids = self.stack[-1].children
        if kids and kids[-1].tag is None:
            kids[-1].text += s
        else:
            self._append(Node(None, text=s))

    def handle_data(self, d):
        self._text(d)

    def handle_entityref(self, name):
        self._text("&" + name + ";")

    def handle_charref(self, name):
        self._text("&#" + name + ";")

    def handle_comment(self, d):
        self._append(Node("#raw", text="<!--" + d + "-->"))

    def handle_decl(self, d):
        self._append(Node("#raw", text="<!" + d + ">"))

    def unknown_decl(self, d):
        self._append(Node("#raw", text="<![" + d + "]>"))

    def handle_pi(self, d):
        self._append(Node("#raw", text="<?" + d + ">"))


def _lift_unclosed(n):
    """An unclosed marker holds no templates: what the parser nested in it is page content."""
    parent = n.parent
    i = parent.children.index(n)
    for c in n.children:
        c.parent = parent
    parent.children[i + 1:i + 1] = n.children
    n.children = []
    n.end = n.tag_end


def parse(src):
    b = _Builder(src)
    b.feed(src)
    b.close()
    for n in b.stack[1:]:
        n.end = len(src)
        if n.tag == "ds-paste":
            _lift_unclosed(n)
    return b.root


def fragment(html):
    els = parse(html).elements()
    if len(els) != 1:
        raise PasteError("a snippet must have exactly one root element")
    els[0].parent = None
    return els[0]


def esc_attr(v):
    return v.replace("&", "&amp;").replace('"', "&quot;")


def esc_text(v):
    return v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def outer(n):
    if n.tag is None or n.tag == "#raw":
        return n.text
    if n.tag == "#root":
        return inner(n)
    a = "".join(" " + k if v is None else " " + k + '="' + esc_attr(v) + '"' for k, v in n.attrs)
    if n.selfclose:
        return "<" + n.name + a + "/>"
    if n.tag in VOID:
        return "<" + n.name + a + ">"
    return "<" + n.name + a + ">" + inner(n) + "</" + n.name + ">"


def inner(n):
    return "".join(outer(c) for c in n.children)


def clone(n, parent=None):
    c = Node(n.tag, n.name, [list(a) for a in n.attrs], n.text)
    c.selfclose, c.key, c.group, c.parent = n.selfclose, n.key, n.group, parent
    c.children = [clone(k, c) for k in n.children]
    return c


def walk(n):
    for c in n.children:
        if c.is_el():
            yield c
            for d in walk(c):
                yield d


def direct_text(n):
    return "".join(c.text for c in n.children if c.tag is None)


def all_text(n):
    return "".join(c.text if c.tag is None else all_text(c) for c in n.children if c.tag != "#raw")


def norm_space(s):
    return " ".join(s.split())


def describe(n):
    cls = n.get("class")
    return "<" + n.name + (' class="' + cls + '"' if cls else "") + ">"


def line_of(src, offset):
    return src.count("\n", 0, offset or 0) + 1


def content_attr(a):
    a = a.lower()
    if a.startswith("data-ds-") or a == "class":
        return False
    return a in CONTENT_ATTRS or a.startswith(("aria-", "data-", "on"))


def state_classes(n):
    return [c for c in n.classes() if STATE_RE.match(c)]


def plain_classes(n):
    return [c for c in n.classes() if not STATE_RE.match(c)]


# ---------------------------------------------------------------------------
# Parts: every element of a snippet gets a key, derived from its markup so the
# same part keeps its name across design-system versions.

def signature(n):
    return n.tag + "." + ".".join(sorted(plain_classes(n)))


def _slug(s):
    s = s.lower().replace("×", "x")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def base_key(n):
    for c in n.classes():
        if "__" in c and not STATE_RE.match(c):
            k = _slug(c.split("__", 1)[1].split("--", 1)[0])
            if k:
                return k
    named = {"svg": "icon", "img": "img", "a": "link", "input": "input", "select": "select",
             "textarea": "textarea", "button": "button", "label": "label"}
    if n.tag in named:
        return named[n.tag]
    for c in n.classes():
        if not STATE_RE.match(c) and "--" not in c and not c.startswith("th-"):
            k = _slug(c)
            if k:
                return k
    return n.tag


def _unique(ns, k):
    if k not in ns:
        ns.add(k)
        return k
    i = 2
    while k + "-" + str(i) in ns:
        i += 1
    k = k + "-" + str(i)
    ns.add(k)
    return k


def assign_keys(root):
    root.key, root.group = "root", None
    _key_children(root, {"root"})
    return root


def _key_children(node, ns):
    if node.tag == "svg":
        return
    kids = node.elements()
    by_sig = {}
    for k in kids:
        by_sig.setdefault(signature(k), []).append(k)
    done = set()
    for k in kids:
        same = by_sig[signature(k)]
        if len(same) == 1:
            k.key, k.group = _unique(ns, base_key(k)), None
            _key_children(k, ns)
        elif signature(k) not in done:
            # siblings with one shape repeat: each copy is its own key scope
            done.add(signature(k))
            g = Group(same)
            g.key = _unique(ns, base_key(k))
            for m in same:
                m.key, m.group = g.key, g
                _key_children(m, {g.key})


def find(scope, key):
    hits = [scope] if scope.key == key else []

    def go(n):
        for c in n.elements():
            if c.key == key:
                hits.append(c)
            if c.group is None:
                go(c)
    go(scope)
    return hits


def keys_in(scope):
    out = []

    def go(n):
        for c in n.elements():
            if c.key and c.key not in out:
                out.append(c.key)
            if c.group is None:
                go(c)
    go(scope)
    return out


def text_target(n):
    def go(x):
        if direct_text(x).strip():
            return x
        if x.tag == "svg":
            return None
        for c in x.elements():
            if c.group is None:
                r = go(c)
                if r is not None:
                    return r
        return None
    return go(n) or n


def set_text(n, raw):
    texts = [c for c in n.children if c.tag is None and c.text.strip()]
    if texts:
        t = texts[0]
        lead = t.text[:len(t.text) - len(t.text.lstrip())]
        trail = t.text[len(t.text.rstrip()):]
        t.text = lead + raw + trail
        for x in texts[1:]:
            n.children.remove(x)
    else:
        t = Node(None, text=raw)
        t.parent = n
        n.children.append(t)


# ---------------------------------------------------------------------------
# Specs: what a page changes in a snippet. Built from a marker, or by diffing a
# pasted instance against the snippet version it came from.

class Spec(object):
    def __init__(self):
        self.text = {}        # key -> raw (escaped) text
        self.attrs = {}       # key -> {attr: value or None}
        self.classes = {}     # key -> [classes]; state classes replace, others append (root only)
        self.fill = {}        # key -> [nodes]
        self.replace = {}     # key -> node (another icon)
        self.remove = []      # "key", "key.attr", "key.is-x"
        self.repeat = {}      # key -> [(base member index, Spec)]
        self.templates = {}   # key -> [template nodes], resolved at render
        self.errors = []


def _attrs_into(spec, attrs, self_key):
    for name, val in attrs:
        low = name.lower()
        if low in ("ref", "part"):
            continue
        if low == "remove":
            spec.remove.extend((val or "").split())
        elif "." in low:
            key, attr = name.split(".", 1)
            if attr.lower() == "class":
                spec.classes.setdefault(key.lower(), []).extend((val or "").split())
            else:
                spec.attrs.setdefault(key.lower(), {})[attr] = val
        elif low == "class":
            spec.classes.setdefault(self_key, []).extend((val or "").split())
        elif low in ("id", "style") or low.startswith(("data-", "aria-")):
            spec.attrs.setdefault(self_key, {})[name] = val
        else:
            spec.text[low] = esc_text(val or "")


def spec_from_marker(el):
    spec = Spec()
    _attrs_into(spec, el.attrs, "root")
    for c in el.children:
        if c.tag == "#raw" or (c.tag is None and not c.text.strip()):
            continue
        if c.tag == "template" and c.get("part"):
            spec.templates.setdefault(c.get("part").strip().lower(), []).append(c)
        else:
            spec.errors.append('only <template part="..."> may sit inside <ds-paste>; found ' +
                               (describe(c) if c.is_el() else "text '" + norm_space(c.text)[:40] + "'"))
    return spec


class Ctx(object):
    """Where a paste lands: the snippet store, and the page whose folder relative URLs resolve from."""

    def __init__(self, store, page_path):
        self.store = store
        self.page_dir = os.path.dirname(os.path.abspath(page_path))

    def snippet_tree(self, html):
        root = fragment(html)
        ds_dir = self.store.ds_dir
        for n in [root] + list(walk(root)):
            for a in n.attrs:
                low = a[0].lower()
                if a[1] is None:
                    continue
                if low in ("src", "href", "poster"):
                    a[1] = self._url(a[1], ds_dir)
                elif low == "srcset":
                    a[1] = ", ".join(" ".join([self._url(p.split()[0], ds_dir)] + p.split()[1:])
                                     for p in a[1].split(",") if p.strip())
                elif low == "style":
                    a[1] = CSS_URL_RE.sub(lambda m: "url(" + m.group(1) + self._url(m.group(2), ds_dir) + m.group(1) + ")", a[1])
        return assign_keys(root)

    def _url(self, u, ds_dir):
        if not u or URL_RE.match(u.strip()):
            return u
        rel = os.path.relpath(os.path.normpath(os.path.join(ds_dir, u)), self.page_dir)
        return rel.replace(os.sep, "/")


def render(snip, spec, ctx, depth=0):
    root = ctx.snippet_tree(snip["html"])
    _apply(root, spec, ctx, snip["id"], depth)
    root.set("data-ds-paste", snip["id"] + "@" + snip["hash"])
    return root


def _content_into(spec, key, nodes, ctx, depth):
    real = [n for n in nodes if n.tag != "#raw" and not (n.tag is None and not n.text.strip())]
    if not real:
        return
    if all(n.tag is None for n in real):
        spec.text[key] = "".join(n.text for n in nodes if n.tag is None).strip()
        return
    spec.fill[key] = expand_nodes(nodes, ctx, depth + 1)


def _apply(scope, spec, ctx, ref, depth):
    if spec.errors:
        raise PasteError(spec.errors[0])

    def hits(key, whole_group=False):
        found = find(scope, key)
        if not found:
            raise PasteError(ref + " has no part '" + key + "' here. Parts: " + (", ".join(keys_in(scope)) or "(none)") +
                             ". See: ds_paste.py show " + ref)
        if found[0].group is not None and found[0] is not scope and not whole_group:
            raise PasteError("part '" + key + "' of " + ref + " repeats; give one <template part=\"" + key +
                             "\"> per copy, and set its parts on the template")
        return found

    for key, temps in spec.templates.items():
        node = hits(key, whole_group=True)[0]
        if node.group is not None and node is not scope or len(temps) > 1:
            entries = []
            for t in temps:
                sub = Spec()
                _attrs_into(sub, t.attrs, key)
                _content_into(sub, key, t.children, ctx, depth)
                entries.append((0, sub))
            spec.repeat[key] = spec.repeat.get(key, []) + entries
        else:
            _attrs_into(spec, temps[0].attrs, key)
            _content_into(spec, key, temps[0].children, ctx, depth)
    spec.templates = {}

    for key, entries in spec.repeat.items():
        first = hits(key, whole_group=True)[0]
        if first.parent is None:
            raise PasteError(ref + ": the snippet root cannot repeat; paste the snippet again instead")
        parent = first.parent
        # siblings, not group.members: inside a repeat copy (a clone) the group still lists the originals
        members = [c for c in parent.children if c.group is first.group] if first.group is not None else [first]
        sep = ""
        i0 = parent.children.index(members[0])
        if len(members) > 1:
            j = parent.children.index(members[1])
            prev = parent.children[j - 1]
            if prev.tag is None and not prev.text.strip():
                sep = prev.text
        elif i0 > 0 and parent.children[i0 - 1].tag is None and not parent.children[i0 - 1].text.strip():
            sep = parent.children[i0 - 1].text
        copies = []
        for base, sub in entries:
            c = fresh_copy(members[base] if base < len(members) else members[0], parent)
            _apply(c, sub, ctx, ref, depth)
            copies.append(c)
        if len(copies) == len(members):
            # one copy per member: each takes its member's place, so copies that
            # interleave with other parts (links and separators) stay interleaved
            for m, c in zip(members, copies):
                parent.children[parent.children.index(m)] = c
            continue
        for m in members[1:]:
            j = parent.children.index(m)
            if j > 0 and parent.children[j - 1].tag is None and not parent.children[j - 1].text.strip():
                del parent.children[j - 1]
            parent.children.remove(m)
        i0 = parent.children.index(members[0])
        parent.children.remove(members[0])
        merged = []
        for k, c in enumerate(copies):
            if k and sep:
                t = Node(None, text=sep)
                t.parent = parent
                merged.append(t)
            merged.append(c)
        parent.children[i0:i0] = merged

    for key, node in spec.replace.items():
        _swap(hits(key)[0], clone(node))

    for key, nodes in spec.fill.items():
        n = hits(key)[0]
        els = [x for x in nodes if x.is_el()]
        loose = [x for x in nodes if x.tag is None and x.text.strip()]
        if n.tag in ("svg", "img") and len(els) == 1 and els[0].tag == n.tag and not loose:
            _swap(n, els[0])
            continue
        n.children = nodes
        for x in nodes:
            x.parent = n
        n.set("data-ds-fill", key)

    for key, raw in spec.text.items():
        set_text(text_target(hits(key)[0]), raw)

    for key, cls in spec.classes.items():
        n = hits(key)[0]
        state = [c for c in cls if STATE_RE.match(c)]
        other = [c for c in cls if not STATE_RE.match(c)]
        if other and key != "root":
            raise PasteError(ref + ": only state classes (is-/has-/js-) can be set on part '" + key +
                             "'; the snippet owns its other classes")
        current = n.classes()
        if state:
            current = [c for c in current if not STATE_RE.match(c)] + state
        current += [c for c in other if c not in current]
        n.set("class", " ".join(current))

    for key, d in spec.attrs.items():
        n = hits(key)[0]
        for a, v in d.items():
            if not content_attr(a):
                raise PasteError(ref + ": " + key + "." + a + " is not a content attribute; the snippet owns it")
            n.set(a, None if v is not None and v == "" and a.lower() in BOOL_ATTRS else v)

    for item in spec.remove:
        key, _, rest = item.partition(".")
        key = key.lower()
        if rest:
            n = hits(key)[0]
            if STATE_RE.match(rest):
                n.set("class", " ".join(c for c in n.classes() if c != rest))
            else:
                n.drop(rest)
        else:
            for n in hits(key, whole_group=True):
                if n is scope:
                    raise PasteError(ref + ": cannot remove the snippet root")
                if n.parent is not None and n in n.parent.children:
                    n.parent.children.remove(n)


def fresh_copy(member, parent=None):
    """A repeated part's copy starts without the gallery's demo state (is-active
    on the first sample item, aria-selected, checked): a page sets state itself."""
    c = clone(member, parent)
    c.attrs = [a for a in c.attrs if a[0].lower() not in DEMO_ATTRS]
    if c.get("class") is not None:
        c.set("class", " ".join(x for x in c.classes() if not x.startswith("is-")))
    return c


def _swap(old, new):
    new.key, new.group = old.key, old.group
    parent = old.parent
    i = parent.children.index(old)
    parent.children[i] = new
    new.parent = parent


def expand_marker(el, ctx, depth=0):
    if depth > 24:
        raise PasteError("<ds-paste> nested too deep")
    ref = (el.get("ref") or "").strip()
    if not ref:
        raise PasteError("<ds-paste> needs ref=\"family/variant\"")
    snip = ctx.store.get(ref)
    if snip is None:
        near = difflib.get_close_matches(ref, list(ctx.store.items), n=3, cutoff=0.5)
        raise PasteError("unknown snippet '" + ref + "'" + (" (did you mean " + ", ".join(near) + "?)" if near else "") +
                         ". The list is " + os.path.relpath(ctx.store.md_path))
    return render(snip, spec_from_marker(el), ctx, depth)


def expand_nodes(nodes, ctx, depth=0):
    out = []
    for n in nodes:
        if n.tag == "ds-paste":
            out.append(expand_marker(n, ctx, depth))
            continue
        if n.is_el():
            n.children = expand_nodes(n.children, ctx, depth)
            for c in n.children:
                c.parent = n
        out.append(n)
    return out


# ---------------------------------------------------------------------------
# Diff: an instance on a page against the snippet version it was pasted from.

def diff(s, i):
    """Returns (spec, drift). Text, content attributes, state classes, fills and
    icons are page content; anything else that differs is drift."""
    spec, drift = Spec(), []
    _diff(s, i, spec, drift, True)
    return spec, drift


def _diff(s, i, spec, drift, is_root):
    key = s.key
    if s.tag != i.tag:
        drift.append("part '" + key + "' should be <" + s.name + ">, the page has " + describe(i))
        return
    sp, ip = plain_classes(s), plain_classes(i)
    if is_root:
        lost = [c for c in sp if c not in ip]
        if lost:
            drift.append("the root lost class " + " ".join(lost))
        extra = [c for c in ip if c not in sp]
    else:
        extra = []
        if sorted(sp) != sorted(ip):
            drift.append("part '" + key + "' classes changed: " + " ".join(sp) + " -> " + " ".join(ip))
    ss, si = state_classes(s), state_classes(i)
    if sorted(ss) != sorted(si):
        if si:
            spec.classes[key] = si + extra
        else:
            spec.remove.extend(key + "." + c for c in ss)
            if extra:
                spec.classes[key] = extra
    elif extra:
        spec.classes[key] = extra
    names = []
    for a, _ in s.attrs + i.attrs:
        if a.lower() not in [x.lower() for x in names] and not a.lower().startswith("data-ds-") and a.lower() != "class":
            names.append(a)
    for a in names:
        if _value(s, a) == _value(i, a):
            continue
        iv = i.get(a)
        if content_attr(a):
            if i.has(a):
                spec.attrs.setdefault(key, {})[a] = iv
            else:
                spec.remove.append(key + "." + a)
        else:
            drift.append("part '" + key + "' attribute " + a + " changed")
    if i.has("data-ds-fill"):
        spec.fill[key] = [clone(c) for c in i.children]
        return
    if s.tag == "svg":
        if _svg_body(s) != _svg_body(i):
            spec.replace[key] = clone(i)
        return
    if _plain(direct_text(s)) != _plain(direct_text(i)):
        spec.text[key] = direct_text(i).strip()
    _diff_children(s, i, spec, drift)


def _value(n, a):
    """None when absent; a valueless attribute equals an empty one (the browser
    writes `disabled` back as disabled="")."""
    if not n.has(a):
        return None
    v = n.get(a)
    return "" if v is None else v


def _plain(text):
    """Text as read: entities decoded (a browser writes &#8594; back as the arrow), spaces collapsed."""
    return norm_space(htmllib.unescape(text))


def _svg_body(n):
    """An icon as drawn. Self-closing tags, attribute order and quoting, entities,
    and data-ds-* / editor bookkeeping attributes do not count: the same icon
    serialized by a browser is the same icon."""
    def go(x):
        if x.tag is None:
            return _plain(x.text)
        attrs = sorted((k.lower(), v or "") for k, v in x.attrs
                       if not k.lower().startswith("data-ds-") and not EDITOR_ATTR_RE.match(k))
        return (x.tag, tuple(attrs), tuple(t for t in (go(c) for c in x.children if c.tag != "#raw") if t))
    return go(n)


def _has_changes(spec):
    return any((spec.text, spec.attrs, spec.classes, spec.fill, spec.replace, spec.remove, spec.repeat))


def _diff_in_place(pairs, spec, drift):
    """Same parts in the same order as the snippet: each child against its own
    counterpart. Repeat copies that interleave with other parts (breadcrumb links
    and separators, wizard steps and lines) cannot be read as one contiguous run;
    paired in place they need no repeat unless the page changed one."""
    groups = {}
    for k, c in pairs:
        if k.group is None:
            _diff(k, c, spec, drift, False)
        else:
            groups.setdefault(id(k.group), []).append((k, c))
    for members in groups.values():
        changed = False
        for k, c in members:
            sub = Spec()
            _diff(k, c, sub, drift, False)
            changed = changed or _has_changes(sub)
        if changed:
            entries = []
            for n, (k, c) in enumerate(members):
                sub = Spec()
                _diff(fresh_copy(k), c, sub, [], False)    # repeat copies start fresh
                entries.append((n, sub))
            spec.repeat[members[0][0].group.key] = entries


def _diff_children(s, i, spec, drift):
    kids = i.elements()
    if [signature(k) for k in s.elements()] == [signature(k) for k in kids]:
        _diff_in_place(list(zip(s.elements(), kids)), spec, drift)
        return
    slots, seen = [], set()
    for k in s.elements():
        if k.group is None:
            slots.append(k)
        elif id(k.group) not in seen:
            seen.add(id(k.group))
            slots.append(k.group)
    j = 0
    for si, slot in enumerate(slots):
        if isinstance(slot, Group):
            copies = []
            while j < len(kids) and signature(kids[j]) == signature(slot.members[0]):
                copies.append(kids[j])
                j += 1
            if not copies:
                spec.remove.append(slot.key)
                continue
            entries = []
            for ci, c in enumerate(copies):
                tried = None
                for base in ([ci] if ci < len(slot.members) else []) + [0]:
                    sub, d2 = Spec(), []
                    _diff(fresh_copy(slot.members[base]), c, sub, d2, False)
                    if not d2:
                        tried = (base, sub, [])
                        break
                    if tried is None:
                        tried = (base, sub, d2)
                drift.extend(tried[2])
                entries.append((tried[0], tried[1]))
            spec.repeat[slot.key] = entries
        elif j < len(kids) and signature(kids[j]) == signature(slot):
            _diff(slot, kids[j], spec, drift, False)
            j += 1
        elif j < len(kids) and kids[j].tag == slot.tag and not any(
                signature(kids[j]) == signature(x.members[0] if isinstance(x, Group) else x) for x in slots[si + 1:]):
            _diff(slot, kids[j], spec, drift, False)     # same part, edited classes
            j += 1
        else:
            spec.remove.append(slot.key)
    for extra in kids[j:]:
        drift.append(describe(extra) + " inside part '" + s.key + "' is not in the snippet")


# ---------------------------------------------------------------------------
# Snippets: extracted from the gallery, stored in <ds>/paste/

def sha(text, n=8):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:n]


def _first_text(n, tags):
    for d in walk(n):
        if d.tag in tags:
            return norm_space(all_text(d))
    return ""


def _clean(n):
    for d in [n] + list(walk(n)):
        d.children = [c for c in d.children if c.tag != "script"]
        d.attrs = [a for a in d.attrs if not re.match(r"^(on|data-th-)", a[0], re.I)]
        if d.get("class") is not None:
            kept = [c for c in d.classes() if not c.startswith("th-")]
            if kept:
                d.set("class", " ".join(kept))
            else:
                d.drop("class")
    return n


def _demo_key(n):
    c = clone(n)
    for d in [c] + list(walk(c)):
        d.attrs = [a for a in d.attrs if a[0].lower() not in DEMO_ATTRS]
        if d.get("class") is not None:
            d.set("class", " ".join(plain_classes(d)))
    return outer(c)


def _section_of(n):
    p = n.parent
    while p is not None and not (p.tag == "section" and p.get("id")):
        p = p.parent
    return p


def _ancestor(n, pred):
    p = n.parent
    while p is not None:
        if p.is_el() and pred(p):
            return p
        p = p.parent
    return None


def _contains(a, b):
    p = b.parent
    while p is not None:
        if p is a:
            return True
        p = p.parent
    return False


def _sample_roots(sample):
    out = []
    for c in sample.elements():
        cls = c.classes()
        if c.tag in ("script", "style") or {"ds-label", "ds-caption"} & set(cls):
            continue
        if cls and all(x.startswith("ds-") for x in cls):
            out.extend(_sample_roots(c))
        else:
            out.append(c)
    return out


def _modifiers(n):
    return [c.split("--", 1)[1] for c in plain_classes(n) if "--" in c]


def extract(tree):
    """Families of specimens, in gallery order. Two gallery shapes: explicit
    .ds-sample boxes, and .comp sections whose bar names the class vocabulary
    (the editor's Insert-component catalog reads the same two)."""
    families = []
    by_section = {}
    for n in walk(tree):
        if "ds-sample" in n.classes():
            sec = _section_of(n)
            if sec is not None:
                by_section.setdefault(id(sec), (sec, []))[1].append(n)
    for sec in [n for n in walk(tree) if n.tag == "section" and n.get("id")]:
        title = _first_text(sec, ("h2", "h3")) or sec.get("id")
        found = []
        if id(sec) in by_section:
            for si, sample in enumerate(by_section[id(sec)][1]):
                caption = ""
                for c in sample.elements():
                    if {"ds-label", "ds-caption"} & set(c.classes()):
                        caption = norm_space(all_text(c))
                roots = _sample_roots(sample)
                for r in roots:
                    bits = [sample.get("data-variant") or sample.get("aria-label") or caption]
                    if len(roots) > 1 or not bits[0]:
                        bits.append(r.get("data-variant") or " ".join(_modifiers(r)) or norm_space(all_text(r))[:24] or str(si + 1))
                    found.append((r, [b for b in bits if b]))
            vocab = ""
        elif "comp" in sec.classes():
            bar = next((d for d in walk(sec) if "comp__bar" in d.classes()), None)
            code = next((c for c in bar.elements() if c.tag == "code"), None) if bar is not None else None
            vocab = norm_space(all_text(code)) if code is not None else ""
            names = [(m.group(1), bool(m.group(2))) for m in re.finditer(r"\.([a-zA-Z][\w-]*)(\*)?", vocab)]
            if not names:
                continue
            title = (_first_text(bar, ("h2", "h3")) if bar is not None else "") or title

            def matches(n):
                return any((k.startswith(c) if c.endswith("-") else k == c) for c, _ in names for k in n.classes())
            cands = [d for d in walk(sec) if d.get("class") and matches(d) and not _contains(bar, d)]
            roots = [d for d in cands if not any(p is not d and _contains(p, d) for p in cands)]
            for r in roots:
                if r.tag in ("tr", "td", "th", "option", "optgroup"):
                    continue
                cell = _ancestor(r, lambda p: p.tag == "td" and _ancestor(p, lambda t: t.tag == "table" and "matrix" in t.classes()) is not None)
                bits = []
                if cell is not None:
                    row = cell.parent
                    th = next((c for c in row.elements() if c.tag == "th"), None)
                    table = _ancestor(cell, lambda t: t.tag == "table")
                    heads = [h for h in walk(table) if h.tag == "th" and _ancestor(h, lambda t: t.tag == "thead") is not None]
                    col = row.elements().index(cell)
                    bits.append(norm_space(all_text(th)) if th is not None else "")
                    head = norm_space(all_text(heads[col])) if col < len(heads) else ""
                    if head.lower() not in DEFAULT_COLUMNS:
                        bits.append(head)
                else:
                    vcell = _ancestor(r, lambda p: "vcell" in p.classes())
                    lbl = next((c for c in vcell.elements() if "lbl" in c.classes()), None) if vcell is not None else None
                    if lbl is not None:
                        bits.append(norm_space(all_text(lbl)))
                    else:
                        group = _ancestor(r, lambda p: "vgroup" in p.classes())
                        h5 = next((c for c in group.elements() if c.tag == "h5"), None) if group is not None else None
                        if h5 is not None:
                            bits.append(norm_space(all_text(h5)))
                        bits.append(r.get("data-variant") or " ".join(_modifiers(r)))
                found.append((r, [b for b in bits if b]))
        else:
            continue
        snippets, used, demo = [], set(), set()
        for r, bits in found:
            node = _clean(clone(r))
            dk = _demo_key(node)
            if dk in demo:
                continue      # the same specimen in another state (hover, pressed, disabled)
            demo.add(dk)
            slug = "-".join(s for s in (_slug(b) for b in bits) if s) or "default"
            vid, k = slug, 2
            if vid in used:
                vid = slug + "-" + _slug(norm_space(all_text(node))[:24])
            while vid in used or vid.endswith("-"):
                vid, k = slug + "-" + str(k), k + 1
            used.add(vid)
            html = outer(node)
            snippets.append({"id": sec.get("id") + "/" + vid, "name": title + " / " + (" / ".join(bits) or "default"),
                             "html": html, "hash": sha(html)})
        if snippets:
            families.append({"id": sec.get("id"), "title": title, "vocabulary": vocab, "snippets": snippets})
    return families


def find_chrome():
    paths = [os.environ.get("CHROME_PATH") or "",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for p in paths:
        if p and os.path.isfile(p):
            return p
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    return None


def render_with_chrome(path):
    exe = find_chrome()
    if not exe:
        return None
    profile = tempfile.mkdtemp(prefix="ds-paste-chrome-")
    try:
        out = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                              "--user-data-dir=" + profile, "--virtual-time-budget=8000", "--dump-dom",
                              "file://" + pathname2url(os.path.abspath(path))],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)
        return out.stdout.decode("utf-8", "replace") or None
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def _read(p):
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _write(p, text):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)


def _load_json(p, default):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


class Store(object):
    def __init__(self, ds_dir):
        self.ds_dir = os.path.abspath(ds_dir)
        self.dir = os.path.join(self.ds_dir, "paste")
        self.json_path = os.path.join(self.dir, "snippets.json")
        self.md_path = os.path.join(self.dir, "SNIPPETS.md")
        data = _load_json(self.json_path, {})
        self.gallery = data.get("gallery")
        self.families = data.get("families") or []
        self.items = {}
        for fam in self.families:
            for s in fam["snippets"]:
                self.items[s["id"]] = s
        self.history = _load_json(os.path.join(self.dir, "history.json"), {})

    def get(self, ref):
        return self.items.get(ref)

    def html_at(self, ref, h):
        cur = self.items.get(ref)
        if cur is not None and (not h or cur["hash"] == h):
            return cur["html"]
        old = self.history.get(h or "")
        return old["html"] if old else None

    def root_classes(self):
        """base class of each family's components -> [(ref, root classes)], for hand-built warnings"""
        if getattr(self, "_roots", None) is None:
            self._roots = {}
            for fam in self.families:
                vocab = set(re.findall(r"\.([a-zA-Z][\w-]*)(?!\*)\b(?![\w-])", fam.get("vocabulary") or ""))
                for s in fam["snippets"]:
                    try:
                        cls = plain_classes(fragment(s["html"]))
                    except PasteError:
                        continue
                    for c in ([c for c in cls if c in vocab] if vocab else cls[:1]):
                        self._roots.setdefault(c, []).append((s["id"], set(cls)))
        return self._roots

    def closest(self, el):
        """The snippet a hand-written element most likely copies, or None."""
        cls = set(plain_classes(el))
        best = None
        for c in cls:
            for ref, rc in self.root_classes().get(c, []):
                score = (len(cls & rc), -len(rc ^ cls))
                if best is None or score > best[0]:
                    best = (score, ref)
        return best[1] if best else None


def ds_label(ds_dir):
    meta = _load_json(os.path.join(ds_dir, "meta.json"), {})
    return meta.get("label") or os.path.basename(os.path.normpath(ds_dir))


def build_snippets(ds_dir, chrome=True):
    """(Re)write <ds>/paste/{snippets.json, SNIPPETS.md, history.json, ds_paste.py}. Returns the Store."""
    gallery = os.path.join(ds_dir, "gallery.html")
    src = _read(gallery)
    families = extract(parse(src))
    rendered = False
    if not families and chrome and "<script" in src.lower():
        dom = render_with_chrome(gallery)
        if dom:
            families = extract(parse(dom))
            rendered = True
    pdir = os.path.join(ds_dir, "paste")
    os.makedirs(pdir, exist_ok=True)
    old = Store(ds_dir)
    history = dict(old.history)
    new = {s["id"]: s for fam in families for s in fam["snippets"]}
    for sid, s in old.items.items():
        if sid not in new or new[sid]["hash"] != s["hash"]:
            history[s["hash"]] = {"id": sid, "html": s["html"]}
    _write(os.path.join(pdir, "snippets.json"), json.dumps(
        {"format": FORMAT, "gallery": sha(src, 12), "renderedWithChrome": rendered, "families": families},
        ensure_ascii=False, indent=1) + "\n")
    if history:
        _write(os.path.join(pdir, "history.json"), json.dumps(history, ensure_ascii=False, indent=1) + "\n")
    store = Store(ds_dir)
    _write(store.md_path, snippets_md(store, ds_dir))
    install_tool(ds_dir)
    return store


def install_tool(ds_dir):
    me = os.path.abspath(__file__)
    dest = os.path.join(ds_dir, "paste", "ds_paste.py")
    if os.path.abspath(dest) == me:
        return
    body = _read(me)
    if not os.path.isfile(dest) or _read(dest) != body:
        _write(dest, body)


def ensure_snippets(ds_dir, chrome=True):
    """The Store for a DS, rebuilt when its gallery changed. None without a gallery."""
    gallery = os.path.join(ds_dir, "gallery.html")
    if not os.path.isfile(gallery):
        return None
    store = Store(ds_dir)
    if store.gallery != sha(_read(gallery), 12) or not os.path.isfile(store.md_path):
        store = build_snippets(ds_dir, chrome=chrome)
    else:
        install_tool(ds_dir)
    return store


def part_rows(root):
    rows = []

    def go(n, depth):
        for c in n.elements():
            rows.append((depth, c))
            if c.group is not None and c is not c.group.members[0]:
                continue
            if c.tag != "svg":
                go(c, depth + 1)
    rows.append((0, root))
    go(root, 1)
    return rows


def _part_summary(root):
    bits = []
    for _, n in part_rows(root):
        if n.group is not None and n is not n.group.members[0]:
            continue
        label = n.key
        if n.group is not None:
            label += "[x" + str(len(n.group.members)) + "]"
        t = htmllib.unescape(norm_space(direct_text(n)))
        if t:
            bits.append(label + ' "' + (t[:28] + "..." if len(t) > 28 else t) + '"')
        elif n.group is not None or n.tag in ("svg", "img", "input", "textarea", "select"):
            bits.append(label)
    return ", ".join(bits[:8]) + (", ..." if len(bits) > 8 else "")


def snippets_md(store, ds_dir):
    ds_id = os.path.basename(os.path.normpath(ds_dir))
    tool = "design-systems/" + ds_id + "/paste/ds_paste.py"
    out = ["# Paste snippets - " + ds_label(ds_dir), "",
           "Generated from `gallery.html` by `ds_paste.py`; do not edit. Rebuild: `python3 " + tool + " snippets`.", "",
           "Place a design-system component by pasting it, never by retyping its markup:", "",
           '    <ds-paste ref="FAMILY/VARIANT" title="Text" link.href="/x"></ds-paste>', "",
           "then `python3 " + tool + " expand PAGE.html` swaps each marker for the snippet's exact code "
           "(Woven does this on save). `key=\"text\"` sets a part's text, `key.attr=\"v\"` a content attribute, "
           "`key.class=\"is-x\"` its state classes, `remove=\"key\"` drops a part; `id`/`class`/`style` go on the root. "
           "`<template part=\"key\">markup</template>` fills a part; several templates for one part repeat it "
           "(parts marked [xN] repeat in the snippet and need one template per copy). "
           "`show REF` prints a snippet's markup and every part. After the design system changes, "
           "`update PAGE.html` refreshes pasted instances and keeps the page's text.", "",
           "Parts below: key \"default text\"; icons, images and inputs by key.", ""]
    for fam in store.families:
        out.append("## " + fam["title"] + " `" + fam["id"] + "`" + (" - " + fam["vocabulary"] if fam.get("vocabulary") else ""))
        for s in fam["snippets"]:
            try:
                summary = _part_summary(assign_keys(fragment(s["html"])))
            except PasteError:
                summary = ""
            out.append("- `" + s["id"] + "` " + summary)
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Pages

class Finding(object):
    def __init__(self, level, path, line, msg):
        self.level, self.path, self.line, self.msg = level, path, line, msg

    def fmt(self, root=None):
        p = os.path.relpath(self.path, root) if root else self.path
        return p + ":" + str(self.line) + ": " + self.level + ": " + self.msg


def _markers(tree):
    out = []

    def go(n):
        for c in n.elements():
            if c.tag == "ds-paste":
                out.append(c)
            else:
                go(c)
    go(tree)
    return out


def expand_file(path, store):
    """Replace every top-level marker in place. Returns (expanded count, findings)."""
    src = _read(path)
    if "<ds-paste" not in src.lower():
        return 0, []
    ctx, findings, count = Ctx(store, path), [], 0
    out = src
    for m in sorted(_markers(parse(src)), key=lambda n: n.start, reverse=True):
        try:
            html = outer(expand_marker(m, ctx))
        except PasteError as e:
            findings.append(Finding("error", path, line_of(src, m.start), str(e)))
            continue
        out = out[:m.start] + html + out[m.end:]
        count += 1
    if count:
        _write(path, out)
    return count, findings


def instances(tree):
    return [n for n in walk(tree) if n.get("data-ds-paste")]


def saved_edits(src):
    """The Woven editor's saved edits in a page: (match, ops) for its <script
    data-th-patch> replay block, or (None, None). Components a person inserts
    live in these ops (insert / replace html) until the edits are folded into
    the markup, so check and update read them too."""
    m = PATCH_RE.search(src)
    if not m:
        return None, None
    try:
        ops = json.loads(m.group(2))
    except ValueError:
        return m, None
    return m, ops if isinstance(ops, list) else None


def _pasted_ops(ops):
    out = []
    for op in ops:
        if isinstance(op, dict):
            if isinstance(op.get("html"), str) and "data-ds-paste" in op["html"]:
                out.append(op)
            if isinstance(op.get("ops"), list):
                out.extend(_pasted_ops(op["ops"]))
    return out


def update_file(path, store, force=False):
    """Re-paste instances whose snippet changed, in the markup and in the
    editor's saved edits. Returns (updated count, findings)."""
    src = _read(path)
    ctx, findings = Ctx(store, path), []
    out, count = _update_markup(src, ctx, store, force, findings, path, lambda n: line_of(src, n.start))
    m, ops = saved_edits(out)
    if ops:
        line = line_of(out, m.start())
        changed = 0
        for op in _pasted_ops(ops):
            html, n = _update_markup(op["html"], ctx, store, force, findings, path, lambda _: line,
                                     "in the editor's saved edits: ")
            if n:
                op["html"] = html
                changed += n
        if changed:
            body = json.dumps(ops, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
            out = out[:m.start(2)] + body + out[m.end(2):]
            count += changed
    if count:
        _write(path, out)
    return count, findings


def _update_markup(src, ctx, store, force, findings, path, line_at, where=""):
    tree = parse(src)
    outdated = set()
    for inst in instances(tree):
        ref, _, h = inst.get("data-ds-paste").partition("@")
        cur = store.get(ref)
        if cur is not None and (cur["hash"] != h or force):
            outdated.add(id(inst))

    def tops_in(n):
        found = []
        for c in n.elements():
            if id(c) in outdated:
                found.append(c)
            else:
                found.extend(tops_in(c))
        return found

    def fresh(inst):
        # nested instances first, so the outer one carries their new markup in its fill
        for c in tops_in(inst):
            new = fresh(c)
            if new is not None:
                _swap(c, new)
        ref, _, h = inst.get("data-ds-paste").partition("@")
        old = store.html_at(ref, h)
        line = line_at(inst)
        if old is None:
            findings.append(Finding("error", path, line, where + ref + "@" + h + ": this version is not in paste/history.json; re-paste it by hand"))
            return None
        spec, drift = diff(ctx.snippet_tree(old), inst)
        if drift:
            findings.append(Finding("error", path, line, where + ref + ": not updated, the pasted code was edited: " + "; ".join(drift[:4])))
            return None
        try:
            return render(store.get(ref), spec, ctx)
        except PasteError as e:
            findings.append(Finding("error", path, line, where + ref + ": not updated: " + str(e)))
            return None

    out, count = src, 0
    for inst in sorted(tops_in(tree), key=lambda n: n.start, reverse=True):
        new = fresh(inst)
        if new is None:
            continue
        out = out[:inst.start] + outer(new) + out[inst.end:]
        count += 1
    return out, count


def _check_instances(tree, ctx, store, path, line_at, findings, where=""):
    """Errors for edited pasted code; returns how many instances are outdated."""
    stale = 0
    for inst in instances(tree):
        ref, _, h = inst.get("data-ds-paste").partition("@")
        line = line_at(inst)
        html = store.html_at(ref, h)
        if html is None:
            findings.append(Finding("error", path, line, where +
                                    ("unknown snippet '" + ref + "'" if store.get(ref) is None and h not in store.history
                                     else ref + "@" + h + " is not in paste/history.json")))
            continue
        _, drift = diff(ctx.snippet_tree(html), inst)
        for d in drift:
            findings.append(Finding("error", path, line, where + ref + ": " + d + " (the snippet owns its classes and structure; "
                                    "change text and content attributes only, or re-paste)"))
        cur = store.get(ref)
        if cur is not None and cur["hash"] != h:
            stale += 1
    return stale


def check_file(path, store, regions=None, hand_built=True):
    """Unexpanded markers and edited pasted code are errors; outdated instances
    and hand-written copies of components are warnings. `regions` [(start, end)]
    limits the hand-built scan to an edit's spans."""
    src = _read(path)
    tree = parse(src)
    ctx, findings = Ctx(store, path), []
    for m in _markers(tree):
        findings.append(Finding("error", path, line_of(src, m.start),
                                "unexpanded <ds-paste ref=\"" + (m.get("ref") or "") + "\">: run ds_paste.py expand"))
    stale = _check_instances(tree, ctx, store, path, lambda n: line_of(src, n.start), findings)
    m, ops = saved_edits(src)
    if ops:
        line = line_of(src, m.start())
        for op in _pasted_ops(ops):
            stale += _check_instances(parse(op["html"]), ctx, store, path, lambda _: line, findings,
                                      "in the editor's saved edits: ")
    if stale:
        findings.append(Finding("warn", path, 1, str(stale) + " pasted instance(s) predate the current design system; "
                                "run ds_paste.py update " + os.path.basename(path)))
    if hand_built:
        def go(n, inside):
            for c in n.elements():
                if c.get("data-ds-paste"):
                    go(c, True)
                    continue
                if c.get("data-ds-fill") is not None:
                    go(c, False)
                    continue
                if not inside and c.tag != "ds-paste" and (regions is None or any(a <= (c.start or 0) < b for a, b in regions)):
                    hit = store.closest(c)
                    if hit:
                        findings.append(Finding("warn", path, line_of(src, c.start),
                                                "hand-written " + describe(c) + ": paste it instead, e.g. <ds-paste ref=\"" + hit + "\">"))
                        continue
                go(c, inside)
        go(tree, False)
    return findings


# ---------------------------------------------------------------------------
# CLI

def find_project_root(path):
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.isdir(os.path.join(d, "design-systems")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def bound_ds_dir(page_path):
    """Same binding rule as Woven: meta.dsRef in editor/<prototype>.data.js or editor/data.js, else the only DS."""
    root = find_project_root(page_path)
    if not root:
        return None
    cands = []
    rel = os.path.relpath(os.path.abspath(page_path), os.path.join(root, "source"))
    if not rel.startswith(".."):
        cands.append(os.path.join(root, "editor", rel.split(os.sep)[0] + ".data.js"))
    cands.append(os.path.join(root, "editor", "data.js"))
    for p in cands:
        if os.path.isfile(p):
            txt = _read(p)
            m = re.search(r'dsRef["\']?\s*:\s*\{[^}]*?\bid["\']?\s*:\s*["\']([A-Za-z0-9_.\-]+)["\']', txt) or \
                re.search(r'dsRef["\']?\s*:\s*["\']([A-Za-z0-9_.\-]+)["\']', txt)
            if m and os.path.isdir(os.path.join(root, "design-systems", m.group(1))):
                return os.path.join(root, "design-systems", m.group(1))
    dirs = [d for d in os.listdir(os.path.join(root, "design-systems"))
            if os.path.isdir(os.path.join(root, "design-systems", d)) and not d.startswith(".")]
    return os.path.join(root, "design-systems", dirs[0]) if len(dirs) == 1 else None


def resolve_ds(explicit, pages):
    if explicit:
        return os.path.abspath(explicit)
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(here) == "paste" and os.path.isfile(os.path.join(os.path.dirname(here), "gallery.html")):
        return os.path.dirname(here)
    if pages:
        return bound_ds_dir(pages[0])
    if os.path.isfile("gallery.html"):
        return os.getcwd()
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Paste design-system components by copy (see the module docstring).")
    ap.add_argument("command", choices=("snippets", "show", "expand", "update", "check"))
    ap.add_argument("targets", nargs="*", help="pages, or a snippet ref for show")
    ap.add_argument("--ds-dir", help="design-systems/<id> (default: the folder this copy lives in, or the page's DS)")
    ap.add_argument("--force", action="store_true", help="update: re-paste even instances that are current")
    ap.add_argument("--no-chrome", action="store_true", help="snippets: never render the gallery with Chrome")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    pages = a.targets if a.command in ("expand", "update", "check") else []
    ds_dir = resolve_ds(a.ds_dir, pages)
    if not ds_dir or not os.path.isfile(os.path.join(ds_dir, "gallery.html")):
        print("ds_paste: no design system with a gallery.html (pass --ds-dir design-systems/<id>)", file=sys.stderr)
        return 2
    if a.command == "snippets":
        store = build_snippets(ds_dir, chrome=not a.no_chrome)
        print("ds_paste: " + str(len(store.items)) + " snippets in " + str(len(store.families)) + " families -> " +
              os.path.relpath(store.dir))
        return 0 if store.items else 1
    store = ensure_snippets(ds_dir, chrome=not a.no_chrome)
    if not store or not store.items:
        print("ds_paste: no specimens found in " + os.path.join(ds_dir, "gallery.html"), file=sys.stderr)
        return 2
    if a.command == "show":
        if not a.targets:
            print("ds_paste: show needs a snippet ref", file=sys.stderr)
            return 2
        status = 0
        for ref in a.targets:
            s = store.get(ref)
            if s is None:
                near = difflib.get_close_matches(ref, list(store.items), n=5, cutoff=0.4)
                print("unknown snippet '" + ref + "'" + (" - close: " + ", ".join(near) if near else ""))
                status = 1
                continue
            root = assign_keys(fragment(s["html"]))
            print(s["id"] + "  (" + s["name"] + ")\n\n" + s["html"] + "\n\nparts:")
            for depth, n in part_rows(root):
                if n.group is not None and n is not n.group.members[0]:
                    continue
                t = htmllib.unescape(norm_space(direct_text(n)))
                flags = (" repeats x" + str(len(n.group.members)) if n.group is not None else "")
                attrs = " ".join(k for k, _ in n.attrs if content_attr(k))
                print("  " + "  " * depth + n.key + "  " + describe(n) + flags + ('  "' + t[:40] + '"' if t else "") +
                      ("  [" + attrs + "]" if attrs else ""))
            print()
        return status
    findings, changed = [], 0
    for p in pages:
        if a.command == "expand":
            n, f = expand_file(p, store)
        elif a.command == "update":
            n, f = update_file(p, store, force=a.force)
        else:
            n, f = 0, check_file(p, store)
        changed += n
        findings.extend(f)
    if a.json:
        print(json.dumps({"changed": changed, "findings": [vars(f) for f in findings]}, indent=1))
    else:
        for f in findings:
            print(f.fmt(os.getcwd()))
        if a.command == "expand":
            print("ds_paste: expanded " + str(changed) + " marker(s)")
        elif a.command == "update":
            print("ds_paste: updated " + str(changed) + " instance(s)")
    return 1 if any(f.level == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())

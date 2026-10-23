"""Split the document template's stylesheets into component-DS files.

Every rule goes to the owner of the FIRST non-state class in its selector
(a parent-context rule like .modal__actions .btn lands in the parent). A
selector list spanning several owners is split into one rule per owner with
the same declarations. Element-only selectors go to foundations/base.css.
Rules whose owner is not part of the starter are dropped and reported.
"""
import re
from collections import OrderedDict

STATE = re.compile(r"^(is|has|js)-")
CLASS_RE = re.compile(r"\.([a-zA-Z_][\w-]*)")
COLOR_LITERAL_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\s*\(")


def bem_root(c):
    return re.split(r"__|--", c)[0]


def strip_comments(css):
    return re.sub(r"/\*[\s\S]*?\*/", "", css)


def parse(css):
    """Top-level items: ('import', text) | ('rule', prelude, body) |
    ('at', prelude, [items]) for @media/@supports | ('raw-at', prelude, body)
    for @keyframes / @font-face."""
    css = strip_comments(css)
    items, i, n = [], 0, len(css)
    while i < n:
        while i < n and css[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if css.startswith("@import", i) or css.startswith("@charset", i):
            # the statement ends at the first ; outside quotes and parens (a
            # Google Fonts URL carries ;-separated weights)
            j, quote, depth = i, None, 0
            while True:
                ch = css[j]
                if quote:
                    quote = None if ch == quote else quote
                elif ch in "'\"":
                    quote = ch
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                elif ch == ";" and depth == 0:
                    break
                j += 1
            items.append(("import", css[i:j + 1].strip()))
            i = j + 1
            continue
        j = css.index("{", i)
        prelude = css[i:j].strip()
        depth, k = 1, j + 1
        while depth:
            if css[k] == "{":
                depth += 1
            elif css[k] == "}":
                depth -= 1
            k += 1
        body = css[j + 1:k - 1]
        if prelude.startswith("@media") or prelude.startswith("@supports"):
            items.append(("at", prelude, parse(body)))
        elif prelude.startswith("@"):
            items.append(("raw-at", prelude, body))
        else:
            items.append(("rule", prelude, body))
        i = k
    return items


def split_selectors(prelude):
    out, depth, cur = [], 0, ""
    for ch in prelude:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def tidy_body(body):
    decls = [d.strip() for d in body.split(";") if d.strip()]
    return ";".join(decls) + ";"


def rename_classes(sel, mapping):
    """Swap whole class names in a selector (.bar -> .chart__bar)."""
    if not mapping:
        return sel
    return CLASS_RE.sub(lambda m: "." + mapping.get(m.group(1), m.group(1)), sel)


class Splitter(object):
    def __init__(self, root_owner, literal_map, keyframe_owner):
        self.root_owner = root_owner          # class root -> owner key, or None to drop
        self.literal_map = literal_map        # [(regex, replacement)]
        self.keyframe_owner = keyframe_owner  # keyframes name -> owner
        self.out = OrderedDict()              # owner -> [css text chunks]
        self.dropped = OrderedDict()          # root -> count
        self.unknown = OrderedDict()
        self.rename = {}                      # exact selector -> new selector, or None to drop (per source file)
        self.class_rename = {}                # owner -> {class: new class}, applied after the owner is known

    def owner_of(self, sel):
        if sel.startswith(":root"):
            return "tokens"
        for c in CLASS_RE.findall(sel):
            if STATE.match(c):
                continue
            r = bem_root(c)
            if r in self.root_owner:
                return self.root_owner[r]
            self.unknown[r] = self.unknown.get(r, 0) + 1
            return None
        return "foundations/base"

    def fix_literals(self, text):
        for rx, rep in self.literal_map:
            text = rx.sub(rep, text)
        return text

    def emit(self, owner, text):
        self.out.setdefault(owner, []).append(text)

    def rules(self, items, wrap=None):
        """Group the item list per owner (keeping order) and emit."""
        for it in items:
            if it[0] == "import":
                continue
            if it[0] == "at":
                sub = Splitter(self.root_owner, self.literal_map, self.keyframe_owner)
                sub.rename = self.rename
                sub.class_rename = self.class_rename
                sub.rules(it[2])
                for owner, chunks in sub.out.items():
                    self.emit(owner, it[1] + "{\n" + "\n".join("  " + c for c in chunks) + "\n}")
                for k, v in sub.dropped.items():
                    self.dropped[k] = self.dropped.get(k, 0) + v
                for k, v in sub.unknown.items():
                    self.unknown[k] = self.unknown.get(k, 0) + v
                continue
            if it[0] == "raw-at":
                name = it[1].split()[-1]
                owner = self.keyframe_owner.get(name)
                if owner:
                    self.emit(owner, it[1] + "{" + it[2].strip() + "}")
                continue
            prelude, body = it[1], tidy_body(self.fix_literals(it[2]))
            groups = OrderedDict()
            for sel in split_selectors(prelude):
                orig = sel
                sel = self.rename.get(sel, sel)
                owner = self.owner_of(sel) if sel is not None else None
                if owner is None:
                    r = next((bem_root(c) for c in CLASS_RE.findall(orig) if not STATE.match(c)), orig)
                    self.dropped[r] = self.dropped.get(r, 0) + 1
                    continue
                sel = rename_classes(sel, self.class_rename.get(owner))
                if sel not in groups.setdefault(owner, []):     # two old names can map to one new one
                    groups[owner].append(sel)
            for owner, sels in groups.items():
                self.emit(owner, ",".join(sels) + "{" + body + "}")

"""preamble_pick.py - fit the capabilities preamble to the work a spawn starts
with, using the typed judge (editor/typed_judge.py) on a FIXED checklist
(editor/kinds/preamble_checklist.py).

Before the CLI starts, the judge reads the message that starts the spawn and
answers the checklist: one question per gated section and block of the
preamble, and one question per design-system component, built from that
component's own catalog entry. Every part the judge confidently says the
work does not need is left out, and an index section names what was left out
and how to fetch it. The pick is stored on the run, so a resume rebuilds the
same prompt, and a later message that needs a part left out gets that part
added to the message (serve.py, _preamble_send); the system prompt itself
never changes after the spawn, so the prompt cache stays warm.

Nothing breaks without a judge. No judge set up, typed judgment off, every
call failing: there is no pick, and the preamble is the full one,
byte-identical to a build without this module. A part is left out only on a
confident no (noul under SKIP_BELOW); an unsure answer, a failed call or a
part with no checklist row keeps the part.

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Iterable, List, Optional

try:
    from kinds import preamble_checklist as checklist
except ImportError:  # imported with editor/kinds itself on sys.path
    import preamble_checklist as checklist  # type: ignore

# A part is left out only when the judge says no with a noul under this.
# Between it and 0.5 the judge is unsure, and an unsure part stays.
SKIP_BELOW = 0.25
# Questions per judge call. Clef takes at most 64 (editor/judges.json); the
# chunks are fixed so every judge answers the same requests.
CHUNK = 64
PARALLEL = 4
INDEX_HEADER = "## Parts of these rules not loaded yet"
APP_SECTION = "## App capabilities"
# Sections whose bold-titled paragraphs are blocks of their own: (header
# start, id prefix, the name a block is given when it travels alone).
BLOCK_SECTIONS = (
    (APP_SECTION, "app.", "App capabilities"),
    ("## Verify your visual work", "verify.", "Verify your visual work"),
)
CATALOG_ID = "ds-catalog"
ENTRY_MAX = 300

_EMBED_OPEN = ("<design-system-index>", "<design-system-catalog>")
_EMBED_CLOSE = ("</design-system-index>", "</design-system-catalog>")


def _slug(text: str, n: int = 60) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:n].strip("-") or "part"


def _row(table: Dict[str, str], text: str) -> Optional[str]:
    """The key of the row whose start matches `text` (longest wins)."""
    best = None
    for key in table:
        if text.startswith(key) and (best is None or len(key) > len(best)):
            best = key
    return best


def _lines(text: str) -> List[tuple]:
    """(offset, line) for every line, keeping the offset of its first char."""
    out, pos = [], 0
    for ln in text.split("\n"):
        out.append((pos, ln))
        pos += len(ln) + 1
    return out


def _heads(text: str, marker: str) -> List[tuple]:
    """(offset, header line) of each header of the preamble itself that
    opens with `marker` (`## ` or `### `): never one inside a code fence or
    inside an embedded design-system catalog (those belong to the DS file)."""
    out, fence, embed = [], False, False
    for pos, ln in _lines(text):
        s = ln.strip()
        if s in _EMBED_OPEN:
            embed = True
        elif s in _EMBED_CLOSE:
            embed = False
        elif not embed and ln.lstrip().startswith("```"):
            fence = not fence
        elif not embed and not fence and ln.startswith(marker):
            out.append((pos, ln))
    return out


def _section_starts(text: str) -> List[tuple]:
    """(offset, header line) of each `## ` header of the preamble itself."""
    return _heads(text, "## ")


def _blocks(text: str, start: int, end: int, prefix: str = "app.", within: str = "App capabilities") -> List[Dict[str, Any]]:
    """The bold-titled blocks of a section: a paragraph opening with
    `**Title**` (or `> **Title**`) starts one, and it runs to the next such
    paragraph or the section end."""
    heads = []
    for m in re.finditer(r"(?:^|\n[ \t]*\n)((?:> )?\*\*(.+?)\*\*)", text[start:end]):
        heads.append((start + m.start(1), m.group(2)))
    out = []
    for i, (pos, title) in enumerate(heads):
        stop = heads[i + 1][0] if i + 1 < len(heads) else end
        key = _row(checklist.BLOCKS, title)
        out.append({"id": prefix + _slug(key or title, 50), "kind": "block", "name": title.rstrip(":."),
                    "start": pos, "end": stop, "ask": checklist.BLOCKS.get(key) if key else None,
                    "within": within})
    return out


def _parts(text: str, start: int, end: int, header: str, subs: List[tuple]) -> List[Dict[str, Any]]:
    """The `### ` parts of one section: each runs to the next `### ` header
    or the section end."""
    inner = [(p, h) for p, h in subs if start < p < end]
    out = []
    for i, (pos, h) in enumerate(inner):
        stop = inner[i + 1][0] if i + 1 < len(inner) else end
        key = _row(checklist.SUBSECTIONS, h)
        out.append({"id": _slug((key or h)[4:]), "kind": "part", "name": h[4:].strip(),
                    "start": pos, "end": stop, "ask": checklist.SUBSECTIONS.get(key) if key else None,
                    "parent": header})
    return out


def _inside(u: Dict[str, Any], v: Dict[str, Any]) -> bool:
    """Whether unit `u` lies within unit `v` (and is not `v`)."""
    return u is not v and v["start"] <= u["start"] and u["end"] <= v["end"] and \
        (u["start"], u["end"]) != (v["start"], v["end"])


# The label a DESIGN.md catalog row opens with: a short capitalised name,
# then two spaces or its first class / selector. "Check button .check-btn",
# "Button       .btn + --primary".
_ENTRY_LABEL = re.compile(r"([A-Z][\w/&'+-]*(?: [\w/&'+-]+){0,3}?)(?=\s{2,}|\s+[.\[(<]|\s*$)")


def _doc_components(text: str, start: int, end: int, seen: set) -> List[Dict[str, Any]]:
    """One unit per component entry of an embedded DESIGN.md: inside the
    code fences of its component sections (a `## ` of the DS file whose
    title says component), an entry is a line at column 0 that opens with a
    component label, plus the indented lines under it. Any other line (a
    utility-class list, prose that wraps at column 0) belongs to no entry
    and always stays."""
    out = []
    in_comp, fence, cur = False, False, None

    def close(pos):
        nonlocal cur
        if cur is not None:
            cur["end"] = pos
            out.append(cur)
            cur = None

    for pos, ln in _lines(text[start:end]):
        pos += start
        if not fence and ln.startswith("## "):
            close(pos)
            in_comp = "component" in ln.lower()
            continue
        if ln.lstrip().startswith("```"):
            close(pos)
            fence = not fence
            continue
        if not (in_comp and fence):
            continue
        if not ln.strip():
            close(pos)
        elif not ln[0].isspace():
            close(pos)
            m = _ENTRY_LABEL.match(ln)
            if m and len(m.group(1)) <= 32:
                cur = {"kind": "component", "name": m.group(1), "start": pos}
        # an indented line continues the open entry
    close(end)
    return [_component(u, text, seen) for u in out]


def _block_components(text: str, start: int, end: int, seen: set) -> List[Dict[str, Any]]:
    """One unit per block line (`- <ds-name ...>`) of an embedded component
    design system's CATALOG.md."""
    out = []
    for pos, ln in _lines(text[start:end]):
        m = re.match(r"- <(ds-[a-z0-9-]+)", ln)
        if m:
            out.append(_component({"kind": "component", "name": m.group(1), "start": start + pos,
                                   "end": start + pos + len(ln) + 1}, text, seen))
    return out


def _component(u: Dict[str, Any], text: str, seen: set) -> Dict[str, Any]:
    base = "ds." + _slug(u["name"], 50)
    uid, n = base, 2
    while uid in seen:
        uid, n = "%s-%d" % (base, n), n + 1
    seen.add(uid)
    entry = re.sub(r"\s+", " ", text[u["start"]:u["end"]]).strip()
    u.update(id=uid, entry=entry[:ENTRY_MAX], ask=None)
    return u


def units(text: str) -> List[Dict[str, Any]]:
    """Every part of the preamble the checklist knows about, in order:
    sections (`## `), their `### ` parts, the bold-titled blocks of the App
    capabilities and visual-verification sections, the embedded
    design-system catalog as a whole, and its components. Each unit is
    {id, kind, name, start, end, ask} where `ask` is a QUESTIONS id, ALWAYS,
    or None (no row: never left out). Components carry `entry` (their
    catalog text) instead. A part, block or component lies inside its
    section, and a component inside the catalog."""
    heads = _section_starts(text)
    subs = _heads(text, "### ")
    out, seen = [], set()
    for i, (pos, header) in enumerate(heads):
        stop = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        key = _row(checklist.SECTIONS, header)
        out.append({"id": _slug((key or header)[3:]), "kind": "section", "name": header[3:].strip(),
                    "start": pos, "end": stop, "ask": checklist.SECTIONS.get(key) if key else None})
        for start, prefix, within in BLOCK_SECTIONS:
            if header.startswith(start):
                out.extend(_blocks(text, pos, stop, prefix, within))
        out.extend(_parts(text, pos, stop, header, subs))
    for tag_open, tag_close, split in (("<design-system-index>", "</design-system-index>", _doc_components),
                                       ("<design-system-catalog>", "</design-system-catalog>", _block_components)):
        a = text.find(tag_open)
        b = text.find(tag_close, a + 1) if a >= 0 else -1
        if a >= 0 and b > a:
            uid = CATALOG_ID if CATALOG_ID not in seen else CATALOG_ID + "-2"
            seen.add(uid)
            out.append({"id": uid, "kind": "catalog", "name": "Design-system catalog",
                        "start": a, "end": b + len(tag_close), "ask": checklist.DS_CATALOG})
            out.extend(split(text, a, b, seen))
    return out


def _cuttable(u: Dict[str, Any]) -> bool:
    return u["kind"] == "component" or bool(u.get("ask") and u["ask"] != checklist.ALWAYS)


def mode_leaves_out(us: Iterable[Dict[str, Any]], mode: Optional[str],
                    facts: Optional[Dict[str, Any]] = None) -> set:
    """The ids left out without asking: the parts `mode` leaves out
    (checklist.MODE_LEAVES_OUT) and the parts whose fact (checklist.FACTS)
    is known to be false, with the components of a catalog left out."""
    asks = set(checklist.MODE_LEAVES_OUT.get(mode or "", ()))
    asks |= {k for k, v in (facts or {}).items() if k in checklist.FACTS and v is False}
    us = list(us)
    out = {u["id"] for u in us if u.get("ask") in asks}
    for c in [u for u in us if u["kind"] == "catalog" and u["id"] in out]:
        out.update(u["id"] for u in us if u["kind"] == "component" and _inside(u, c))
    return out


def _qid(u: Dict[str, Any]) -> Optional[str]:
    if u["kind"] == "component":
        return "c." + u["id"][3:][:96]
    ask = u.get("ask")
    return ("q." + ask) if ask and ask != checklist.ALWAYS and ask in checklist.QUESTIONS else None


def questions(us: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """{question id: question} for the units that can be left out. Sections
    and blocks that share a checklist question share one question."""
    out = {}  # type: Dict[str, Dict[str, Any]]
    for u in us:
        qid = _qid(u)
        if not qid or qid in out:
            continue
        out[qid] = (checklist.component_question(u["name"], u["entry"]) if u["kind"] == "component"
                    else checklist.QUESTIONS[u["ask"]])
    return out


def _noul(a: Any) -> Optional[float]:
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return float(a)
    if isinstance(a, dict) and isinstance(a.get("noul"), (int, float)) and not isinstance(a.get("noul"), bool):
        return float(a["noul"])
    return None


def judge_units(text: str, state: str, judge: Optional[Callable[..., Dict[str, Any]]],
                only: Optional[Iterable[str]] = None, mode: Optional[str] = None,
                facts: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Ask the judge about every gated unit of `text` (or only the ids in
    `only`). The parts the chat `mode` leaves out, and the parts whose fact
    is false in `facts`, are not asked: they are left out. A part whose fact
    is true or unknown is kept. A catalog left out takes its components with
    it. {"skip": [ids it may leave out], "judge": name} or None when no
    question was answered (no judge, nothing to ask, every call failed)."""
    if judge is None:
        return None
    want = set(only) if only is not None else None
    every = units(text)
    us = [u for u in every if (_qid(u) or u.get("ask") in checklist.FACTS)
          and (want is None or u["id"] in want)]
    forced = mode_leaves_out(every, mode, facts)
    qs = questions(u for u in us if u["id"] not in forced)
    if not qs and not any(u["id"] in forced for u in us):
        return None
    answers, name = {}, None
    if qs:
        ids = list(qs)
        chunks = [{q: qs[q] for q in ids[i:i + CHUNK]} for i in range(0, len(ids), CHUNK)]

        def ask(chunk):
            try:
                r = judge(state, chunk)
                return r if isinstance(r, dict) and isinstance(r.get("answers"), dict) else None
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(PARALLEL, len(chunks))) as pool:
            results = list(pool.map(ask, chunks))
        for r in results:
            if r:
                answers.update(r["answers"])
                name = name or r.get("provider")
        if not answers:
            return None
    skip = []
    for u in us:
        if u["id"] in forced:
            skip.append(u["id"])
            continue
        v = _noul(answers.get(_qid(u)))
        if v is not None and v < SKIP_BELOW:
            skip.append(u["id"])
    left = set(skip)
    for c in [u for u in us if u["kind"] == "catalog" and u["id"] in left]:
        for u in us:
            if u["kind"] == "component" and _inside(u, c) and u["id"] not in left:
                skip.append(u["id"])
                left.add(u["id"])
    out = {"skip": skip, "judge": name}
    if mode and any(u["id"] in forced for u in us):
        out["mode"] = mode
    return out


def _outermost(us: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """`us` without the units that lie inside another of them."""
    return [u for u in us if not any(_inside(u, v) for v in us)]


COMPACT_PROFILE = "capability-index-v1"

# These are reference manuals. Keep provider availability, selected models,
# project scope, permissions, gates, and the bound design system inline.
_REFERENCE_QUESTIONS = {"media", "real_named", "three_d", "sprite", "same_subject",
                        "game_chrome", "audio", "runtime_voice", "image_region", "acts"}
_INLINE_BLOCKS = {"app.live-provider-availability-this-run", "app.image-gen-providers-integrated",
                  "app.local-tool-availability-this-run", "app.default-models-per-capability-this-run"}


def apply(text: str, pick: Optional[Dict[str, Any]]) -> str:
    """The preamble with the pick's left-out units cut, and the index of
    what was cut placed after the App capabilities section. No pick, or a
    pick that cuts nothing that still exists, returns `text` unchanged."""
    skip = set((pick or {}).get("skip") or [])
    compact = (pick or {}).get("profile") == COMPACT_PROFILE
    if not skip and not compact:
        return text
    us = units(text)
    if compact:
        cut = [u for u in us if u["kind"] == "block" and u["id"].startswith("app.")
               and u["ask"] in _REFERENCE_QUESTIONS and u["id"] not in _INLINE_BLOCKS]
    else:
        cut = _outermost([u for u in us if u["id"] in skip and _cuttable(u)])
    if not cut:
        return text
    app = next((u for u in us if u["kind"] == "section" and u["name"].startswith(APP_SECTION[3:])), None)
    at = app["end"] if app else len(text)
    if compact:
        index = ("**Capability guides.** Before using a capability below or deciding it is unavailable, "
                 "load its guide by ID. Multiple IDs can be comma-separated.\n"
                 "`curl -fsS \"$TH_DAEMON_URL/__capabilities?section=part&id=<id>&run=$TH_RUN_ID&project=$TH_PROJECT_ID\"`\n"
                 + ", ".join(u["id"] for u in cut) + "\n\n")
    else:
        index = _index(text, cut)
    out = text
    for u in sorted(cut, key=lambda u: u["start"], reverse=True):
        out = out[:u["start"]] + out[u["end"]:]
        if u["start"] < at:
            at -= u["end"] - u["start"]
    if app and not out[:at].endswith("\n\n"):
        index = "\n" + index
    return out[:at] + index + out[at:]


def _short(name: str, n: int = 56) -> str:
    """A part's title as the index names it: up to its first " - " or
    "(" aside, at most `n` characters."""
    s = re.split(r" - | \(", name, 1)[0].strip().rstrip(":.")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "..."


def _index(text: str, cut: List[Dict[str, Any]]) -> str:
    parts = [u for u in cut if u["kind"] != "component"]
    comps = [u for u in cut if u["kind"] == "component"]
    lines = [INDEX_HEADER, "",
             "A checklist read the request that started this thread and left out the parts below, "
             "because that request did not need them. When a later message needs one, it arrives with that message."]
    if parts:
        lines[-1] += (" If you need one before then, fetch it: "
                      "`curl -s \"$TH_DAEMON_URL/__capabilities?section=part&id=<id>&run=$TH_RUN_ID&project=$TH_PROJECT_ID\"`.")
        lines += ["- `%s`: %s" % (u["id"], _short(u["name"])) for u in parts]
    src = re.search(r"\(embedded from `([^`]+)`\)", text)
    if any(u["kind"] == "catalog" for u in parts):
        lines.append("The design system is still bound: before you place or style anything on a screen, "
                     "fetch `%s`%s." % (CATALOG_ID, (" or Grep `%s`" % src.group(1)) if src else ""))
    if comps:
        where = ("its full entry is in `%s`: Grep its name there before you place it" % src.group(1)) if src else \
                "its full entry is in the design system's catalog file: Grep its name there before you place it"
        lines.append("Design-system components not loaded (each is still part of the design system; %s): %s."
                     % (where, ", ".join(dict.fromkeys(u["name"] for u in comps))))
    return "\n".join(lines) + "\n\n"


def extract(text: str, ids: Iterable[str], drop: Iterable[str] = ()) -> str:
    """The full text of the units named by `ids`, in preamble order: what a
    later message gets when it needs a part the first one did not. A unit
    inside another one named is not repeated, and the units named by `drop`
    are cut out of the units that hold them (a catalog sent without the
    components the message still does not need)."""
    want, dropped = set(ids), set(drop)
    every = units(text)
    named = _outermost([u for u in every if u["id"] in want])
    chunks = []
    for u in named:
        holes = _outermost([v for v in every if v["id"] in dropped and _cuttable(v) and _inside(v, u)])
        body, at = "", u["start"]
        for h in sorted(holes, key=lambda h: h["start"]):
            body += text[at:h["start"]]
            at = h["end"]
        body = (body + text[at:u["end"]]).strip("\n")
        if u["kind"] == "block":
            body = "From %s:\n%s" % (u.get("within") or "App capabilities", body)
        elif u["kind"] == "component":
            body = "Design-system component `%s` (catalog entry):\n%s" % (u["name"], body)
        elif u["kind"] == "catalog":
            body = "The design-system catalog:\n" + body
        chunks.append(body)
    return "\n\n".join(chunks)


def skipped_names(text: str, ids: Iterable[str]) -> List[str]:
    want = set(ids)
    return [u["name"] for u in units(text) if u["id"] in want]

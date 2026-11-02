"""Simulated personas - research-based user profiles that critique the work.

Two halves:

  1. STORE - <project>/personas/personas.json, one record per persona, synced
     with the project (it is research, not machine-local state). Edited from
     the Personas panel on the workflow rail (canvas and preview).

  2. CRITIQUE - the composer's critic picker arms a critique for a message.
     When the agent finishes that work it POSTs /__critic/run with the
     CHANGES it made (each in a user's words, with the pages to open). One
     message can carry several changes, each meets different personas, and
     a persona can meet one change through several journeys. So, per change:
       - a FAST model plans it: the plain-language summary, which of the
         chosen personas it touches, and one to three JOURNEYS (task tables),
         each naming the personas who take it,
       - every journey is walked in a real browser (tools/qa/persona_walk.py),
         screenshotting every step, once per device its personas use,
       - every persona x change it touches is one REVIEW: an ISOLATED one-shot
         with NO tools, whose prompt carries only its profile, the documents
         the user granted it, the change's summary and (simulate) the steps of
         its journeys through that change. A persona never sees code, file
         names or the agent's transcript. It runs on the economy model unless
         the persona is marked deep thinking (then the thread's own model).
     The report lives under <project>/personas/critiques/<id>/ (gitignored)
     and is streamed to the chat thread as a `persona_critique` event the
     card renders; the agent gets a text digest to turn into suggestions.

The store also feeds the canvas's Simulated testing assistant: personas
picked on that node are played as written by its testers (tester_profiles).

serve.py injects the model calls, the page resolver and the event sink
(see run_critique's `deps`), so this module stays free of daemon state.
"""
from __future__ import annotations  # keep annotations 3.9-safe (daemon runs system py)

import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

import references as _references

_LOCK = threading.Lock()

ID_RE = re.compile(r"^p_[a-z0-9]{4,24}$")
CRITIQUE_ID_RE = re.compile(r"^c_[a-f0-9]{10}$")
HOWS = ("text", "simulate")
DEVICES = ("desktop", "mobile")

# The profile is ONE free markdown text. Only two things are read out of it:
# the name (its first line) and the device (a "Device: phone" line makes a
# simulation use a phone screen). Everything else goes to the persona as is.
PROFILE_CAP = 20000
MAX_PERSONAS = 40
MAX_KNOWLEDGE = 24

# Taste: images of apps, styles and products the persona likes or feels at
# home with. Uploaded into personas/taste/ (synced with the project), each
# file prefixed with its persona's id so a delete can take its files along,
# or picked like What they know: project images and folders, and references.
TASTE_DIR = "personas/taste"
TASTE_EXTS = {"png": "png", "jpeg": "jpg", "jpg": "jpg", "webp": "webp", "gif": "gif"}
TASTE_BYTES = 5 * 1024 * 1024
MAX_TASTE = 8

# Granted knowledge: documents only. A persona never reads code, so markup,
# scripts and styles are refused even inside a granted folder.
DOC_EXTS = {"md", "markdown", "txt", "csv", "tsv", "json", "yaml", "yml"}
IMAGE_EXTS = {"png", "jpg", "jpeg", "webp", "gif"}
CODE_EXTS = {"html", "htm", "js", "mjs", "cjs", "ts", "tsx", "jsx", "css", "scss",
             "less", "py", "sh", "rb", "go", "rs", "java", "swift", "kt", "vue",
             "svelte", "php", "glsl", "frag", "vert", "wgsl", "svg", "xml"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".history", ".trash", "critiques",
             "_attachments", "workflow"}
KNOW_FILE_CAP = 12000
KNOW_TOTAL_CAP = 40000
KNOW_IMAGES = 4
KNOW_IMAGE_BYTES = 3 * 1024 * 1024

# An entry of What they know or Taste is a project path, or "ref:<id>": one of
# the project's references (editor/references.py), looked up when it is read,
# so a reference can be an online location and an edit to it reaches every
# persona using it. "ref:f_<id>" is a references FOLDER: every reference in it
# and its subfolders, as the folder holds them at read time. Personas have no
# tools: the daemon opens a link for them.
REF_RE = re.compile(r"^ref:((?:r|f)_[a-z0-9]{4,24})$")
LINK_BYTES = 3 * 1024 * 1024
LINK_TIMEOUT = 20
LINK_WORKERS = 4

MAX_PAGES = 4
MAX_TASKS = 8
MAX_CHANGES = 4
MAX_JOURNEYS = 3      # per change
MAX_FLOWS = 8         # journeys walked per critique
MAX_SUGGESTIONS = 5
PERSONA_WORKERS = 4


# ── store ─────────────────────────────────────────────────────────────────

def store_dir(root):
    return os.path.join(root, "personas")


def store_path(root):
    return os.path.join(store_dir(root), "personas.json")


def critiques_dir(root):
    return os.path.join(store_dir(root), "critiques")


def load(root):
    try:
        with open(store_path(root), "r", encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return []
    rows = doc.get("personas") if isinstance(doc, dict) else None
    out = []
    for p in rows or []:
        if isinstance(p, dict) and ID_RE.match(str(p.get("id") or "")):
            if not isinstance(p.get("profile"), str) or not p["profile"].strip():
                p = dict(p, profile=_legacy_profile(p))
            out.append(p)
    return out


_LEGACY = (("demographics", "About"), ("goals", "Goals"), ("frustrations", "Frustrations"),
           ("behaviours", "Habits and context"))


def _legacy_profile(raw):
    """A persona saved by the first, field-by-field form, as one markdown text."""
    def txt(k):
        v = raw.get(k)
        return v.strip() if isinstance(v, str) else ""
    lines = ["# " + txt("name")] if txt("name") else []
    if txt("role"):
        lines.append(txt("role"))
    for key, head in _LEGACY:
        if txt(key):
            lines += ["", "## " + head, txt(key)]
    tail = []
    if raw.get("techComfort") in ("low", "medium", "high"):
        tail.append("Comfort with tech: " + raw["techComfort"])
    if raw.get("device") == "mobile":
        tail.append("Device: phone")
    if tail:
        lines += [""] + tail
    if txt("quote"):
        lines += ["", '> "%s"' % txt("quote").strip('"')]
    return "\n".join(lines)


_DEVICE_RE = re.compile(r"^[ \t>*-]*device\s*:\s*(.+)$", re.I | re.M)


def profile_name(text):
    """The persona's name: the profile's first line, heading marks dropped."""
    for line in (text or "").splitlines():
        t = line.strip().lstrip("#").strip().strip("*_").strip()
        if t:
            return t[:80]
    return ""


_META_RE = re.compile(r"^\s*(?:device|comfort with tech)\s*:", re.I)
_EMPTY_LINE_RE = re.compile(r"^\s*[-*>]?\s*$")
_HEADING_RE = re.compile(r"^\s*#{1,6}\s")


def profile_summary(text):
    """Who they are, in one line, for list rows and the critique card: the
    first written line after the name (empty skeleton bullets skipped)."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    for t in lines[1:]:
        if t.startswith("#") or t.startswith(">") or _META_RE.match(t):
            continue
        t = re.sub(r"^[-*]\s*", "", t).strip("*_ ")
        if re.search(r"\w", t):
            return t[:120]
    return ""


def profile_clean(text):
    """The profile as the persona reads it: the editor's skeleton bullets and
    headings that were left empty are dropped."""
    lines = [l for l in (text or "").splitlines() if not (l.strip() and _EMPTY_LINE_RE.match(l))]
    out = []
    for i, line in enumerate(lines):
        if _HEADING_RE.match(line) and i > 0:
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j >= len(lines) or _HEADING_RE.match(lines[j]):
                continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def profile_device(text):
    m = _DEVICE_RE.search(text or "")
    return "mobile" if m and re.search(r"\b(phone|mobile|iphone|android|smartphone)\b", m.group(1), re.I) else "desktop"


def _write(root, rows):
    os.makedirs(store_dir(root), exist_ok=True)
    path = store_path(root)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "personas": rows}, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def _clean_rel(p):
    """A project-relative path the user granted, or None."""
    if not isinstance(p, str):
        return None
    p = p.strip().replace("\\", "/").lstrip("/")
    while p.startswith("./"):
        p = p[2:]
    if not p or p.startswith("..") or "/../" in p or len(p) > 400:
        return None
    return p.rstrip("/") or None


def _clean_entry(p):
    """A granted entry: "ref:<id>" as is, otherwise a project path, or None."""
    if isinstance(p, str) and p.strip().startswith("ref:"):
        return p.strip() if REF_RE.match(p.strip()) else None
    return _clean_rel(p)


def normalize(raw, prev=None):
    """A persona record from the panel, validated. Raises ValueError."""
    if not isinstance(raw, dict):
        raise ValueError("persona must be an object")
    text = raw.get("profile") if isinstance(raw.get("profile"), str) else ""
    if not text.strip():
        text = _legacy_profile(raw)
    text = _DASH_RE.sub(" - ", text).strip()[:PROFILE_CAP]
    name = profile_name(text)
    if not name:
        raise ValueError("start the profile with the persona's name on the first line")
    pid = raw.get("id")
    pid = pid if isinstance(pid, str) and ID_RE.match(pid) else "p_" + secrets.token_hex(4)
    out = {"id": pid, "name": name, "role": profile_summary(text), "device": profile_device(text),
           "profile": text}
    know = []
    for p in raw.get("knowledge") or []:
        c = _clean_entry(p)
        if c and c not in know:
            know.append(c)
    out["knowledge"] = know[:MAX_KNOWLEDGE]
    # Another persona's uploads are not grantable: its delete sweeps them.
    taste = []
    for p in raw.get("taste") or []:
        c = _clean_entry(p)
        if c and (not c.startswith(TASTE_DIR + "/") or c.startswith(TASTE_DIR + "/" + pid + "-")) and c not in taste:
            taste.append(c)
    out["taste"] = taste[:MAX_TASTE]
    # Deep thinking: critique on the thread's own model instead of the
    # economy one (an expert whose judgement needs reasoning).
    if raw.get("deep") is True:
        out["deep"] = True
    now = int(time.time() * 1000)
    out["createdAt"] = (prev or {}).get("createdAt") or now
    out["updatedAt"] = now
    return out


def upsert(root, raw):
    with _LOCK:
        rows = load(root)
        prev = next((p for p in rows if p.get("id") == (raw or {}).get("id")), None)
        rec = normalize(raw, prev)
        if prev:
            rows = [rec if p.get("id") == rec["id"] else p for p in rows]
        else:
            if len(rows) >= MAX_PERSONAS:
                raise ValueError("at most %d personas per project" % MAX_PERSONAS)
            rows.append(rec)
        _write(root, rows)
        _sweep_taste(root, rows)
        return rec, rows


def delete(root, pid):
    with _LOCK:
        rows = [p for p in load(root) if p.get("id") != pid]
        _write(root, rows)
        _sweep_taste(root, rows, gone=pid)
        return rows


def save_taste(root, pid, data, mime_ext):
    """Store one taste image for a persona (saved or about to be). Returns its
    project-relative path."""
    if not ID_RE.match(pid or ""):
        raise ValueError("id must be a persona id")
    ext = TASTE_EXTS.get((mime_ext or "").lower())
    if not ext:
        raise ValueError("taste images must be png, jpg, webp or gif")
    if not data or len(data) > TASTE_BYTES:
        raise ValueError("a taste image must be under 5 MB")
    d = os.path.join(root, TASTE_DIR)
    os.makedirs(d, exist_ok=True)
    name = "%s-%s.%s" % (pid, secrets.token_hex(4), ext)
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)
    return TASTE_DIR + "/" + name


def _sweep_taste(root, rows, gone=None):
    """Drop taste images nothing points at: a removed image of a saved persona
    at once, a deleted persona's all, and a day-old upload from an editor that
    was never saved."""
    d = os.path.join(root, TASTE_DIR)
    try:
        names = os.listdir(d)
    except OSError:
        return
    kept = {t for p in rows for t in (p.get("taste") or [])}
    ids = {p.get("id") for p in rows}
    now = time.time()
    for name in names:
        pid = name.split("-", 1)[0]
        rel = TASTE_DIR + "/" + name
        if rel in kept:
            continue
        path = os.path.join(d, name)
        try:
            stale = now - os.path.getmtime(path) > 86400
        except OSError:
            continue
        if pid == gone or pid in ids or stale:
            try:
                os.remove(path)
            except OSError:
                pass


# ── the critique request riding on a message ──────────────────────────────

def norm_critic(raw):
    """{personas: [ids], how} from a composer send, or None when unarmed.
    An object with no personas is an explicit "off" and normalises to {}."""
    if not isinstance(raw, dict):
        return None
    ids = []
    for p in raw.get("personas") or []:
        if isinstance(p, str) and ID_RE.match(p) and p not in ids:
            ids.append(p)
    if not ids:
        return {}
    return {"personas": ids[:8], "how": raw.get("how") if raw.get("how") in HOWS else "text"}


def norm_changes(body, simulate):
    """The changes to critique from a /__critic/run body: `changes` as
    [{change, pages, flow}], or the first form's single {change, pages,
    flow}. A change with no pages of its own takes the body's. Raises
    ValueError."""
    raw = body.get("changes")
    if not isinstance(raw, list) or not raw:
        raw = [body]
    out = []
    for c in raw[:MAX_CHANGES]:
        if not isinstance(c, dict):
            continue
        text = c.get("change").strip() if isinstance(c.get("change"), str) else ""
        if not text:
            continue
        pages = c.get("pages") or body.get("pages")
        if isinstance(pages, str):
            pages = [pages]
        pages = [p.strip() for p in (pages or []) if isinstance(p, str) and p.strip()][:MAX_PAGES]
        if simulate and not pages:
            raise ValueError("pages: name the page(s) to open for every change (a prototype slug or a path under source/)")
        flow = c.get("flow") if isinstance(c.get("flow"), str) else ""
        out.append({"change": text[:4000], "pages": pages, "flow": flow.strip()[:600]})
    if not out:
        raise ValueError("changes: say what changed, in a user's words")
    return out


def critic_message(critic, names):
    """The block appended to a message the user armed a critique on."""
    ids = json.dumps(critic["personas"])
    who = ", ".join(names) or "the selected personas"
    sim = critic["how"] == "simulate"
    one = {"change": "<one change, in a user's words>"}
    if sim:
        one["pages"] = ["<prototype>/<page>.html"]
        one["flow"] = "<the steps a user takes to meet it, by on-screen labels>"
    body = {"personas": critic["personas"], "how": critic["how"], "changes": [one]}
    lines = [
        "",
        "",
        "---",
        "### Persona critique is armed for this message (the user ticked %s in the composer, %s)"
        % (who, "simulated on the pages" if sim else "as text"),
        "When the work this message asks for is DONE and changed something a person using the product would see or do, "
        "ask these simulated personas to critique it. Skip it when nothing a user would notice changed (an answer, a plan, "
        "a triage, a failed attempt) and say in one line that it was skipped and why.",
        "",
        "Start it with one call (it runs every persona in isolation; each call waits at most 100 seconds for them):",
        "curl -s -m 120 -X POST \"$TH_DAEMON_URL/__critic/run?project=$TH_PROJECT_ID&run=$TH_RUN_ID\" "
        "-H 'Content-Type: application/json' --data-binary @- <<'JSON'",
        json.dumps(body),
        "JSON",
        "- personas = %s and how = \"%s\": exactly these, the user picked them." % (ids, critic["how"]),
        "- changes: one entry per change a user meets on its own (a new option in a form, a renamed status on "
        "another screen), at most %d. Which personas each change touches, and the journeys through it, are worked "
        "out for you." % MAX_CHANGES,
        "- change: what changed, in the words of someone USING the product: what they now see, can do, and where. "
        "Never name code, files, selectors, components, settings keys or how it is built. The personas never see code.",
    ]
    if sim:
        lines += [
            "- pages: the page(s) a user opens to meet that change, start page first (at most %d), as a prototype "
            "slug or a path under source/, a query allowed: \"my-app\", \"my-app/settings.html?tab=billing\"." % MAX_PAGES,
            "- flow: one line, the path from the start page to the change, by on-screen labels.",
        ]
    lines += [
        "While the reply says \"status\": \"running\", call curl -s -m 120 \"$TH_DAEMON_URL/__critic/<id>?project=$TH_PROJECT_ID&wait=100&format=text\" "
        "again with its id; a simulation usually takes two to five minutes.",
        "",
        "Then end your reply with the personas' SUGGESTIONS: one bullet each, merged where two personas raise the same "
        "thing, each naming who raised it and how important it is. They are suggestions only: change NOTHING because of "
        "them and put no question card on them; the user decides what to do next. Group them by change. The full "
        "critique (screens, journeys, reactions) already shows in the thread, so do not retell it.",
    ]
    return "\n".join(lines)


# ── granted knowledge ─────────────────────────────────────────────────────

def _ext(path):
    return path.rsplit(".", 1)[-1].lower() if "." in os.path.basename(path) else ""


def resolve_entries(root, entries):
    """What each entry points at now, with the name the persona sees:
    {"path": rel} | {"link": url} | {"missing": why}. References are read
    fresh from references.json on every call; a folder entry becomes one
    entry per reference in it (carrying "via", the folder's name), and a
    reference granted twice (alone and through a folder) counts once."""
    rows, out, seen = None, [], set()

    def ref_entry(r, via=None):
        seen.add(r["id"])
        key = "link" if re.match(r"^https?://", r["location"], re.I) else "path"
        out.append(dict({key: r["location"], "name": r["name"]}, **({"via": via} if via else {})))

    for raw in entries or []:
        c = _clean_entry(raw)
        if not c:
            continue
        m = REF_RE.match(c)
        if not m:
            out.append({"path": c, "name": c})
            continue
        if rows is None:
            rows = _references.load(root)
        rid = m.group(1)
        if rid.startswith("f_"):
            inside = [r for r in rows if any(f["id"] == rid for f in r.get("path") or [])]
            if not inside and rid not in _references_folder_ids(_references.load_tree(root)):
                out.append({"missing": "a references folder that was removed", "name": "a removed folder"})
            for r in inside:
                if r["id"] not in seen:
                    ref_entry(r, via=next(f["name"] for f in r["path"] if f["id"] == rid))
            continue
        r = next((x for x in rows if x["id"] == rid), None)
        if not r:
            out.append({"missing": "a reference that was removed", "name": "a removed reference"})
        elif r["id"] not in seen:
            ref_entry(r)
    return out


def _references_folder_ids(tree):
    """Every folder id of the references tree (an empty folder holds no
    reference, so the rows alone cannot tell it from a removed one)."""
    out = set()
    for it in tree:
        if isinstance(it, dict):
            out.add(it["id"])
            out |= _references_folder_ids(it["items"])
    return out


def _export_url(url):
    """A shared Google Doc, Sheet or Slides link, as its plain export: the
    viewer page itself is a script shell with no readable text."""
    m = re.match(r"^https://docs\.google\.com/(document|spreadsheets|presentation)/d/([\w-]+)", url)
    if not m:
        return url
    kind, did = m.groups()
    if kind == "spreadsheets":
        g = re.search(r"[#&?]gid=(\d+)", url)
        return "https://docs.google.com/spreadsheets/d/%s/export?format=csv%s" % (did, "&gid=" + g.group(1) if g else "")
    return "https://docs.google.com/%s/d/%s/export?format=txt" % (kind, did)


class _PageText(HTMLParser):
    """The readable text of a web page: no scripts, styles or markup."""
    SKIP = {"script", "style", "noscript", "svg", "template", "head"}
    BLOCK = {"p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section",
             "article", "header", "footer", "main", "nav", "aside", "blockquote", "pre", "dt", "dd", "figcaption"}

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.parts, self.title, self._skip, self._in_title = [], "", 0, False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in self.SKIP:
            self._skip += 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)

    def text(self):
        lines = [re.sub(r"[ \t\r\f\v]+", " ", l).strip() for l in "".join(self.parts).split("\n")]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


_SIGNIN_RE = re.compile(r"^https?://(accounts\.google\.com|login\.microsoftonline\.com|[^/]+/(login|signin|sign-in|sign_in|auth)\b)", re.I)
_LINK_HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                               "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
                 "Accept": "text/html,text/plain,text/csv,application/json,image/*;q=0.9,*/*;q=0.5"}


def fetch_link(url, scratch):
    """Open a reference link as a signed-out visitor, fresh (never from an
    older copy). {"text": ...} for a document or page, {"image": path} for an
    image (saved under scratch), {"error": why} otherwise."""
    try:
        req = urllib.request.Request(_export_url(url), headers=_LINK_HEADERS)
        with urllib.request.urlopen(req, timeout=LINK_TIMEOUT) as r:
            final = r.geturl() or url
            ctype = (r.headers.get_content_type() or "").lower()
            charset = r.headers.get_content_charset() or "utf-8"
            data = r.read(LINK_BYTES + 1)
    except urllib.error.HTTPError as e:
        return {"error": "could not open it (HTTP %d)%s" % (
            e.code, ": it may need a sign-in, share it publicly" if e.code in (401, 403) else "")}
    except Exception as e:
        return {"error": "could not open it (%s)" % str(getattr(e, "reason", None) or e)[:120]}
    if _SIGNIN_RE.match(final):
        return {"error": "it needs a sign-in: share it publicly or add a copy to the project"}
    if ctype.startswith("image/"):
        ext = TASTE_EXTS.get(ctype.split("/", 1)[1])
        if not ext:
            return {"error": "a %s image, only png, jpg, webp or gif are read" % ctype.split("/", 1)[1]}
        if len(data) > KNOW_IMAGE_BYTES:
            return {"error": "the image is over 3 MB"}
        os.makedirs(scratch, exist_ok=True)
        path = os.path.join(scratch, "link-%s.%s" % (hashlib.sha1(url.encode("utf-8")).hexdigest()[:12], ext))
        with open(path, "wb") as f:
            f.write(data)
        return {"image": path}
    if ctype in ("text/javascript", "application/javascript", "text/css") or (
            ctype != "text/html" and _ext(final.split("?", 1)[0]) in CODE_EXTS):
        return {"error": "it is code, which personas never read"}
    if not (ctype.startswith("text/") or ctype in ("application/json", "application/xhtml+xml")):
        return {"error": "a %s file: personas read web pages, text documents and images" % (ctype or "unknown")}
    body = data[:LINK_BYTES].decode(charset, errors="replace")
    if ctype in ("text/html", "application/xhtml+xml"):
        p = _PageText()
        try:
            p.feed(body)
            p.close()
        except Exception:
            pass
        body = p.text()
    body = body.strip()
    if not body:
        return {"error": "the page has no readable text"}
    return {"text": body}


def knowledge_bundle(root, entries, links=None, scratch=None, open_links=True):
    """(text, image_paths, notes) for what a persona was granted: project
    files and folders, and references, whose links are opened fresh (`links`
    holds the ones a critique run already opened; open_links=False leaves
    links out for a caller that hands them over as addresses). Documents
    only; code is refused even inside a granted folder."""
    root_real = os.path.realpath(root)
    files, linked, notes = [], [], []
    for ent in resolve_entries(root, entries):
        if "missing" in ent:
            notes.append("%s, skipped" % ent["missing"])
            continue
        if "link" in ent:
            if open_links:
                linked.append(ent)
            continue
        c = ent["path"]
        absolute = os.path.realpath(os.path.join(root, c))
        if absolute != root_real and not absolute.startswith(root_real + os.sep):
            notes.append("%s: outside the project, skipped" % c)
            continue
        if os.path.isdir(absolute):
            found = 0
            for dirpath, dirnames, filenames in os.walk(absolute):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
                for name in sorted(filenames):
                    if name.startswith("."):
                        continue
                    files.append(os.path.join(dirpath, name))
                    found += 1
                    if found > 200:
                        break
                if found > 200:
                    notes.append("%s: more than 200 files, the rest skipped" % c)
                    break
        elif os.path.isfile(absolute):
            files.append(absolute)
        else:
            notes.append("%s: not found" % c)
    text_parts, images, used = [], [], 0
    code_skipped = 0

    def add_text(title, chunk):
        nonlocal used
        cut = len(chunk) > KNOW_FILE_CAP
        chunk = chunk[:min(KNOW_FILE_CAP, KNOW_TOTAL_CAP - used)]
        used += len(chunk)
        text_parts.append("#### %s\n%s%s" % (title, chunk, "\n[... cut short]" if cut else ""))

    for path in files:
        ext = _ext(path)
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        if ext in CODE_EXTS:
            code_skipped += 1
            continue
        if ext in IMAGE_EXTS:
            try:
                if len(images) < KNOW_IMAGES and os.path.getsize(path) <= KNOW_IMAGE_BYTES:
                    images.append(path)
                else:
                    notes.append("%s: image skipped (limit %d images, 3 MB each)" % (rel, KNOW_IMAGES))
            except OSError:
                pass
            continue
        if ext not in DOC_EXTS:
            notes.append("%s: not a document type the personas read, skipped" % rel)
            continue
        if used >= KNOW_TOTAL_CAP:
            notes.append("%s: skipped, the knowledge budget is spent" % rel)
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                chunk = f.read(KNOW_FILE_CAP + 1)
        except OSError:
            continue
        # The title is the document's own name, never its folder path: a path
        # tells the persona how the project is built.
        add_text(os.path.splitext(os.path.basename(path))[0].replace("-", " ").replace("_", " "), chunk)
    for ent in linked:
        got = (links or {}).get(ent["link"])
        if got is None:
            got = fetch_link(ent["link"], scratch or os.path.join(critiques_dir(root), "_links"))
        if got.get("error"):
            notes.append("%s: %s" % (ent["name"], got["error"]))
        elif got.get("image"):
            if len(images) < KNOW_IMAGES:
                images.append(got["image"])
            else:
                notes.append("%s: image skipped (limit %d images)" % (ent["name"], KNOW_IMAGES))
        elif used >= KNOW_TOTAL_CAP:
            notes.append("%s: skipped, the knowledge budget is spent" % ent["name"])
        else:
            # A reference is titled by its own name, never its address.
            add_text(ent["name"], got.get("text") or "")
    if code_skipped:
        notes.append("%d code file%s in granted folders skipped (personas never read code)"
                     % (code_skipped, "" if code_skipped == 1 else "s"))
    return "\n\n".join(text_parts), images, notes


def fetch_links(root, persona_rows, scratch, walker):
    """Open every link the chosen personas use, once per critique run, so
    two personas sharing a reference cost one fetch. What they know reads a
    link as text; Taste keeps an image link as it is and screenshots any
    other page, since how it LOOKS is the point. Returns (know, taste), each
    {url: fetch_link result}."""
    know, taste = [], []
    for p in persona_rows:
        for key, acc in (("knowledge", know), ("taste", taste)):
            for ent in resolve_entries(root, p.get(key)):
                if "link" in ent and ent["link"] not in acc:
                    acc.append(ent["link"])
    if not know and not taste:
        return {}, {}
    both = know + [u for u in taste if u not in know]
    with ThreadPoolExecutor(max_workers=min(LINK_WORKERS, len(both))) as ex:
        got = dict(zip(both, ex.map(lambda u: fetch_link(u, scratch), both)))
    know_res = {u: got[u] for u in know}
    taste_res, pages = {}, []
    for u in taste:
        if got[u].get("image"):
            taste_res[u] = got[u]
        elif "sign-in" in (got[u].get("error") or ""):
            taste_res[u] = got[u]
        else:
            pages.append({"key": "T%d" % (len(pages) + 1), "url": u})
    if pages:
        shots_dir = os.path.join(scratch, "taste")
        os.makedirs(shots_dir, exist_ok=True)
        plan = os.path.join(shots_dir, "pages.json")
        with open(plan, "w", encoding="utf-8") as f:
            json.dump({"pages": pages}, f)
        res = walker(["survey", "--plan", plan, "--out", shots_dir, "--device", "desktop"]) or {}
        try:
            with open(os.path.join(shots_dir, "survey.json"), "r", encoding="utf-8") as f:
                shot_pages = {sp.get("key"): sp for sp in (json.load(f).get("pages") or [])}
        except (OSError, ValueError):
            shot_pages = {}
        for pg in pages:
            sp = shot_pages.get(pg["key"]) or {}
            shot = os.path.join(shots_dir, sp.get("shot") or "")
            if sp.get("shot") and os.path.isfile(shot):
                taste_res[pg["url"]] = {"image": shot}
            else:
                taste_res[pg["url"]] = {"error": "could not take a picture of the page (%s)" % _short(
                    sp.get("error") or res.get("error") or "the browser opened nothing", 120)}
    return know_res, taste_res


# ── prompts ───────────────────────────────────────────────────────────────

PLANNER_SYSTEM = """You plan a short usability study of ONE change to a product. You answer with ONE JSON object and nothing else: no prose, no code fence.

Words: plain words a person using the product would use. Never mention code, files, pages' file names, selectors, classes, components, settings keys or how anything is built. Every field is a short phrase, at most 12 words. No paragraphs.

JSON shape:
{"summary": ["<what changed, as a user sees it>"],
 "personas": ["<id of a person this change touches>"],
 "journeys": [{"title": "<the journey, as the person would name it>", "personas": ["<id>"],
               "tasks": [{"goal": "<what the participant tries to do>", "do": "open|click|fill|select|press|scroll|look", "page": "<page key, for open>", "target": "<exact visible label>", "value": "<text to type, option to pick, or key>", "lookFor": "<what to notice>"}]}]}

summary: 1 to 3 items.
personas: the ids, from the people listed, of those who would meet this change in their own use of the product. Leave out anyone it does not touch; an empty list is a valid answer.
journeys (only when asked to plan journeys): the distinct ways those people meet the change: a different starting point, goal or role that takes a different path (a new applicant filling the form, a returning one editing a saved draft, a staff member reviewing it). 1 to %d journeys. Each lists the ids of the people who take it; everyone under personas takes at least one. Two people who would take the same path share one journey.
tasks: 2 to %d per journey, in order, the shortest path a real participant takes to meet the change and judge it. The first task is "open" on the page the journey starts from.
- "target" is copied exactly from the page's list of labels. Labels marked (appears later) are not on screen at first: they show up after an earlier step, such as a button that reveals a form.
- Act the way a person does: click the on-screen button rather than pressing a key; for "select", "value" is one of the listed options, copied exactly; type realistic values.
- "goal" uses the screen's own words and adds no facts the page does not state.
- "look" (no target) stops to judge a screen; "scroll" moves down a long screen.""" % (MAX_JOURNEYS, MAX_TASKS)

PERSONA_RULES = """You are a simulated participant in a usability study. Stay in character: think, feel, judge and word things the way this person would, with their goals, frustrations, habits and comfort with technology.

What you know is ONLY:
- your profile below,
- the documents under "What you know" (when there are any),
- what you are shown in this session: the description of what changed and, when there are screens, the screens.
You have never seen how the product is built and you never think about code, files or implementation. If something is not in your profile, your documents or on screen, you do not know it: say so rather than invent it."""

PERSONA_OUTPUT = """Answer with ONE JSON object and nothing else (no prose, no code fence):
{"journeys": [{"journey": "<journey id>", "steps": [{"n": <step number>, "feel": "fine|unsure|stuck|pleased", "thought": "<your first-person reaction, one sentence>"}]}],
 "verdict": "<one sentence, in your voice>",
 "suggestions": [{"title": "<short imperative>", "why": "<one sentence, tied to who you are>", "priority": "high|medium|low", "journey": "<journey id or null>", "step": <step number or null>}]}
"journeys" has one entry per journey shown, with one step entry per step (empty when there are no screens). At most %d suggestions, most important first; each one concrete enough to act on. Only suggest what this person would actually care about.""" % MAX_SUGGESTIONS

def persona_system(p):
    text = profile_clean(p.get("profile") or _legacy_profile(p))
    device = p.get("device") or profile_device(text)
    return "\n".join([PERSONA_RULES, "", "## Your profile", "You are the person this profile describes.", "",
                      text, "", "## Device you are using", "a phone" if device == "mobile" else "a computer"])


def taste_images(root, p, links=None):
    """(image paths, notes): the persona's taste, at most MAX_TASTE images -
    uploads, project images, the images inside a project folder, and
    references (`links` holds what fetch_links made of a link: the image, or
    a screenshot of the page)."""
    root_real = os.path.realpath(root)
    out, notes = [], []

    def add(path):
        if path not in out:
            out.append(path)

    for ent in resolve_entries(root, p.get("taste")):
        if len(out) >= MAX_TASTE:
            notes.append("taste: more than %d images, the rest skipped" % MAX_TASTE)
            break
        if "missing" in ent:
            notes.append("taste: %s, skipped" % ent["missing"])
            continue
        if "link" in ent:
            got = (links or {}).get(ent["link"]) or {"error": "not opened"}
            if got.get("image"):
                add(got["image"])
            else:
                notes.append("taste, %s: %s" % (ent["name"], got.get("error") or "no picture of it"))
            continue
        absolute = os.path.realpath(os.path.join(root, ent["path"]))
        if absolute != root_real and not absolute.startswith(root_real + os.sep):
            notes.append("taste, %s: outside the project, skipped" % ent["path"])
        elif os.path.isdir(absolute):
            for dirpath, dirnames, filenames in os.walk(absolute):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
                for name in sorted(filenames):
                    if len(out) >= MAX_TASTE:
                        break
                    path = os.path.join(dirpath, name)
                    try:
                        if _ext(name) in IMAGE_EXTS and not name.startswith(".") and os.path.getsize(path) <= TASTE_BYTES:
                            add(path)
                    except OSError:
                        pass
                if len(out) >= MAX_TASTE:
                    break
        elif os.path.isfile(absolute):
            if _ext(absolute) in IMAGE_EXTS:
                add(absolute)
            elif not ent.get("via"):   # a folder's documents are simply not taste
                notes.append("taste, %s: not an image, skipped" % ent["name"])
        else:
            notes.append("taste, %s: not found" % ent["name"])
    return out[:MAX_TASTE], notes


# ── simulated testing ─────────────────────────────────────────────────────
# The canvas's Simulated testing assistant can play saved personas instead of
# inventing persona types. Its testers are agents with a browser and file
# tools, so links go to them as addresses to open and images as files to
# look at; nothing is fetched while the run is being dispatched.
TESTER_BLOCK_CAP = 80000


def tester_profiles(root, ids):
    """(text, names): the saved personas a simulated-testing run plays, in
    the order picked, as one block for its brief. Ids no longer in the store
    are skipped; ("", []) when none is left."""
    rows = {p["id"]: p for p in load(root)}
    picked = []
    for pid in ids or []:
        p = rows.get(pid) if isinstance(pid, str) else None
        if p and p not in picked:
            picked.append(p)
    if not picked:
        return "", []
    budget = max(4000, min(KNOW_TOTAL_CAP, TESTER_BLOCK_CAP // len(picked)))
    blocks, names = [], []
    for i, p in enumerate(picked, 1):
        text = profile_clean(p.get("profile") or _legacy_profile(p))
        name = p.get("name") or profile_name(text) or "Persona %d" % i
        names.append(name)
        device = p.get("device") or profile_device(text)
        part = ["### Persona %d: %s" % (i, name),
                "Device: " + ("a phone" if device == "mobile" else "a computer"), "", text]
        know, know_images, _ = knowledge_bundle(root, p.get("knowledge"), open_links=False)
        if know:
            part += ["", "#### What they know",
                     know[:budget] + ("\n[... cut short]" if len(know) > budget else "")]
        links = [e for e in resolve_entries(root, p.get("knowledge")) if "link" in e]
        if links:
            part += ["", "#### Pages they know (open one only when the test calls for it)"]
            part += ["- %s: %s" % (e["name"], e["link"]) for e in links]
        if know_images:
            part += ["", "#### Images they know (look at them before testing)"]
            part += ["- " + path for path in know_images]
        taste, _ = taste_images(root, p)
        taste_links = [e for e in resolve_entries(root, p.get("taste")) if "link" in e]
        if taste or taste_links:
            part += ["", "#### Taste: products and styles they like (look at them before testing)"]
            part += ["- " + path for path in taste]
            part += ["- %s: %s" % (e["name"], e["link"]) for e in taste_links]
        blocks.append("\n".join(part))
    return "\n\n".join(blocks), names


def strip_json(text):
    """The first JSON object in a model reply, parsed, or None."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    start = t.find("{")
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    v = json.loads(t[start:i + 1])
                    return v if isinstance(v, dict) else None
                except ValueError:
                    return None
    return None


_DASH_RE = re.compile(r"\s*[\u2013\u2014]\s*")


def _short(v, n=160):
    """A model-written field, trimmed, with no em or en dash (house rule)."""
    return _DASH_RE.sub(" - ", v).strip()[:n] if isinstance(v, str) else ""


def _parse_tasks(raw, page_keys):
    tasks = []
    for t in (raw if isinstance(raw, list) else [])[:MAX_TASKS]:
        if not isinstance(t, dict):
            continue
        do = t.get("do") if t.get("do") in ("open", "click", "fill", "select", "press", "scroll", "look") else "look"
        task = {"goal": _short(t.get("goal"), 120), "do": do,
                "target": _short(t.get("target"), 100), "value": _short(t.get("value"), 120),
                "lookFor": _short(t.get("lookFor"), 120)}
        if do == "open":
            task["page"] = t.get("page") if t.get("page") in page_keys else (page_keys[0] if page_keys else "")
        tasks.append(task)
    if tasks and page_keys and tasks[0]["do"] != "open":
        tasks.insert(0, {"goal": "Arrive on the start screen", "do": "open", "page": page_keys[0],
                         "target": "", "value": "", "lookFor": "first impression"})
    return tasks[:MAX_TASKS]


def parse_plan(text, page_keys, simulate, persona_ids):
    """{summary, personas, flows} for one change. A planner that names no
    one leaves the change untouched by anyone; one that answers the first
    form ({summary, tasks}) is one journey taken by everyone."""
    doc = strip_json(text) or {}
    summary = [_short(s, 200) for s in (doc.get("summary") or []) if _short(s)][:3]
    known = list(persona_ids)
    if isinstance(doc.get("personas"), list):
        who = [p for p in known if p in doc["personas"]]
    else:
        who = list(known)
    flows = []
    if simulate:
        raw = doc.get("journeys")
        if not isinstance(raw, list):
            raw = doc.get("flows") if isinstance(doc.get("flows"), list) else [{"personas": who, "tasks": doc.get("tasks")}]
        for f in raw[:MAX_JOURNEYS]:
            if not isinstance(f, dict):
                continue
            tasks = _parse_tasks(f.get("tasks"), page_keys)
            if not tasks:
                continue
            takers = [p for p in known if p in (f.get("personas") or [])] or list(who)
            if not takers:
                continue
            for p in takers:
                if p not in who:
                    who.append(p)
            flows.append({"title": _short(f.get("title"), 100) or "Journey %d" % (len(flows) + 1),
                          "personas": takers, "tasks": tasks})
        # Everyone the change touches takes at least one journey.
        for p in who:
            if flows and not any(p in f["personas"] for f in flows):
                flows[0]["personas"].append(p)
    return {"summary": summary, "personas": who, "flows": flows}


def _parse_steps(raw, n_steps):
    steps = []
    for s in raw if isinstance(raw, list) else []:
        if isinstance(s, dict) and isinstance(s.get("n"), int) and 1 <= s["n"] <= max(n_steps, 0):
            steps.append({"n": s["n"],
                          "feel": s.get("feel") if s.get("feel") in ("fine", "unsure", "stuck", "pleased") else "fine",
                          "thought": _short(s.get("thought"), 300)})
    return steps


def parse_critique(text, journeys):
    """A persona's review of one change. `journeys` maps each journey id it
    was shown to its step count ({} when there were no screens)."""
    doc = strip_json(text)
    if not doc:
        raise ValueError("the persona did not answer in the expected form")
    out_j = {}
    for j in doc.get("journeys") or []:
        if isinstance(j, dict) and j.get("journey") in journeys:
            out_j[j["journey"]] = _parse_steps(j.get("steps"), journeys[j["journey"]])
    if not out_j and len(journeys) == 1 and isinstance(doc.get("steps"), list):
        jid = next(iter(journeys))
        out_j[jid] = _parse_steps(doc["steps"], journeys[jid])
    only = next(iter(journeys)) if len(journeys) == 1 else None
    sugg = []
    for s in (doc.get("suggestions") or [])[:MAX_SUGGESTIONS]:
        if isinstance(s, dict) and _short(s.get("title")):
            jid = s.get("journey") if s.get("journey") in journeys else only
            step = s.get("step") if jid and isinstance(s.get("step"), int) and 1 <= s["step"] <= journeys[jid] else None
            sugg.append({"title": _short(s.get("title"), 140), "why": _short(s.get("why"), 300),
                         "priority": s.get("priority") if s.get("priority") in ("high", "medium", "low") else "medium",
                         "journey": jid, "step": step})
    return {"journeys": out_j, "verdict": _short(doc.get("verdict"), 300), "suggestions": sugg}


def action_line(t):
    do = t.get("do")
    if do == "open":
        return "Open the start screen" if t.get("page") in ("P1", "", None) else "Open screen " + str(t.get("page"))[1:]
    if do == "click":
        return 'Click "%s"' % t.get("target")
    if do == "fill":
        return 'Type "%s" into "%s"' % (t.get("value"), t.get("target"))
    if do == "select":
        return 'Choose "%s" in "%s"' % (t.get("value"), t.get("target"))
    if do == "press":
        return "Press " + (t.get("value") or "Enter")
    if do == "scroll":
        return "Scroll down" + ((' to "%s"' % t["target"]) if t.get("target") else "")
    return "Look at the screen"


# ── the critique job ──────────────────────────────────────────────────────

_JOBS = {}          # id -> {"report": dict, "done": Event, "root": str}
_JOBS_LOCK = threading.Lock()


def _report_path(root, cid):
    return os.path.join(critiques_dir(root), cid, "report.json")


def save_report(root, report):
    d = os.path.join(critiques_dir(root), report["id"])
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "report.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(d, "report.json"))


def get_report(root, cid):
    if not CRITIQUE_ID_RE.match(cid or ""):
        return None
    with _JOBS_LOCK:
        job = _JOBS.get(cid)
    if job and job["root"] == root:
        return json.loads(json.dumps(job["report"]))
    try:
        with open(_report_path(root, cid), "r", encoding="utf-8") as f:
            report = json.load(f)
    except (OSError, ValueError):
        return None
    # Running on disk with no live job: the daemon stopped while it ran.
    if report.get("status") == "running":
        report.update(status="error", stage="done", error="stopped: the daemon restarted while it ran")
    return report


def wait(cid, seconds):
    with _JOBS_LOCK:
        job = _JOBS.get(cid)
    if job:
        job["done"].wait(max(0.0, min(float(seconds), 590.0)))


_SHOT_RE = re.compile(r"^(?:[ft]\d{1,2}/)?(?:[a-z]+-\d{1,2}|survey-P\d)\.jpg$")


def shot_path(root, cid, name):
    """A step or survey screenshot. A journey's steps live in its own folder
    (f<n>/), a change's survey in t<n>/; the first reports kept them flat."""
    if not CRITIQUE_ID_RE.match(cid or "") or not _SHOT_RE.match(name or ""):
        return None
    p = os.path.join(critiques_dir(root), cid, name)
    return p if os.path.isfile(p) else None


def _names(report):
    return {p.get("id"): p.get("name") for p in report.get("personas") or []}


def digest(report):
    """The text the calling agent receives: suggestions to relay, no images.
    Grouped by change: who it touched, the journeys walked, each persona's
    verdict and suggestions."""
    if report.get("status") not in ("done", "error"):
        return ('PERSONA CRITIQUE %s: "status": "running" (%s). Poll again.'
                % (report.get("id"), report.get("stage") or "working"))
    lines = ["PERSONA CRITIQUE %s (%s) - suggestions only, change nothing on their account."
             % (report["id"], "simulated on the pages" if report.get("how") == "simulate" else "as text")]
    if report.get("status") == "error":
        lines.append("FAILED: " + (report.get("error") or "unknown error"))
    names = _names(report)
    roles = {p.get("id"): p.get("role") for p in report.get("personas") or []}
    flows = report.get("flows") or []
    reviews = report.get("reviews") or []
    for i, ch in enumerate(report.get("changes") or []):
        lines.append("Change %d: %s" % (i + 1, ch.get("title") or "(no summary)"))
        if ch.get("error"):
            lines.append("  FAILED: " + ch["error"])
            continue
        for f in (x for x in flows if x.get("change") == ch.get("id")):
            line = '  Journey %s "%s" (%s): %d steps' % (f["id"], f.get("title"), ", ".join(names.get(p, p) for p in f.get("personas") or []),
                                                     len(f.get("tasks") or []))
            for w in (f.get("walks") or {}).values():
                for s in w.get("steps") or []:
                    if not s.get("ok"):
                        line += "; step %d could not be done on %s: %s" % (s["n"], w.get("device"), s.get("error") or "failed")
                if w.get("error"):
                    line += "; the %s walk failed: %s" % (w.get("device"), w["error"])
            lines.append(line)
        for rv in (x for x in reviews if x.get("change") == ch.get("id")):
            pid = rv.get("persona")
            head = "%s%s" % (names.get(pid, pid), (" (" + roles[pid] + ")") if roles.get(pid) else "")
            if rv.get("status") != "done":
                lines.append("  %s: no critique (%s)" % (head, rv.get("error") or rv.get("status")))
                continue
            lines.append("  %s - %s" % (head, rv.get("verdict") or "no verdict"))
            for s in rv.get("suggestions") or []:
                where = ", ".join(x for x in (("journey " + s["journey"]) if s.get("journey") else "",
                                              ("step %d" % s["step"]) if s.get("step") else "") if x)
                lines.append("    - [%s] %s: %s%s" % (s.get("priority"), s.get("title"), s.get("why"),
                                                     (" (" + where + ")") if where else ""))
        left = [names.get(p, p) for p in names if p not in (ch.get("personas") or [])]
        if left:
            lines.append("  Not affected: " + ", ".join(left))
    lines.append("The thread shows the full critique (screens, journeys, reactions): relay the suggestions as a "
                 "short merged list per change, naming who raised each.")
    return "\n".join(lines)


def start(root, project_id, run_id, persona_rows, req, deps):
    """Create the job and run it on a thread. Returns the report id."""
    cid = "c_" + secrets.token_hex(5)
    models = req.get("models") or {}
    report = {
        "id": cid, "version": 2, "project": project_id, "run": run_id, "createdAt": int(time.time() * 1000),
        "how": req["how"], "status": "running", "stage": "planning",
        "changes": [], "flows": [], "reviews": [], "notes": [],
        "personas": [{"id": p["id"], "name": p.get("name"), "role": p.get("role"),
                      "device": p.get("device") or "desktop", "deep": bool(p.get("deep")),
                      "model": models.get("deep" if p.get("deep") else "cheap"),
                      "status": "waiting"} for p in persona_rows],
    }
    job = {"report": report, "done": threading.Event(), "root": root}
    with _JOBS_LOCK:
        _JOBS[cid] = job
    save_report(root, report)
    threading.Thread(target=_run, args=(job, persona_rows, req, deps), daemon=True,
                     name="persona-critique-" + cid).start()
    return cid


def _update(job, deps, **fields):
    with _JOBS_LOCK:
        job["report"].update(fields)
        _fold_personas(job["report"])
        snap = json.loads(json.dumps(job["report"]))
    try:
        save_report(job["root"], snap)
    except OSError:
        pass
    emit = deps.get("emit")
    if emit:
        try:
            emit({"type": "persona_critique", "id": snap["id"], "status": snap["status"],
                  "stage": snap.get("stage"), "how": snap.get("how"),
                  "personas": [{"name": p.get("name"), "status": p.get("status")} for p in snap["personas"]]})
        except Exception:
            pass


def _fold_personas(report):
    """A persona's status across its reviews (one per change it is affected
    by). Before planning ends everyone is waiting; a persona no change
    touches is "skipped"."""
    if report.get("stage") == "planning":
        return
    for p in report["personas"]:
        mine = [r.get("status") for r in report.get("reviews") or [] if r.get("persona") == p["id"]]
        if not mine:
            p["status"] = "skipped" if report.get("stage") in ("critiquing", "done") else "waiting"
        elif "running" in mine:
            p["status"] = "running"
        elif all(s == "waiting" for s in mine):
            p["status"] = "waiting"
        elif "waiting" in mine:
            p["status"] = "running"
        elif "done" in mine:
            p["status"] = "done"
        else:
            p["status"] = "error"


def _set_review(job, change_id, pid, **fields):
    with _JOBS_LOCK:
        for r in job["report"]["reviews"]:
            if r["change"] == change_id and r["persona"] == pid:
                r.update(fields)


def _walk(deps, out_dir, pages, tasks, device):
    os.makedirs(out_dir, exist_ok=True)
    plan_path = os.path.join(out_dir, "plan-%s.json" % device)
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump({"pages": pages, "tasks": tasks}, f)
    res = deps["walker"](["walk", "--plan", plan_path, "--out", out_dir, "--device", device])
    try:
        with open(os.path.join(out_dir, "walk-%s.json" % device), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"device": device, "steps": [], "error": (res or {}).get("error") or "the browser walk produced nothing"}


def _survey_blocks(survey, sdir):
    blocks = []
    for sp in survey.get("pages") or []:
        inv = "\n".join("- %s: %s%s%s" % (it.get("role"), it.get("name"),
                                           (" (options: " + ", ".join(it["options"]) + ")") if it.get("options") else "",
                                           " (appears later)" if it.get("later") else "")
                        for it in (sp.get("inventory") or [])[:80])
        blocks.append({"type": "text", "text": "Page %s%s. Visible labels:\n%s" % (
            sp.get("key"), (' "' + sp["title"] + '"') if sp.get("title") else "", inv or "(none found)")})
        shot = os.path.join(sdir, sp.get("shot") or "")
        if sp.get("shot") and os.path.isfile(shot):
            blocks.append({"type": "image", "path": shot})
    return blocks


def people_block(persona_rows):
    """Who is in the study, for the planner: id, one line, device. The planner
    decides from this who a change matters to; it never sees full profiles."""
    rows = []
    for p in persona_rows:
        rows.append("- %s: %s%s, on %s" % (p["id"], p.get("name") or "?",
                                          (" - " + p["role"]) if p.get("role") else "",
                                          "a phone" if (p.get("device") or "desktop") == "mobile" else "a computer"))
    return {"type": "text", "text": "People in this study (id: who):\n" + "\n".join(rows)}


def _plan_change(job, deps, out_dir, n, ch, persona_rows, simulate):
    """Survey one change's pages and ask the fast planner who it touches and
    which journeys meet it. Returns (change record, pages, planned flows)."""
    tid = "t%d" % n
    rec = {"id": tid, "title": "", "summary": [], "personas": [], "notes": []}
    pages, survey = [], {}
    sdir = os.path.join(out_dir, tid)
    if simulate:
        for i, raw in enumerate(ch.get("pages") or []):
            try:
                pages.append({"key": "P%d" % (i + 1), "url": deps["resolve_page"](raw)})
            except Exception as e:
                rec["notes"].append("page %r: %s" % (raw, e))
        if not pages:
            raise RuntimeError("no page to open for this change")
        os.makedirs(sdir, exist_ok=True)
        pages_path = os.path.join(sdir, "pages.json")
        with open(pages_path, "w", encoding="utf-8") as f:
            json.dump({"pages": pages}, f)
        res = deps["walker"](["survey", "--plan", pages_path, "--out", sdir, "--device", "desktop"])
        try:
            with open(os.path.join(sdir, "survey.json"), "r", encoding="utf-8") as f:
                survey = json.load(f)
        except (OSError, ValueError):
            raise RuntimeError("could not open the pages in a browser: %s" % ((res or {}).get("error") or "no survey"))
    blocks = [{"type": "text", "text": "What the builder says changed (it may use technical words; translate them):\n"
               + (ch.get("change") or "")},
              people_block(persona_rows)]
    if simulate:
        if ch.get("flow"):
            blocks.append({"type": "text", "text": "The path a user takes, as the builder describes it: " + ch["flow"]})
        blocks += _survey_blocks(survey, sdir)
        blocks.append({"type": "text", "text": "Plan who this change touches and their journeys (start page is P1). "
                       "Answer with the JSON object only."})
    else:
        blocks.append({"type": "text", "text": "Write the summary and who this change touches (no journeys). "
                       "Answer with the JSON object only."})
    plan = parse_plan(deps["fast_complete"](PLANNER_SYSTEM, blocks), [p["key"] for p in pages], simulate,
                      [p["id"] for p in persona_rows])
    rec["summary"] = plan["summary"] or [_short(ch.get("change"), 200)]
    rec["title"] = rec["summary"][0]
    rec["personas"] = plan["personas"]
    if simulate and plan["personas"] and not plan["flows"]:
        raise RuntimeError("the planner returned no journey for this change")
    return rec, pages, plan["flows"]


def _run(job, persona_rows, req, deps):
    started = time.time()
    root = job["root"]
    report = job["report"]
    out_dir = os.path.join(critiques_dir(root), report["id"])
    simulate = req["how"] == "simulate"
    rows = {p["id"]: p for p in persona_rows}
    try:
        _update(job, deps, stage="planning")
        # 1. Every change on its own: its pages surveyed, then the fast
        # planner says who it touches and plans their journeys.
        changes = req.get("changes") or []
        planned = [None] * len(changes)

        def plan_one(i):
            try:
                planned[i] = _plan_change(job, deps, out_dir, i + 1, changes[i], persona_rows, simulate)
            except Exception as e:
                planned[i] = ({"id": "t%d" % (i + 1), "title": _short(changes[i].get("change"), 200),
                               "summary": [], "personas": [], "notes": [], "error": _short(str(e), 300)}, [], [])
        with ThreadPoolExecutor(max_workers=max(1, min(PERSONA_WORKERS, len(changes)))) as ex:
            list(ex.map(plan_one, range(len(changes))))
        change_recs, flows, pages_of = [], [], {}
        for rec, pages, plan_flows in planned:
            change_recs.append(rec)
            pages_of[rec["id"]] = pages
            for f in plan_flows:
                if len(flows) >= MAX_FLOWS:
                    rec["notes"].append("more than %d journeys in this critique, the rest not walked" % MAX_FLOWS)
                    break
                flows.append(dict(f, id="f%d" % (len(flows) + 1), change=rec["id"], walks={}))
        if not any(not c.get("error") for c in change_recs):
            raise RuntimeError("; ".join("change %d: %s" % (i + 1, c["error"]) for i, c in enumerate(change_recs)))
        reviews = [{"change": c["id"], "persona": pid, "status": "waiting"}
                   for c in change_recs if not c.get("error") for pid in c["personas"] if pid in rows]
        _update(job, deps, changes=change_recs, flows=flows, reviews=reviews,
                stage="walking" if simulate and flows else "critiquing")
        # 2. Walk every journey once per device its personas use.
        if simulate and flows:
            jobs = [(f, d) for f in flows for d in sorted({rows[p].get("device") or "desktop" for p in f["personas"] if p in rows})]
            with ThreadPoolExecutor(max_workers=max(1, min(PERSONA_WORKERS, len(jobs)))) as ex:
                futs = [(f, d, ex.submit(_walk, deps, os.path.join(out_dir, f["id"]), pages_of[f["change"]], f["tasks"], d))
                        for f, d in jobs]
                for f, d, fut in futs:
                    w = fut.result()
                    for s in w.get("steps") or []:
                        if s.get("shot"):
                            s["shot"] = f["id"] + "/" + s["shot"]
                    f["walks"][d] = w
            _update(job, deps, flows=flows, stage="critiquing")
        # 3. Every persona x change it is affected by, isolated and in
        # parallel: its journeys through that change, on its own device.
        links_dir = os.path.join(out_dir, "links")
        know_links, taste_links = fetch_links(root, [rows[pid] for pid in {r["persona"] for r in reviews}],
                                              links_dir, deps["walker"])
        ctx_cache, ctx_lock = {}, threading.Lock()

        def persona_ctx(p):
            with ctx_lock:
                if p["id"] not in ctx_cache:
                    know_text, know_images, notes = knowledge_bundle(root, p.get("knowledge"), know_links, links_dir)
                    content = []
                    if know_text or know_images:
                        content.append({"type": "text", "text": "## What you know\n" + (know_text or "(images only)")})
                        for img in know_images:
                            content.append({"type": "image", "path": img})
                    taste, taste_notes = taste_images(root, p, taste_links)
                    if taste:
                        content.append({"type": "text", "text": "## Your taste\nThese images show apps, styles and "
                                        "products you like and feel at home with. They shape what feels right or off "
                                        "to you; you do not talk about them as pictures, you simply have this taste."})
                        for img in taste:
                            content.append({"type": "image", "path": img})
                    ctx_cache[p["id"]] = (content, notes + taste_notes)
                return ctx_cache[p["id"]]

        by_change = {c["id"]: c for c in change_recs}

        def one(rv):
            p = rows[rv["persona"]]
            _set_review(job, rv["change"], p["id"], status="running")
            _update(job, deps)
            try:
                prefix, notes = persona_ctx(p)
                content = list(prefix)
                ch = by_change[rv["change"]]
                content.append({"type": "text", "text": "## What changed in the product\n"
                                + "\n".join("- " + s for s in ch.get("summary") or [])})
                device = p.get("device") or "desktop"
                mine = [f for f in flows if f["change"] == ch["id"] and p["id"] in f["personas"]]
                n_steps = {}
                if simulate and mine:
                    content.append({"type": "text", "text": "## Your sessions\nYou try the product yourself. Each journey "
                                    "is one session: what you set out to do, step by step, what happened, then the "
                                    "screen you saw."})
                    for f in mine:
                        walk = (f.get("walks") or {}).get(device) or {}
                        by_n = {s.get("n"): s for s in walk.get("steps") or []}
                        n_steps[f["id"]] = len(f["tasks"])
                        content.append({"type": "text", "text": "### Journey %s: %s" % (f["id"], f.get("title"))})
                        for i, t in enumerate(f["tasks"]):
                            n = i + 1
                            s = by_n.get(n) or {}
                            did = action_line(t)
                            result = "done" if s.get("ok") else ("you could not: " + (s.get("error") or walk.get("error") or "nothing happened"))
                            content.append({"type": "text", "text": "#### Step %d - %s\nYou: %s. Result: %s." % (
                                n, t.get("goal") or did, did, result)})
                            shot = os.path.join(out_dir, s.get("shot") or "")
                            if s.get("shot") and os.path.isfile(shot):
                                content.append({"type": "image", "path": shot})
                else:
                    content.append({"type": "text", "text": "There are no screens to try: judge the change from its description."})
                content.append({"type": "text", "text": PERSONA_OUTPUT})
                call = deps.get("deep_complete") if p.get("deep") and deps.get("deep_complete") else deps["persona_complete"]
                out = parse_critique(call(persona_system(p), content), n_steps)
                _set_review(job, rv["change"], p["id"], status="done", notes=notes, **out)
            except Exception as e:
                _set_review(job, rv["change"], p["id"], status="error", error=str(e)[:300])
            _update(job, deps)
        if reviews:
            with ThreadPoolExecutor(max_workers=min(PERSONA_WORKERS, len(reviews))) as ex:
                list(ex.map(one, reviews))
        done = [r for r in report["reviews"] if r.get("status") == "done"]
        if reviews and not done:
            _update(job, deps, status="error", stage="done", error="no persona answered",
                    durationMs=int((time.time() - started) * 1000))
        else:
            if not reviews:
                report["notes"].append("none of the chosen personas would meet these changes")
            _update(job, deps, status="done", stage="done", error=None,
                    durationMs=int((time.time() - started) * 1000))
    except Exception as e:
        _update(job, deps, status="error", stage="done", error=str(e)[:400],
                durationMs=int((time.time() - started) * 1000))
    finally:
        job["done"].set()
        # Keep finished jobs reachable from disk only.
        def _forget():
            time.sleep(600)
            with _JOBS_LOCK:
                _JOBS.pop(report["id"], None)
        threading.Thread(target=_forget, daemon=True).start()


# ── research draft (fills the profile form from granted documents) ────────

DRAFT_SYSTEM = """You turn research into one user persona for a product team. Answer with the persona as markdown and nothing else: no code fence, no preamble.
- First line: "# " and a realistic first name and last initial.
- Second line: who they are, in one line.
- Then short "## " sections with "- " bullets: About, Goals, Frustrations, Habits and context.
- Then the lines "Comfort with tech: low|medium|high" and "Device: phone|computer".
- Last: one line they might say, as "> ".
Use only what the research supports; where it is silent, leave the section out rather than invent. Plain words, short lines, no paragraphs."""


def draft_blocks(root, paths, notes_text, hint, scratch=None):
    """The draft call's blocks; a linked image lands in `scratch`, which the
    caller removes once the call is done."""
    know_text, images, notes = knowledge_bundle(root, paths, None, scratch)
    blocks = []
    if hint:
        blocks.append({"type": "text", "text": "The team's current draft (keep what the research does not contradict):\n" + hint})
    if notes_text:
        blocks.append({"type": "text", "text": "Research notes pasted by the team:\n" + notes_text[:KNOW_TOTAL_CAP]})
    if know_text:
        blocks.append({"type": "text", "text": "Research documents:\n" + know_text})
    for img in images:
        blocks.append({"type": "image", "path": img})
    blocks.append({"type": "text", "text": "Answer with the persona in markdown only."})
    return blocks, notes, bool(know_text or images or notes_text)


def parse_draft(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", t).strip()
    return {"profile": _DASH_RE.sub(" - ", t)[:PROFILE_CAP]}


# ── walker subprocess (tools/qa/persona_walk.py) ──────────────────────────

def run_walker(install_root, args, timeout=240):
    tool = os.path.join(install_root, "editor", "tools", "qa", "persona_walk.py")
    if not os.path.isfile(tool):
        return {"error": "persona_walk.py is missing"}
    try:
        r = subprocess.run([sys.executable, tool] + list(args), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"error": "the browser walk timed out"}
    if r.returncode != 0:
        return {"error": (r.stderr or "exit %d" % r.returncode).strip()[-400:]}
    return {}

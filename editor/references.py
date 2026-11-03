"""Project references - the sources of truth a project's agents read first.

The user lists, per project, the documents that are authoritative for the
work. A link can point to a data dictionary, a spec or a design file.
A project path can point to a file or a whole folder. References are
edited from the References tab of the Preview file panel and stored in
<project>/references.json, which syncs with the project like personas.json.

Two ways they reach an agent:

  1. STANDING - every chat thread is told the current list (serve.py
     _refs_send): with its first message, again whenever the list changes,
     and with every Plan or Triage message, the two modes that lean on
     history hardest. The block makes the agent open a reference FRESH
     instead of trusting memory, an earlier thread or an older copy, which is
     the stale-information failure this exists to stop.
  2. NAMED - `>>name` in the composer drops a chip, and the client spells out
     name -> location for that one message (app.js composeWithAttachments).

Folders: the user groups references into folders and subfolders and drags
them into order (the panel's tree). The file keeps the records flat under
"references" (in display order, so an older reader still sees a sensible
list) and the shape under "tree": a list whose items are a reference id or
{"id": "f_..", "name": .., "items": [..]}. The agent reads the list in that
order, indented by folder.

Nothing here fetches a link. Opening it is the agent's job, with whatever tool
can (and saying so when it cannot), so a reference is always read as it is
today rather than as it was when someone last copied it.
"""
from __future__ import annotations  # keep annotations 3.9-safe (daemon runs system py)

import hashlib
import json
import os
import re
import secrets
import threading
import time

_LOCK = threading.Lock()

ID_RE = re.compile(r"^r_[a-z0-9]{4,24}$")
FOLDER_ID_RE = re.compile(r"^f_[a-z0-9]{4,24}$")
STORE_NAME = "references.json"
MAX_REFS = 40
MAX_FOLDERS = 40
MAX_DEPTH = 4          # folder > subfolder > ... levels
FOLDER_NAME_CAP = 60
_STORED = ("id", "name", "location", "note", "createdAt", "updatedAt")
NAME_CAP = 80
LOCATION_CAP = 2000
NOTE_CAP = 600

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)
# "files.example.com/folders/x" typed without a scheme. A bare file name
# ("data.csv") also looks like a host, so only a host FOLLOWED by a path, or
# one starting www., counts - and only when no such path exists in the project.
_HOSTISH_RE = re.compile(r"^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(:\d+)?(/|$)", re.I)


def store_path(root):
    return os.path.join(root, STORE_NAME)


def _read(root):
    """(records, tree) as stored, the tree cleaned against the records."""
    try:
        with open(store_path(root), "r", encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return [], []
    rows = doc.get("references") if isinstance(doc, dict) else None
    rows = [r for r in (rows or []) if isinstance(r, dict) and ID_RE.match(str(r.get("id") or ""))
            and isinstance(r.get("name"), str) and isinstance(r.get("location"), str)]
    return rows, clean_tree(doc.get("tree") if isinstance(doc, dict) else None, [r["id"] for r in rows])


def clean_tree(raw, ref_ids):
    """The tree with every reference exactly once: unknown ids, repeats and
    malformed folders dropped, folders past MAX_DEPTH or MAX_FOLDERS
    dissolved into their parent, references the tree does not place
    appended at the top level (a reference added by an older client)."""
    known = set(ref_ids)
    seen, fseen = set(), set()

    def walk(items, depth):
        out = []
        for it in items if isinstance(items, list) else []:
            if isinstance(it, str):
                if it in known and it not in seen:
                    seen.add(it)
                    out.append(it)
            elif isinstance(it, dict):
                fid = it.get("id")
                name = it.get("name")
                name = re.sub(r"\s+", " ", name).strip()[:FOLDER_NAME_CAP] if isinstance(name, str) else ""
                kids = walk(it.get("items"), depth + 1)
                if (isinstance(fid, str) and FOLDER_ID_RE.match(fid) and fid not in fseen and name
                        and depth < MAX_DEPTH and len(fseen) < MAX_FOLDERS):
                    fseen.add(fid)
                    out.append({"id": fid, "name": name, "items": kids})
                else:
                    out.extend(kids)
        return out

    tree = walk(raw, 0)
    tree.extend(i for i in ref_ids if i not in seen)
    return tree


def _walk(tree, path=()):
    """(reference id, folder path) in display order; path = ({id, name}, ..)."""
    for it in tree:
        if isinstance(it, str):
            yield it, path
        else:
            yield from _walk(it["items"], path + ({"id": it["id"], "name": it["name"]},))


def _ordered(rows, tree):
    by_id = {r["id"]: r for r in rows}
    return [dict(by_id[rid], folder=(path[-1]["id"] if path else ""), path=list(path))
            for rid, path in _walk(tree) if rid in by_id]


def load(root):
    """The references in display order, each with `folder` (the id of the
    folder it sits in, "" at the top level) and `path` (its folders, outermost
    first, as {id, name})."""
    rows, tree = _read(root)
    return _ordered(rows, tree)


def load_tree(root):
    return _read(root)[1]


def _write(root, rows, tree):
    tree = clean_tree(tree, [r["id"] for r in rows])
    by_id = {r["id"]: r for r in rows}
    flat = [{k: by_id[rid][k] for k in _STORED if k in by_id[rid]} for rid, _p in _walk(tree)]
    path = store_path(root)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 2, "references": flat, "tree": tree}, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def _find_folder(tree, fid):
    for it in tree:
        if isinstance(it, dict):
            if it["id"] == fid:
                return it
            hit = _find_folder(it["items"], fid)
            if hit is not None:
                return hit
    return None


def _drop(tree, rid):
    """The tree without reference `rid`, wherever it sits."""
    out = []
    for it in tree:
        if isinstance(it, str):
            if it != rid:
                out.append(it)
        else:
            out.append(dict(it, items=_drop(it["items"], rid)))
    return out


def _clean_rel(p):
    """A project-relative path, or None when it escapes the project."""
    p = p.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    if not p or p == ".." or p.startswith("../") or "/../" in p or p.endswith("/.."):
        return None
    return p.rstrip("/") or None


def classify(root, location):
    """("link", url) or ("path", project-relative path). Raises ValueError."""
    loc = (location or "").strip()
    if not loc:
        raise ValueError("a reference needs a link or a project path")
    if len(loc) > LOCATION_CAP:
        raise ValueError("that location is too long")
    if _SCHEME_RE.match(loc):
        if not re.match(r"^https?://", loc, re.I):
            raise ValueError("links must start with http:// or https://")
        if re.search(r"\s", loc):
            raise ValueError("a link cannot contain spaces")
        return "link", loc
    rel = _clean_rel(loc)
    if root and os.path.isabs(loc):
        # An absolute path that points inside the project becomes relative;
        # anything outside it is not part of the project, so it is refused.
        try:
            rp = os.path.relpath(os.path.realpath(loc), os.path.realpath(root))
        except ValueError:
            rp = ".."
        if rp == ".." or rp.startswith(".." + os.sep):
            raise ValueError("only paths inside the project can be references; share anything else as a link")
        rel = _clean_rel(rp.replace(os.sep, "/"))
    if rel and root and os.path.exists(os.path.join(root, rel)):
        return "path", rel
    if _HOSTISH_RE.match(loc) and ("/" in loc or loc.lower().startswith("www.")) and not re.search(r"\s", loc):
        return "link", "https://" + loc
    if not rel:
        raise ValueError("that path is outside the project")
    return "path", rel


def normalize(root, raw, prev=None):
    """A reference record from the panel's form, validated. Raises ValueError."""
    if not isinstance(raw, dict):
        raise ValueError("reference must be an object")
    name = raw.get("name")
    name = re.sub(r"\s+", " ", name).strip()[:NAME_CAP] if isinstance(name, str) else ""
    if not name:
        raise ValueError("a reference needs a name")
    _, location = classify(root, raw.get("location") if isinstance(raw.get("location"), str) else "")
    note = raw.get("note")
    note = note.strip()[:NOTE_CAP] if isinstance(note, str) else ""
    rid = raw.get("id")
    now = int(time.time() * 1000)
    return {
        "id": rid if isinstance(rid, str) and ID_RE.match(rid) else "r_" + secrets.token_hex(4),
        "name": name,
        "location": location,
        "note": note,
        "createdAt": (prev or {}).get("createdAt") or now,
        "updatedAt": now,
    }


def upsert(root, raw, folder=None):
    """Add or edit one reference. `folder` (a folder id, "" for the top
    level) files it there, at the end; None leaves an edited one where it is
    and puts a new one at the end of the top level."""
    with _LOCK:
        rows, tree = _read(root)
        prev = next((r for r in rows if r.get("id") == (raw or {}).get("id")), None)
        rec = normalize(root, raw, prev)
        clash = next((r for r in rows if r["id"] != rec["id"] and r["name"].lower() == rec["name"].lower()), None)
        if clash:
            raise ValueError('another reference is already called "%s"' % clash["name"])
        if prev:
            rows = [rec if r.get("id") == rec["id"] else r for r in rows]
        else:
            if len(rows) >= MAX_REFS:
                raise ValueError("at most %d references per project" % MAX_REFS)
            rows.append(rec)
        if isinstance(folder, str) and (folder == "" or FOLDER_ID_RE.match(folder)):
            here = next((p[-1]["id"] if p else "" for i, p in _walk(tree) if i == rec["id"]), None)
            dest = _find_folder(tree, folder) if folder else None
            if folder != here and (folder == "" or dest is not None):
                tree = _drop(tree, rec["id"])
                (_find_folder(tree, folder)["items"] if folder else tree).append(rec["id"])
        _write(root, rows, tree)
        return rec, load(root)


def delete(root, rid):
    with _LOCK:
        rows, tree = _read(root)
        rows = [r for r in rows if r.get("id") != rid]
        _write(root, rows, _drop(tree, rid))
        return load(root)


def arrange(root, tree):
    """Replace the folders and the order with the panel's tree (a drag, a new,
    renamed or removed folder). Records are untouched; a reference the tree
    leaves out (added meanwhile elsewhere) stays, at the end of the top level."""
    if not isinstance(tree, list):
        raise ValueError("tree must be a list")
    with _LOCK:
        rows, _old = _read(root)
        _write(root, rows, tree)
        return load(root)


def kind_of(root, location):
    """link | file | folder | missing - computed, never stored: a folder the
    user names before creating it is still a valid reference."""
    if re.match(r"^https?://", location or "", re.I):
        return "link"
    full = os.path.join(root, location)
    if os.path.isdir(full):
        return "folder"
    if os.path.isfile(full):
        return "file"
    return "missing"


def listing(root, rows=None):
    """The panel's view: every record, in order, plus its computed kind."""
    return [dict(r, kind=kind_of(root, r["location"])) for r in (load(root) if rows is None else rows)]


def digest(rows, browser="off") -> str:
    """Changes whenever what an agent is told changes (name, place, note,
    order, which browser opens sign-in links, and the rules that ride with
    the list) - the per-thread "already told" stamp compares this, so a
    rules change reaches every thread once, on its next message."""
    if not rows:
        return ""
    raw = json.dumps([[r.get("name"), r.get("location"), r.get("note") or ""]
                      + ([[p["name"] for p in r["path"]]] if r.get("path") else []) for r in rows],
                     ensure_ascii=False)
    if browser and browser != "off":
        raw += "|" + browser
    raw += "|" + _RULES + _SIGNED_IN + _NO_BROWSER
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def _line(root, r):
    kind = kind_of(root, r["location"]) if root else ("link" if r["location"].startswith("http") else "file")
    where = r["location"] + {"folder": " (project folder)", "file": " (project file)",
                             "missing": " (project path, NOT FOUND right now)"}.get(kind, "")
    return "- %s: %s%s" % (r["name"], where, (" - source of truth for: " + r["note"]) if r.get("note") else "")


def _lines(root, rows):
    """The list as an agent reads it, indented under its folders (rows are in
    display order, so a folder's references arrive together). Empty folders
    say nothing and are left out."""
    out, open_ = [], []
    for r in rows:
        path = r.get("path") or []
        ids = [p["id"] for p in path]
        k = 0
        while k < len(open_) and k < len(ids) and open_[k] == ids[k]:
            k += 1
        open_ = open_[:k]
        for p in path[k:]:
            out.append("  " * len(open_) + "- " + p["name"] + " (folder):")
            open_.append(p["id"])
        out.append("  " * len(open_) + _line(root, r))
    return "\n".join(out)


def text_listing(root, rows=None):
    """GET /__references?format=text - the list as an agent reads it."""
    rows = load(root) if rows is None else rows
    if not rows:
        return "This project has no references set."
    return "Project references (sources of truth, most important first):\n" + _lines(root, rows)


# The rules ride WITH the list so a thread that only ever saw the block (an
# old preamble, a codex runtime) still knows what to do with it.
_RULES = (
    "How to use them: when what you are working on touches what a reference covers, open that reference FIRST, "
    "before you read anything else about it (project files, version history, earlier conversations), and open it "
    "fresh (fetch a link, read the project file or folder now), never from memory or an older copy in the "
    "project. Where a reference disagrees with an earlier decision, "
    "an older file or your own assumption, the reference wins; when the disagreement looks deliberate (the user "
    "decided otherwise later), name both sides and ask instead of picking. Never say a reference is unreadable, needs "
    "a sign-in or could not be opened unless you tried to open it in this turn the way the rules below say, and then "
    "say what came back (the error, or the sign-in page it showed): the address alone proves nothing, because the "
    "user may have signed the browser in. A link you truly cannot open: say so and ask the user for access or an "
    "export, and never fall back to a stale copy without saying so (Google Docs and Sheets shared by link often open "
    "at .../export?format=txt or .../export?format=csv). "
    "Say which reference you used, and name the references a subagent or a QA check needs in its brief. "
    "The current list, any time: curl -s \"$TH_DAEMON_URL/__references?project=$TH_PROJECT_ID&format=text\""
)


# Links behind a sign-in, per agent-browser mode (agent_browser.py). The
# signed-in browser carries the user's own logins, so it is for reading
# references and nothing else.
_SIGNED_IN = (
    "Links behind a sign-in: open them with the `mcp__reference_browser__*` tools, which drive %s. Links on "
    "sharepoint.com, onedrive, office.com or Teams always stop WebFetch at a sign-in, so open those in that browser "
    "straight away; for other links try WebFetch first and switch to that browser when it lands on a sign-in page. "
    "SharePoint and OneDrive viewer pages (Excel, Word, PowerPoint) show those tools no content, so read the file "
    "itself, or a folder's file list, by following $TH_PROTOCOL_ROOT/docs/agents/signed-in-references.md. That "
    "browser acts with the user's own logins, so: open only the project's references and links inside them; only "
    "read (navigate, read the page text, take a snapshot, run a read-only script, save a reference's own file to read "
    "it; for a Google Doc or Sheet, reading its .../export?format=txt or csv from the page is quickest); never type "
    "into, submit, post, share, edit, delete, accept, or change a setting, and never sign in or out; when done, close "
    "only the tabs you opened, picked by their address in a fresh page list, never by an id from an earlier one. If it "
    "shows a sign-in page anyway, stop and ask the user to sign in there, then retry."
)
_BROWSERS = {
    "woven": "the Woven agent browser, a Chrome profile the user signs into (Woven starts it when it is not running)",
    "chrome": "the user's own running Chrome (Chrome may ask the user to allow the connection; if it cannot "
              "connect, ask them to keep Chrome open with remote debugging on at chrome://inspect/#remote-debugging)",
}
_NO_BROWSER = (
    "Links behind a sign-in: you have no signed-in browser, so you cannot read them. A link is behind a sign-in only "
    "when WebFetch lands on a sign-in page, so try it first. Say which reference was unreadable, and tell the user "
    "they can set up a signed-in agent browser under Capabilities > Browser."
)


def agent_block(root, rows, browser="off") -> str:
    """Appended to a chat message (serve.py _refs_send). An empty list after a
    non-empty one says the earlier list is void."""
    if not rows:
        return ("\n\n---\n[Woven project references: the user removed every reference from this project. The "
                "list given earlier in this thread no longer applies.]")
    signed = (_SIGNED_IN % _BROWSERS[browser]) if browser in _BROWSERS else _NO_BROWSER
    return ("\n\n---\n[Woven project REFERENCES - the sources of truth the user set for this project, most "
            "important first. This list replaces any list given earlier in this thread.\n"
            + _lines(root, rows) + "\n" + _RULES + "\n" + signed + "]")

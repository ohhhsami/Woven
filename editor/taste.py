"""Taste: the catalog board and what the user thinks of each card.

The board (GET /__catalog/board) is every reference in one list: catalog
entries, the Caretaker's waiting finds, installed fonts and the user's own
pins (images they dropped, pasted or linked). Each card can carry the user's
taste: a like or dislike for the card, tags that are liked, disliked or
neutral, boxes on parts of an image, and free notes with #tags and [[links]].

Taste lives in the workspace as plain notes the user can open in any Markdown editor:

  taste/pins/<card>.md        one note per card the user marked, saved or wrote
                              about; frontmatter values are JSON (valid YAML)
  taste/pins/<card>/          images of an own pin (a part kept from another
                              card is an own pin too: `part` names the card)
  taste/.trash/               own pins the user removed (restorable)
  taste/specimens/            font specimen pictures drawn by the page
  taste/regions/<name>.md     named areas of the taste map (members + why)
  taste/.embeddings/          CLIP vectors the page computed, per model
  .catalog-removed/<slug>/    catalog entries the user removed, with the
                              roster line they had (restorable; applied again
                              after an app update)

Several tastes: the vault root above is the user's own ("mine"). A brand is a
folder of its own with the same layout for marks:

  taste/brands/<slug>/_brand.md       name, and the brand's description as body
  taste/brands/<slug>/pins/<card>.md  that brand's marks
  taste/brands/<slug>/regions/        that brand's named map regions

Own pin records and images always stay in taste/pins/; a pin's "home" names
the taste it was pinned for. A project follows one brand, named in
<project>/.brand.json; its builds read the brand first and the user's own
taste where the brand says nothing (digest(project=...)).

Every mark has a scope: "global", a kind ("vibe" / "pattern") or one family
prefix ("photo", "material", "font", ...). A no that holds for materials
only never leaks into photography.

Writes are page-only (the same Origin / Referer check as the Caretaker):
agents read taste through the digest, never change it.

Bound to serve.py at import (first binder wins, like caretaker.bind).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid

import catalog as _catalog
import media as _media

S = None  # the serve module


def bind(serve_module) -> None:
    """First binder wins (see caretaker.bind for why serve.py binds twice)."""
    global S
    if S is None:
        S = serve_module
    return ""


_LOCK = threading.RLock()

FIELDS = ("id", "ref", "family", "title", "pol", "tags", "regions", "suggested", "source",
          "images", "embed", "proposal", "home", "part", "createdAt", "updatedAt")
CLIP_MODEL = "Xenova/clip-vit-base-patch32"   # the page's embedding model (board.js BD_CLIP_MODEL)
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".gif": "image/gif"}
MAX_IMAGE = 20 * 1024 * 1024
MAX_BODY = 30 * 1024 * 1024
THUMB_WIDTHS = (240, 480, 960)
TURNED_DOWN_SHOWN = 300                        # finds the user turned down, kept on My taste
ID_RE = re.compile(r"^(e|p|f|g|o):[A-Za-z0-9._ +-]{1,120}$")
TAG_RE = re.compile(r"(?<![\w&/#])#([A-Za-z][\w/-]{0,39})")
LINK_RE = re.compile(r"\[\[([^\]|#\n]{1,120})(?:\|[^\]\n]*)?\]\]")
PARTS_MAX = 12                                 # parts kept from one card in one go
MINE = "mine"                                  # the user's own taste: the vault root
BRAND_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
BRAND_FILE = ".brand.json"                     # per project, at its root: {"brand": "<slug>"}


# ── paths ──────────────────────────────────────────────────────────────────

def _workspace() -> str:
    return S.WORKSPACE_DIR or S.INSTALL_ROOT


def _root() -> str:
    return os.path.join(_workspace(), "taste")


def _p(*parts) -> str:
    return os.path.join(_root(), *parts)


def _removed_root() -> str:
    return os.path.join(_workspace(), ".catalog-removed")


def _lib() -> str:
    return os.path.join(S.INSTALL_ROOT, "catalog")


def _brand_dir(slug: str) -> str:
    return _p("brands", slug)


def brand_exists(slug) -> bool:
    slug = str(slug or "")
    return slug != MINE and bool(BRAND_SLUG.match(slug)) \
        and os.path.isfile(os.path.join(_brand_dir(slug), "_brand.md"))


def taste_name(taste) -> str:
    """A valid taste: "mine" when empty, or an existing brand (else ValueError)."""
    t = str(taste or "").strip().lower()
    if not t or t == MINE:
        return MINE
    if not brand_exists(t):
        raise ValueError("no brand %r" % t)
    return t


def _tp(taste, *parts) -> str:
    """A path inside one taste: the vault root for mine, the brand's folder otherwise."""
    return _p(*parts) if taste in (None, "", MINE) else os.path.join(_brand_dir(taste), *parts)


def fname(card_id: str) -> str:
    """The note's file stem for a card id ("e:aesthetic-zine" -> "e--aesthetic-zine")."""
    kind, _, rest = card_id.partition(":")
    return kind + "--" + re.sub(r"[^A-Za-z0-9._-]+", "-", rest).strip("-")


def _check_id(card_id: str) -> str:
    card_id = str(card_id or "").strip()
    if not ID_RE.match(card_id):
        raise ValueError("bad card id %r" % card_id)
    return card_id


# ── notes ──────────────────────────────────────────────────────────────────

def _dump(note: dict) -> str:
    lines = ["---"]
    for k in FIELDS:
        v = note.get(k)
        if v in (None, "", [], {}):
            continue
        lines.append("%s: %s" % (k, json.dumps(v, ensure_ascii=False)))
    lines.append("---")
    body = (note.get("notes") or "").strip()
    return "\n".join(lines) + "\n" + (body + "\n" if body else "")


def _parse(text: str) -> dict:
    note = {}
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                k, sep, v = line.partition(":")
                k, v = k.strip(), v.strip()
                if not sep or not k:
                    continue
                try:
                    note[k] = json.loads(v)
                except ValueError:
                    note[k] = v.strip('"').strip("'")
            body = text[end + 4:].lstrip("\n")
    note["notes"] = body.rstrip("\n")
    return note


def _note_path(card_id: str, taste: str = MINE) -> str:
    return _tp(taste, "pins", fname(card_id) + ".md")


def load_note(card_id: str, taste: str = MINE) -> dict:
    try:
        with open(_note_path(card_id, taste), encoding="utf-8") as f:
            note = _parse(f.read())
    except FileNotFoundError:
        return {}
    note.setdefault("id", card_id)
    return note


def _save_note(note: dict, taste: str = MINE) -> None:
    path = _note_path(note["id"], taste)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(_dump(note))
    os.replace(tmp, path)


def all_notes(taste: str = MINE) -> dict:
    """{card id: note} for every note in one taste's pins/."""
    out = {}
    d = _tp(taste, "pins")
    try:
        names = os.listdir(d)
    except FileNotFoundError:
        return out
    for n in names:
        if not n.endswith(".md"):
            continue
        try:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                note = _parse(f.read())
        except Exception:
            continue
        if note.get("id"):
            out[note["id"]] = note
    return out


def norm_tag(t) -> str:
    t = str(t or "").strip().lstrip("#").lower()
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"[^a-z0-9/_-]+", "", t)
    return t[:40].strip("-")


def norm_scope(scope, family: str = "") -> str:
    s = str(scope or "").strip().lower()
    if s in ("global", "vibe", "pattern") or s in _catalog.BY_PREFIX:
        return s
    return family if family in _catalog.BY_PREFIX else "global"


def body_tags(notes: str) -> list:
    seen, out = set(), []
    for m in TAG_RE.finditer(notes or ""):
        t = norm_tag(m.group(1))
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def body_links(notes: str) -> list:
    return [m.group(1).strip() for m in LINK_RE.finditer(notes or "")]


def _clean_tags(tags, family: str) -> list:
    out, seen = [], set()
    for t in tags or []:
        if isinstance(t, str):
            t = {"tag": t}
        tag = norm_tag(t.get("tag"))
        if not tag:
            continue
        pol = _pol(t.get("pol"))
        scope = norm_scope(t.get("scope"), family)
        key = (tag, scope)
        if key in seen:
            continue
        seen.add(key)
        out.append({"tag": tag, "pol": pol, "scope": scope})
    return out


def _clean_regions(regions, family: str) -> list:
    out = []
    for r in regions or []:
        try:
            box = [round(min(1.0, max(0.0, float(v))), 4) for v in (r.get("box") or [])][:4]
        except (TypeError, ValueError):
            continue
        if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
            continue
        out.append({"img": str(r.get("img") or "")[:300], "box": box, "tag": norm_tag(r.get("tag")),
                    "pol": _pol(r.get("pol")), "scope": norm_scope(r.get("scope"), family),
                    "note": str(r.get("note") or "")[:500]})
    return out[:40]


def _pol(v) -> int:
    try:
        v = int(v)
    except (TypeError, ValueError):
        return 0
    return 1 if v > 0 else (-1 if v < 0 else 0)


def _is_empty(note: dict) -> bool:
    # an own pin's record (ref "own") stays even with no marks; another
    # taste's marks-only note on that pin goes like any other
    return (not note.get("pol") and not note.get("tags") and not note.get("regions")
            and not (note.get("notes") or "").strip() and note.get("ref") != "own")


def save_marks(body: dict) -> dict:
    """Create or update a card's note from the page. Only the fields sent change."""
    card_id = _check_id(body.get("id"))
    taste = taste_name(body.get("taste"))
    with _LOCK:
        note = load_note(card_id, taste) or {"id": card_id, "ref": card_id, "createdAt": time.time()}
        family = str(body.get("family") or note.get("family") or "")
        if family:
            note["family"] = family if family in _catalog.BY_PREFIX or card_id.startswith("o:") else note.get("family", "")
        if body.get("title") and (card_id.startswith("o:") or not note.get("title")):
            note["title"] = str(body["title"])[:200]
        if "pol" in body:
            note["pol"] = _pol(body.get("pol"))
        if "tags" in body:
            note["tags"] = _clean_tags(body.get("tags"), note.get("family") or "")
        if "regions" in body:
            note["regions"] = _clean_regions(body.get("regions"), note.get("family") or "")
        if "notes" in body:
            note["notes"] = str(body.get("notes") or "")[:20000]
        if "suggested" in body and isinstance(body["suggested"], dict):
            note["suggested"] = body["suggested"]
        note["updatedAt"] = time.time()
        if _is_empty(note):
            try:
                os.remove(_note_path(card_id, taste))
            except FileNotFoundError:
                pass
            return {"ok": True, "note": {"id": card_id}, "deleted": True}
        _save_note(note, taste)
    return {"ok": True, "note": note_view(note)}


def note_view(note: dict) -> dict:
    """A note as the page reads it: tags from the body join as neutral, plus links."""
    note = dict(note)
    have = {t["tag"] for t in note.get("tags") or []}
    fam = note.get("family") or ""
    extra = [{"tag": t, "pol": 0, "scope": norm_scope("", fam), "fromNotes": True}
             for t in body_tags(note.get("notes")) if t not in have]
    note["tagsAll"] = list(note.get("tags") or []) + extra
    note["links"] = body_links(note.get("notes"))
    return note


def backlinks(card_id: str, title: str = "", notes: dict = None) -> list:
    """Cards whose notes link to this one by id, slug or title."""
    names = {card_id.lower(), card_id.split(":", 1)[-1].lower()}
    if title:
        names.add(title.lower())
    out = []
    for nid, n in (notes if notes is not None else all_notes()).items():
        if nid == card_id:
            continue
        if any(l.lower() in names for l in body_links(n.get("notes"))):
            out.append({"id": nid, "title": n.get("title") or nid.split(":", 1)[-1]})
    return out


# ── own pins ───────────────────────────────────────────────────────────────

def _image_ext(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    return ""


def _fetch(url: str, limit: int = MAX_IMAGE):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Woven taste board)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        ctype = (r.headers.get("Content-Type") or "").lower()
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("that file is too large (over %d MB)" % (limit // (1024 * 1024)))
    return data, ctype


def _page_image(html_text: str, base: str) -> str:
    for pat in (r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
                r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
                r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)'):
        m = re.search(pat, html_text, re.I)
        if m:
            return urllib.parse.urljoin(base, m.group(1).strip())
    return ""


def _page_title(html_text: str) -> str:
    m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html_text, re.I) \
        or re.search(r"<title[^>]*>([^<]{1,200})</title>", html_text, re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else ""


def _page_video(html_text: str, base: str) -> str:
    """A page's own video (og:video), when it is a file a card can play."""
    for pat in (r'<meta[^>]+property=["\']og:video(?::secure_url|:url)?["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:video'):
        m = re.search(pat, html_text, re.I)
        if m and _media.is_video(m.group(1)):
            return urllib.parse.urljoin(base, m.group(1).strip())
    return ""


def create_own(body: dict) -> dict:
    """A pin the user saved: an image (data URL) or a link (an image or video
    URL, a YouTube, Vimeo or X post, or a page whose own video or preview
    image is used)."""
    url = str(body.get("url") or "").strip()
    data_url = str(body.get("image") or "")
    title = str(body.get("title") or "").strip()[:200]
    if data_url:
        m = re.match(r"^data:image/[a-z+.-]+;base64,(.+)$", data_url, re.S)
        if not m:
            raise ValueError("send the image as a data URL")
        return _save_own(base64.b64decode(m.group(1)), title, "", body)
    if not url:
        raise ValueError("send an image or a link")
    if not re.match(r"^https?://", url, re.I):
        raise ValueError("a link must start with http:// or https://")
    emb = _media.embed_of(url)
    if emb:
        still = b""
        if emb["thumb"]:
            try:
                still, _ = _fetch(emb["thumb"])
            except Exception:
                still = b""
        return _save_own(still, title or "%s post" % emb["provider"], url, body, embed=emb["embed"])
    data, ctype = _fetch(url, _media.MAX_VIDEO)
    if not _media.sniff(data):
        if "html" not in ctype and not data[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
            raise ValueError("that link is not an image, a video or a web page")
        page = data.decode("utf-8", "replace")
        title = title or _page_title(page)
        found = _page_video(page, url) or _page_image(page, url)
        if not found:
            raise ValueError("that page has no preview image; drop a screenshot instead")
        data, _ = _fetch(found, _media.MAX_VIDEO)
    return _save_own(data, title, url, body)


def create_own_file(h, qs) -> dict:
    """A dropped file sent as raw bytes (`?name=&taste=`): a picture or a
    video, which a data URL would make too large."""
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except Exception:
        n = 0
    if n <= 0:
        raise ValueError("send the file as the request body")
    if n > _media.MAX_VIDEO:
        raise ValueError("that file is too large (over %d MB)" % (_media.MAX_VIDEO // (1024 * 1024)))
    data = h.rfile.read(n)
    title = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", _q(qs, "name") or "")[:200]
    return _save_own(data, title, "", {"taste": _q(qs, "taste")})


def _save_own(data: bytes, title: str, source: str, body: dict, embed: str = "") -> dict:
    """Store a pin: a picture, a video (trimmed, with its poster) or an embed
    (its still, when it has one, as the picture)."""
    ext = _media.sniff(data) if data else ""
    video = ext in _media.VIDEO_TYPES
    if data and not ext:
        raise ValueError("only PNG, JPEG, WebP or GIF images and MP4, WebM or MOV videos can be pinned")
    if video and embed:
        raise ValueError("an embed's still must be a picture")
    if not video and len(data) > MAX_IMAGE:
        raise ValueError("that image is too large (over 20 MB)")
    if not data and not embed:
        raise ValueError("nothing to pin")
    home = taste_name(body.get("taste"))
    card_id = "o:" + uuid.uuid4().hex[:10]
    with _LOCK:
        d = _p("pins", fname(card_id))
        os.makedirs(d, exist_ok=True)
        names = []
        if data:
            name = ("video-1" if video else "image-1") + ext
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
            if video:
                name = _media.prepare_video(os.path.join(d, name))["name"]
            names.append(name)
        now = time.time()
        note = {"id": card_id, "ref": "own", "title": title or "Untitled pin", "source": source,
                "images": names, "createdAt": now, "updatedAt": now,
                "home": "" if home == MINE else home, "notes": str(body.get("notes") or "")[:20000]}
        if embed:
            note["embed"] = embed
        _save_note(note)
    try:
        if S is not None and getattr(S, "_caretaker", None) and hasattr(S._caretaker, "pins_added"):
            S._caretaker.pins_added([card_id])
    except Exception:
        pass
    return {"ok": True, "item": _own_item(note)}


def _own_item(note: dict) -> dict:
    f = fname(note["id"])
    names = [n for n in note.get("images") or [] if not n.endswith(_media.POSTER)]
    if note.get("embed"):
        imgs = [_media_item(_own_url(f, names[0]) if names else "", "", note.get("source") or "", note["embed"])]
    else:
        imgs = [_media_item(_own_url(f, n), "") for n in names]
    fam = note.get("family") or (note.get("suggested") or {}).get("family") or ""
    return {"id": note["id"], "source": "own", "family": fam if fam in _catalog.BY_PREFIX else "",
            "kind": _catalog.kind_of(fam) if fam in _catalog.BY_PREFIX else "",
            "title": note.get("title") or "Untitled pin", "summary": "", "sourceUrl": note.get("source") or "",
            "images": imgs, "createdAt": note.get("createdAt") or 0, "proposal": note.get("proposal") or "",
            "part": {"of": note["part"].get("of") or "", "title": note["part"].get("title") or ""}
            if isinstance(note.get("part"), dict) else None,
            # a pin pinned for a brand that was since deleted counts as the user's own
            "home": note["home"] if brand_exists(note.get("home")) else MINE}


def _own_url(f: str, name: str) -> str:
    return "/__taste/file/%s/%s" % (urllib.parse.quote(f), urllib.parse.quote(name))


def keep_parts(body: dict) -> dict:
    """The parts of a card the user said yes or no to, kept as pins of their
    own: the page cuts each marked box out of the picture and sends it with
    the box's mark, tag, scope and reason. With `remove`, the card itself
    then leaves the board (never a dislike) and only its parts stay."""
    src_id = _check_id(body.get("id"))
    taste = taste_name(body.get("taste"))
    src_title = str(body.get("title") or "").strip()[:160] or "a reference"
    family = str(body.get("family") or "")
    family = family if family in _catalog.BY_PREFIX else ""
    rows = [p for p in body.get("parts") or [] if isinstance(p, dict) and _pol(p.get("pol"))]
    if not rows:
        raise ValueError("mark a part as liked or not my taste first")
    if len(rows) > PARTS_MAX:
        raise ValueError("at most %d parts at a time" % PARTS_MAX)
    cut = []
    for p in rows:
        m = re.match(r"^data:image/[a-z+.-]+;base64,(.+)$", str(p.get("image") or ""), re.S)
        data = base64.b64decode(m.group(1)) if m else b""
        ext = _media.sniff(data) if data else ""
        if not ext or ext in _media.VIDEO_TYPES or len(data) > MAX_IMAGE:
            raise ValueError("each part needs its picture (PNG, JPEG or WebP, under 20 MB)")
        region = (_clean_regions([p], family) or [None])[0]
        if not region:
            raise ValueError("each part needs its box")
        cut.append((data, ext, region, str(p.get("source") or "")[:500]))
    items = []
    with _LOCK:
        for data, ext, r, source in cut:
            card_id = "o:" + uuid.uuid4().hex[:10]
            d = _p("pins", fname(card_id))
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "image-1" + ext), "wb") as f:
                f.write(data)
            now = time.time()
            title = ("%s, from %s" % (r["tag"].replace("-", " ").capitalize(), src_title) if r["tag"]
                     else "Part of %s" % src_title)
            _save_note({"id": card_id, "ref": "own", "title": title[:200], "source": source, "family": family,
                        "images": ["image-1" + ext], "createdAt": now, "updatedAt": now,
                        "home": "" if taste == MINE else taste,
                        "part": {"of": src_id, "title": src_title, "img": r["img"], "box": r["box"]}})
            # the part's mark is saved like any mark: in the taste it was made for
            save_marks({"id": card_id, "taste": taste, "family": family, "title": title, "pol": r["pol"],
                        "tags": [{"tag": r["tag"], "pol": r["pol"], "scope": r["scope"]}] if r["tag"] else [],
                        "notes": r["note"]})
            items.append(_own_item(load_note(card_id)))
        removed = []
        if body.get("remove"):
            # the boxes now live on as parts: off the card's note, or its tags count twice
            note = load_note(src_id, taste)
            done = {(r["img"], tuple(r["box"])) for _, _, r, _ in cut}
            if note.get("regions"):
                save_marks({"id": src_id, "taste": taste,
                            "regions": [x for x in note["regions"]
                                        if (x.get("img") or "", tuple(x.get("box") or [])) not in done]})
            res = remove_cards([src_id])
            if res["errors"]:
                raise ValueError("the parts are kept, but the card could not be removed: %s"
                                 % res["errors"][0]["error"])
            removed = res["removed"]
    return {"ok": True, "items": items, "removed": removed}


def parts(taste: str = MINE) -> list:
    """Every part kept in one taste, newest first: its mark, tag, reason, the
    card it came from and the picture on disk."""
    own = all_notes(MINE)
    marks = own if taste == MINE else all_notes(taste)
    out = []
    for nid, rec in own.items():
        part = rec.get("part")
        n = marks.get(nid) or {}
        if not isinstance(part, dict) or not n.get("pol"):
            continue
        tag = next((t["tag"] for t in n.get("tags") or [] if t.get("tag")), "")
        scope = next((t.get("scope") for t in n.get("tags") or [] if t.get("tag")), "") or n.get("family") or "global"
        names = rec.get("images") or []
        out.append({"id": nid, "pol": n["pol"], "tag": tag, "scope": scope,
                    "why": re.sub(r"\s+", " ", (n.get("notes") or "").strip())[:160],
                    "from": part.get("title") or "", "family": rec.get("family") or "",
                    "at": rec.get("createdAt") or 0,
                    "path": _p("pins", fname(nid), names[0]) if names else ""})
    return sorted(out, key=lambda r: -r["at"])


def parts_brief(limit: int = 8) -> str:
    """For a worker that can look at pictures: the newest parts across the
    user's taste and every brand, with the file to open."""
    rows = []
    for taste in [MINE] + brand_slugs():
        for r in parts(taste):
            rows.append(dict(r, taste=taste))
    rows.sort(key=lambda r: -r["at"])
    return "\n".join("- %s%s%s, cut from %s%s: `%s`" % (
        "LIKED" if r["pol"] > 0 else "NOT their taste", (" #" + r["tag"]) if r["tag"] else "",
        (' ("%s")' % r["why"]) if r["why"] else "", json.dumps(r["from"]),
        "" if r["taste"] == MINE else " for brand `%s`" % r["taste"], r["path"])
        for r in rows[:limit] if r["path"] and os.path.isfile(r["path"]))


def set_suggested(card_id: str, data: dict) -> dict:
    """The Caretaker's first look at a pin: a family, tags, the closest catalog
    entries and a line about it. Kept apart from the user's own marks; the
    page shows each as a suggestion the user may take."""
    card_id = _check_id(card_id)
    fam = str(data.get("family") or "")
    sug = {"family": fam if fam in _catalog.BY_PREFIX else "",
           "tags": [t for t in (norm_tag(x) for x in (data.get("tags") or [])[:12]) if t],
           "closest": [str(x)[:120] for x in (data.get("closest") or [])[:5]],
           "note": str(data.get("note") or "")[:400],
           "title": str(data.get("title") or "")[:120], "at": time.time()}
    with _LOCK:
        note = load_note(card_id)
        if not note:
            raise ValueError("no pin %s" % card_id)
        note["suggested"] = sug
        if card_id.startswith("o:") and sug["title"] and note.get("title") in ("", None, "Untitled pin"):
            note["title"] = sug["title"]
        _save_note(note)
    return sug


def rename_card(old: str, new: str) -> None:
    """Marks follow a card that changes id (a Google Fonts family once
    installed, a find added to the catalog), in every taste."""
    old, new = _check_id(old), _check_id(new)
    with _LOCK:
        for taste in [MINE] + brand_slugs():
            note = load_note(old, taste)
            if not note or load_note(new, taste):
                continue
            note["id"], note["ref"] = new, new
            _save_note(note, taste)
            os.remove(_note_path(old, taste))


def font_taste(slug: str, taste: str = MINE) -> dict:
    """One taste's marks on an installed font family, for GET /__fonts."""
    note = load_note("f:" + slug, taste)
    if not note:
        return {}
    return {"pol": note.get("pol") or 0, "tags": [{"tag": t["tag"], "pol": t.get("pol") or 0}
                                                  for t in note_view(note)["tagsAll"]]}


def set_proposal(card_id: str, run_key: str) -> None:
    """An own pin the Caretaker is turning into a catalog entry."""
    with _LOCK:
        note = load_note(card_id)
        if note:
            note["proposal"] = run_key
            _save_note(note)


def pin_brief(card_ids: list) -> str:
    """What a worker needs to look at the user's pins: files on disk, the
    user's own words, where each came from."""
    out = []
    for cid in card_ids:
        note = load_note(cid)
        if not note:
            continue
        d = _p("pins", fname(cid))
        imgs = [os.path.join(d, n) for n in note.get("images") or [] if os.path.isfile(os.path.join(d, n))]
        tags = ", ".join("%s%s" % ({1: "+", -1: "-"}.get(t.get("pol"), ""), t["tag"]) for t in note.get("tags") or [])
        out.append("- pin `%s` %s\n  pictures: %s\n  source: %s\n  the user's tags: %s\n  the user's notes: %s" % (
            cid, json.dumps(note.get("title") or ""), ", ".join("`%s`" % p for p in imgs) or "(none)",
            note.get("source") or "(dropped or pasted)", tags or "(none)",
            re.sub(r"\s+", " ", (note.get("notes") or "").strip())[:400] or "(none)"))
        home = note.get("home") or ""
        if brand_exists(home):
            out.append("  pinned for the brand %s: suggest tags and closest entries for that brand's eye. %s" % (
                json.dumps(load_brand(home)["name"]),
                re.sub(r"\s+", " ", digest("", taste=home, with_mine=False))[:500]))
    return "\n".join(out)


# ── remove / restore ───────────────────────────────────────────────────────

def _log(name: str, row: dict) -> None:
    os.makedirs(_root(), exist_ok=True)
    with open(_p(name), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(row, at=time.time()), ensure_ascii=False) + "\n")


def _trash_own(card_id: str) -> None:
    f = fname(card_id)
    src_md, src_dir = _p("pins", f + ".md"), _p("pins", f)
    if not os.path.exists(src_md):
        raise ValueError("no such pin")
    dest = _p(".trash", "%s-%d" % (f, int(time.time() * 1000)))
    os.makedirs(dest, exist_ok=True)
    shutil.move(src_md, os.path.join(dest, f + ".md"))
    if os.path.isdir(src_dir):
        shutil.move(src_dir, os.path.join(dest, f))


def _restore_own(card_id: str) -> None:
    f = fname(card_id)
    tdir = _p(".trash")
    cands = sorted([n for n in os.listdir(tdir) if n.startswith(f + "-")]) if os.path.isdir(tdir) else []
    if not cands:
        raise ValueError("nothing to restore for %s" % card_id)
    src = os.path.join(tdir, cands[-1])
    os.makedirs(_p("pins"), exist_ok=True)
    if os.path.exists(os.path.join(src, f + ".md")):
        shutil.move(os.path.join(src, f + ".md"), _p("pins", f + ".md"))
    if os.path.isdir(os.path.join(src, f)):
        shutil.move(os.path.join(src, f), _p("pins", f))
    shutil.rmtree(src, ignore_errors=True)


def _entry_files(slug: str) -> list:
    lib = _lib()
    md = os.path.join(lib, slug + ".md")
    names = [slug + ".md"]
    try:
        parsed = S.H._parse_prototype_md(md)
    except Exception:
        parsed = {"images": []}
    for img in parsed.get("images") or []:
        src = (img.get("src") or "").strip()
        if src and "/" not in src:
            names.append(src)
    for suffix in (".png", "-ui.png", "-isolated.png"):
        names.append(slug + suffix)
    seen, out = set(), []
    for n in names:
        if n not in seen and os.path.isfile(os.path.join(lib, n)):
            seen.add(n)
            out.append(n)
    return out


def _roster_remove(file: str) -> dict:
    path = os.path.join(S.INSTALL_ROOT, "PROTOTYPE.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except Exception:
        return {}
    link = "./catalog/%s" % file
    for i, l in enumerate(lines):
        if l.startswith("- ") and link in l:
            prev = lines[i - 1] if i > 0 else ""
            del lines[i]
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            os.replace(path + ".tmp", path)
            return {"line": l, "after": prev}
    return {}


def _roster_restore(file: str, roster: dict) -> None:
    if not roster or not roster.get("line"):
        return
    path = os.path.join(S.INSTALL_ROOT, "PROTOTYPE.md")
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    if any("./catalog/%s" % file in l for l in lines):
        return
    at = None
    if roster.get("after") in lines:
        at = lines.index(roster["after"]) + 1
    else:
        prefix = file.split("-", 1)[0]
        hits = [i for i, l in enumerate(lines) if l.startswith("- ") and ("./catalog/%s-" % prefix) in l]
        at = hits[-1] + 1 if hits else None
    if at is None:
        return
    lines.insert(at, roster["line"])
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    os.replace(path + ".tmp", path)


def _rebuild_if_indexed(prefix: str) -> None:
    if _catalog.indexed(prefix):
        try:
            S._caretaker._rebuild_indexes()
        except Exception:
            pass


def _remove_entry(slug: str) -> dict:
    files = _entry_files(slug)
    if not files or files[0] != slug + ".md":
        raise ValueError("no catalog entry %s" % slug)
    dest = os.path.join(_removed_root(), slug)
    os.makedirs(dest, exist_ok=True)
    for n in files:
        shutil.move(os.path.join(_lib(), n), os.path.join(dest, n))
    # An entry the Caretaker added would come back after an app update.
    kept = os.path.join(_workspace(), ".caretaker", "accepted", "catalog")
    accepted = []
    for n in files:
        if os.path.isfile(os.path.join(kept, n)):
            os.makedirs(os.path.join(dest, "_accepted"), exist_ok=True)
            shutil.move(os.path.join(kept, n), os.path.join(dest, "_accepted", n))
            accepted.append(n)
    rec = {"slug": slug, "files": files, "accepted": accepted, "roster": _roster_remove(slug + ".md"),
           "at": time.time()}
    with open(os.path.join(dest, "removed.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2, ensure_ascii=False)
    _rebuild_if_indexed(slug.split("-", 1)[0])
    _log("removed.jsonl", {"id": "e:" + slug, "act": "remove"})
    return rec


def _restore_entry(slug: str) -> None:
    src = os.path.join(_removed_root(), slug)
    try:
        with open(os.path.join(src, "removed.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except Exception:
        raise ValueError("nothing to restore for %s" % slug)
    for n in rec.get("files") or []:
        if os.path.isfile(os.path.join(src, n)) and not os.path.exists(os.path.join(_lib(), n)):
            shutil.move(os.path.join(src, n), os.path.join(_lib(), n))
    kept = os.path.join(_workspace(), ".caretaker", "accepted", "catalog")
    for n in rec.get("accepted") or []:
        if os.path.isfile(os.path.join(src, "_accepted", n)):
            os.makedirs(kept, exist_ok=True)
            shutil.move(os.path.join(src, "_accepted", n), os.path.join(kept, n))
    _roster_restore(slug + ".md", rec.get("roster") or {})
    shutil.rmtree(src, ignore_errors=True)
    _rebuild_if_indexed(slug.split("-", 1)[0])
    _log("removed.jsonl", {"id": "e:" + slug, "act": "restore"})


def removed_entries() -> list:
    out = []
    root = _removed_root()
    if not os.path.isdir(root):
        return out
    for slug in sorted(os.listdir(root)):
        try:
            with open(os.path.join(root, slug, "removed.json"), encoding="utf-8") as f:
                rec = json.load(f)
        except Exception:
            continue
        out.append(rec)
    return out


def trashed_own() -> list:
    out = []
    tdir = _p(".trash")
    if not os.path.isdir(tdir):
        return out
    for n in sorted(os.listdir(tdir)):
        d = os.path.join(tdir, n)
        for m in os.listdir(d) if os.path.isdir(d) else []:
            if m.endswith(".md"):
                try:
                    with open(os.path.join(d, m), encoding="utf-8") as f:
                        note = _parse(f.read())
                except Exception:
                    continue
                out.append({"id": note.get("id"), "title": note.get("title") or "Untitled pin",
                            "at": os.path.getmtime(d)})
    return out


def reapply_removed() -> None:
    """After an app update the install folder comes back whole: take the
    entries the user removed out of catalog/ again."""
    changed = set()
    for rec in removed_entries():
        slug = rec.get("slug") or ""
        if not slug or not os.path.isfile(os.path.join(_lib(), slug + ".md")):
            continue
        for n in rec.get("files") or []:
            try:
                os.remove(os.path.join(_lib(), n))
            except FileNotFoundError:
                pass
        _roster_remove(slug + ".md")
        changed.add(slug.split("-", 1)[0])
    for prefix in changed:
        _rebuild_if_indexed(prefix)
    if changed:
        print("[taste] took removed entries out of the catalog again after an update", flush=True)


def remove_cards(ids: list) -> dict:
    """Remove cards from the board. Never a taste signal."""
    done, errors = [], []
    with _LOCK:
        for card_id in ids or []:
            try:
                card_id = _check_id(card_id)
                kind, _, rest = card_id.partition(":")
                if kind == "o":
                    _trash_own(card_id)
                elif kind == "e":
                    _remove_entry(rest)
                elif kind == "p":
                    S._caretaker.dismiss(rest)
                elif kind == "f":
                    _remove_font(rest)
                elif kind == "g":
                    _hide_gfont(rest, True)
                else:
                    raise ValueError("cannot remove %s" % card_id)
                done.append(card_id)
            except Exception as e:
                errors.append({"id": card_id, "error": str(e)})
    return {"ok": not errors, "removed": done, "errors": errors}


def restore_cards(ids: list) -> dict:
    done, errors = [], []
    with _LOCK:
        for card_id in ids or []:
            try:
                card_id = _check_id(card_id)
                kind, _, rest = card_id.partition(":")
                if kind == "o":
                    _restore_own(card_id)
                elif kind == "e":
                    _restore_entry(rest)
                elif kind == "p":
                    S._caretaker.undismiss(rest)
                elif kind == "f":
                    _restore_font(rest)
                elif kind == "g":
                    _hide_gfont(rest, False)
                else:
                    raise ValueError("cannot restore %s" % card_id)
                done.append(card_id)
            except Exception as e:
                errors.append({"id": card_id, "error": str(e)})
    return {"ok": not errors, "restored": done, "errors": errors}


# Fonts: an installed family is moved to taste/.trash/fonts/ (restorable);
# a Google Fonts family is only hidden from discovery.

def _remove_font(slug: str) -> None:
    fonts_dir = S._global_fonts_dir()
    manifest = os.path.join(fonts_dir, "fonts.json")
    try:
        with open(manifest, encoding="utf-8") as f:
            rows = json.load(f)
    except Exception:
        rows = {}
    row = rows.get(slug) if isinstance(rows, dict) else None
    files = [x.get("file") for x in (row or {}).get("faces") or [] if x.get("file")] + [(row or {}).get("file")]
    files += [n for n in os.listdir(fonts_dir) if n.split(".", 1)[0] == slug or n.startswith(slug + "--")] \
        if os.path.isdir(fonts_dir) else []
    files = [n for n in dict.fromkeys(files) if n and os.path.isfile(os.path.join(fonts_dir, n))]
    if not files:
        raise ValueError("no installed font %s" % slug)
    dest = _p(".trash", "fonts", slug)
    os.makedirs(dest, exist_ok=True)
    for n in files:
        shutil.move(os.path.join(fonts_dir, n), os.path.join(dest, n))
    with open(os.path.join(dest, "row.json"), "w", encoding="utf-8") as f:
        json.dump({"slug": slug, "row": row, "files": files}, f, indent=2, ensure_ascii=False)
    if isinstance(rows, dict) and slug in rows:
        rows.pop(slug)
        with open(manifest + ".tmp", "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)
        os.replace(manifest + ".tmp", manifest)
    S._rebuild_fontface_css(fonts_dir, rows if isinstance(rows, dict) else {})


def _restore_font(slug: str) -> None:
    src = _p(".trash", "fonts", slug)
    try:
        with open(os.path.join(src, "row.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except Exception:
        raise ValueError("nothing to restore for font %s" % slug)
    fonts_dir = S._global_fonts_dir()
    os.makedirs(fonts_dir, exist_ok=True)
    for n in rec.get("files") or []:
        if os.path.isfile(os.path.join(src, n)):
            shutil.move(os.path.join(src, n), os.path.join(fonts_dir, n))
    manifest = os.path.join(fonts_dir, "fonts.json")
    try:
        with open(manifest, encoding="utf-8") as f:
            rows = json.load(f)
    except Exception:
        rows = {}
    if rec.get("row"):
        rows[slug] = rec["row"]
        with open(manifest + ".tmp", "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)
        os.replace(manifest + ".tmp", manifest)
    shutil.rmtree(src, ignore_errors=True)
    S._rebuild_fontface_css(fonts_dir, rows)


def hidden_gfonts() -> list:
    try:
        with open(_p("_hidden.md"), encoding="utf-8") as f:
            return [l[2:].strip() for l in f.read().splitlines() if l.startswith("- ")]
    except FileNotFoundError:
        return []


def _hide_gfont(family: str, hide: bool) -> None:
    fams = [f for f in hidden_gfonts() if f != family]
    if hide:
        fams.append(family)
    os.makedirs(_root(), exist_ok=True)
    with open(_p("_hidden.md"), "w", encoding="utf-8") as f:
        f.write("Google Fonts families hidden from the board.\n\n" + "".join("- %s\n" % x for x in fams))


# ── images ─────────────────────────────────────────────────────────────────

_SIZE_CACHE = {}


def image_size(path: str):
    """(width, height) from the file header, or (0, 0)."""
    try:
        st = os.stat(path)
    except OSError:
        return (0, 0)
    key = (path, st.st_mtime, st.st_size)
    if key in _SIZE_CACHE:
        return _SIZE_CACHE[key]
    wh = (0, 0)
    try:
        with open(path, "rb") as f:
            head = f.read(64 * 1024)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            wh = struct.unpack(">II", head[16:24])
        elif head[:6] in (b"GIF87a", b"GIF89a"):
            wh = struct.unpack("<HH", head[6:10])
        elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            chunk = head[12:16]
            if chunk == b"VP8X":
                wh = (1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little"))
            elif chunk == b"VP8 ":
                wh = (struct.unpack("<H", head[26:28])[0] & 0x3FFF, struct.unpack("<H", head[28:30])[0] & 0x3FFF)
            elif chunk == b"VP8L":
                b = head[21:25]
                wh = (1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6)))
        elif head[:3] == b"\xff\xd8\xff":
            i = 2
            while i + 9 < len(head):
                if head[i] != 0xFF:
                    i += 1
                    continue
                marker = head[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", head[i + 5:i + 9])
                    wh = (w, h)
                    break
                seg = struct.unpack(">H", head[i + 2:i + 4])[0]
                i += 2 + seg
    except Exception:
        wh = (0, 0)
    _SIZE_CACHE[key] = (int(wh[0]), int(wh[1]))
    return _SIZE_CACHE[key]


def resolve_src(src: str) -> str:
    """The file on disk behind an image URL the board shows, or ""."""
    src = urllib.parse.unquote(str(src or "").split("?", 1)[0])
    if ".." in src:
        return ""
    if src.startswith("/catalog/"):
        p = os.path.join(_lib(), src[len("/catalog/"):])
    elif src.startswith("/__taste/file/"):
        parts = src[len("/__taste/file/"):].split("/")
        if len(parts) != 2:
            return ""
        p = _p("pins", parts[0], parts[1])
    elif src.startswith("/__taste/specimen/"):
        p = _p("specimens", src[len("/__taste/specimen/"):])
    elif src.startswith("/__caretaker/file/"):
        parts = src[len("/__caretaker/file/"):].split("/")
        if len(parts) != 2:
            return ""
        try:
            p = os.path.join(S._caretaker._prop_dir(parts[0]), parts[1])
        except Exception:
            return ""
    else:
        return ""
    ext = os.path.splitext(p)[1].lower()
    return p if (ext in IMAGE_TYPES or ext in _media.VIDEO_TYPES) and os.path.isfile(p) else ""


def _image(src: str, reason: str) -> dict:
    path = resolve_src(src)
    w, h = image_size(path) if path else (0, 0)
    return {"src": src, "reason": reason or "", "w": w, "h": h, "exists": bool(path),
            "thumb": "/__thumb?src=%s&v=%d" % (urllib.parse.quote(src, safe=""), int(os.path.getmtime(path)))
            if path else ""}


_MOVING_RANK = {"video": 0, "embed": 1}   # a find's card leads with what moves


def _media_item(src: str, reason: str = "", source: str = "", embed: str = "") -> dict:
    """A card's picture, video or embed. A video's still is its poster beside
    it; an embed's is `src` (a picture), when it has one."""
    embed = _media.safe_embed(embed)
    if embed:
        it = _image(src, reason) if src else {"src": "", "reason": reason or "", "w": 0, "h": 0, "exists": True,
                                               "thumb": ""}
        it.update(type="embed", embed=embed, exists=True)
    elif _media.is_video(src):
        path, poster = resolve_src(src), _media.poster_name(src)
        still = _image(poster, reason) if resolve_src(poster) else {}
        it = {"src": src, "type": "video", "reason": reason or "", "w": still.get("w") or 0,
              "h": still.get("h") or 0, "exists": bool(path), "poster": poster if still else "",
              "thumb": still.get("thumb") or ""}
    else:
        it = dict(_image(src, reason), type="image")
    if source:
        it["source"] = source
    return it


def thumb(src: str, width: int) -> str:
    """A cached downscaled copy of the image (macOS sips), or the original. A
    video's thumbnail is its poster's."""
    if _media.is_video(src):
        src = _media.poster_name(src)
    path = resolve_src(src)
    if not path:
        return ""
    width = min(THUMB_WIDTHS, key=lambda w: abs(w - width))
    w, _ = image_size(path)
    ext = os.path.splitext(path)[1].lower()
    if (w and w <= width) or ext == ".gif" or not shutil.which("sips"):
        return path
    st = os.stat(path)
    key = hashlib.sha1(("%s|%s|%s|%d" % (path, st.st_mtime, st.st_size, width)).encode()).hexdigest()
    out_dir = os.path.join(_workspace(), ".cache", "thumbs")
    out = os.path.join(out_dir, key + (".jpg" if ext in (".jpg", ".jpeg") else ".png"))
    if os.path.isfile(out):
        return out
    os.makedirs(out_dir, exist_ok=True)
    tmp = out + ".%d.tmp%s" % (os.getpid(), os.path.splitext(out)[1])
    try:
        r = subprocess.run(["sips", "-Z", str(width), path, "--out", tmp],
                           capture_output=True, timeout=30)
        if r.returncode == 0 and os.path.isfile(tmp):
            os.replace(tmp, out)
            return out
    except Exception:
        pass
    try:
        os.remove(tmp)
    except OSError:
        pass
    return path


# ── the board ──────────────────────────────────────────────────────────────

def _roster_labels() -> dict:
    """{file: [mood words]} from the bracketed tags on PROTOTYPE.md roster lines."""
    out = {}
    try:
        with open(os.path.join(S.INSTALL_ROOT, "PROTOTYPE.md"), encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return out
    for m in re.finditer(r"^- \*\*[^*]+\*\* `\[([^\]]+)\]`.*?\(\./catalog/([\w.-]+\.md)\)", text, re.M):
        words = [norm_tag(w) for w in re.split(r"\s*[·/+,]\s*", m.group(1))]
        out[m.group(2)] = [w for w in words if w and len(w) > 1][:6]
    return out


def _index_labels() -> dict:
    """{file: [category, subCategory, era]} from the generated indexes."""
    out = {}
    for spec in _catalog.index_specs():
        try:
            with open(os.path.join(S.INSTALL_ROOT, spec["out"]), encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        for e in (data.get("entries") or {}).values():
            src = (e.get("sourceFile") or "").split("/")[-1]
            words = [norm_tag(e.get(k)) for k in ("category", "subCategory", "era") if isinstance(e.get(k), str)]
            out[src] = [w for w in words if w][:4]
    return out


def _taste_view(note: dict) -> dict:
    if not note:
        return {}
    v = note_view(note)
    return {"pol": note.get("pol") or 0, "tags": v["tagsAll"], "regions": len(note.get("regions") or []),
            "notes": bool((note.get("notes") or "").strip()), "updatedAt": note.get("updatedAt") or 0,
            "suggested": note.get("suggested") or None}


def board(taste: str = MINE) -> dict:
    """Every card, with one taste's marks on it. A brand also sends the
    user's own marks as `mine` (with `gtasteMine` and `regionsMine`): the
    Catalog list always shows the user's own taste, and "For you" fills the
    brand's gaps from it."""
    try:
        taste = taste_name(taste)
    except ValueError:
        taste = MINE          # a brand deleted since the page remembered it
    payload = S.H.catalog_payload()
    mine = all_notes(MINE)
    notes = mine if taste == MINE else all_notes(taste)
    roster, index = _roster_labels(), _index_labels()
    items = []
    for g in payload.get("groups") or []:
        fam = g["key"]
        for it in g["items"]:
            imgs = [_media_item(i["src"], i.get("reason"), i.get("source") or "", i.get("embed") or "")
                    for i in it.get("images") or [] if i.get("exists")]
            items.append({"id": "e:" + it["slug"], "source": "entry", "family": fam, "kind": g.get("kind") or "vibe",
                          "title": it["title"], "summary": it["summary"], "file": it["file"], "images": imgs,
                          "labels": roster.get(it["file"]) or index.get(it["file"]) or []})
    props = []
    try:
        props = S._caretaker.list_proposals("pending")
        # Finds the user turned down stay on My taste as a "no", newest first.
        turned = sorted(S._caretaker.list_proposals("rejected"), key=lambda p: -(p.get("decidedAt") or 0))
        props += [p for p in turned if not p.get("hidden")][:TURNED_DOWN_SHOWN]
    except Exception:
        pass
    for p in props:
        fam = "font" if p.get("font") else (p.get("family") or "")
        if fam not in _catalog.BY_PREFIX:
            fam = ""
        imgs = []
        for i in p.get("images") or []:
            if not (i.get("exists") or i.get("embed")):
                continue
            # a find's samples: the user keeps or drops each; keepers lead
            m = _media_item(i.get("url") or "", i.get("reason"), i.get("source") or "", i.get("embed") or "")
            m.update(key=i.get("src") or i.get("embed") or "", pick=i.get("pick") or 0,
                     kind=i.get("kind") or "take", new=bool(i.get("new")))
            imgs.append(m)
        # among samples picked alike, one that moves leads: the card plays it
        imgs.sort(key=lambda m: (-m["pick"], _MOVING_RANK.get(m.get("type"), 2)))
        items.append({"id": "p:" + p["id"], "source": "proposal", "family": fam,
                      "kind": _catalog.kind_of(fam) if fam else "vibe",
                      "title": ("New image: " if p.get("kind") == "image" else "")
                               + (p.get("title") or (p.get("font") or {}).get("family") or "Untitled"),
                      "summary": p.get("why") or p.get("summary") or p.get("about") or "",
                      "images": imgs, "status": p.get("status"), "runKey": p.get("runKey") or "",
                      "jobLabel": p.get("jobLabel") or "", "button": p.get("button") or "",
                      "deliverable": p.get("deliverable") or "", "createdAt": p.get("createdAt") or 0,
                      "font": p.get("font") or None, "labels": [], "reason": p.get("reason") or "",
                      "decidedAt": p.get("decidedAt") or 0, "moreRun": p.get("moreRun") or "",
                      "forTaste": p["taste"] if brand_exists(p.get("taste")) else MINE})
    try:
        fonts = S._list_global_fonts()
    except Exception:
        fonts = []
    for ft in fonts:
        items.append({"id": "f:" + ft["slug"], "source": "font", "family": "font", "kind": "vibe",
                      "title": ft["family"], "summary": ft.get("note") or "", "images": [],
                      "font": {"family": ft["family"], "cssUrl": ft.get("cssUrl"), "cat": ft.get("cat"),
                               "roles": ft.get("roles") or [], "weights": ft.get("weights") or [],
                               "hasItalic": bool(ft.get("hasItalic")), "faceCount": ft.get("faceCount") or 1},
                      "labels": [x for x in [norm_tag(ft.get("cat"))] + [norm_tag(r) for r in ft.get("roles") or []] if x]})
    for nid, note in mine.items():
        if nid.startswith("o:") and note.get("ref") == "own":
            items.append(_own_item(note))
    for it in items:
        note = notes.get(it["id"]) or {}
        it["taste"] = _taste_view(note)
        if it.get("status") == "rejected" and it.get("forTaste") == taste and "pol" not in note:
            # turned down with no mark of its own (before the board kept
            # marks, or only tagged since): a "no" all the same
            it["taste"] = dict(it["taste"] or {"tags": [], "regions": 0, "notes": False, "suggested": None},
                               pol=-1, updatedAt=(it["taste"] or {}).get("updatedAt") or it.get("decidedAt") or 0)
        if taste != MINE and mine.get(it["id"]):
            it["mine"] = _taste_view(mine[it["id"]])
    tags = {}
    for it in items:
        for t in (it["taste"] or {}).get("tags") or []:
            row = tags.setdefault(t["tag"], {"tag": t["tag"], "count": 0, "liked": 0, "disliked": 0, "scopes": []})
            row["count"] += 1
            row["liked"] += 1 if t["pol"] > 0 else 0
            row["disliked"] += 1 if t["pol"] < 0 else 0
            if t["scope"] not in row["scopes"]:
                row["scopes"].append(t["scope"])
    removed = [{"id": "e:" + r["slug"], "title": r["slug"], "at": r.get("at") or 0} for r in removed_entries()]
    removed += [dict(r, id=r["id"]) for r in trashed_own() if r.get("id")]
    removed += [{"id": "g:" + f, "title": f, "at": 0} for f in hidden_gfonts()]
    try:
        gone = S._caretaker.list_proposals("dismissed") + [
            p for p in S._caretaker.list_proposals("rejected") if p.get("hidden")]
        removed += [{"id": "p:" + p["id"], "title": p.get("title") or (p.get("font") or {}).get("family") or "Untitled",
                     "at": p.get("hidden") or p.get("decidedAt") or 0} for p in gone]
    except Exception:
        pass
    # Marks on Google Fonts cards (those cards are listed by the page, not here).
    gtaste = {nid: _taste_view(n) for nid, n in notes.items() if nid.startswith("g:")}
    out = {"ok": True, "kinds": list(_catalog.KINDS), "gtaste": gtaste, "regions": regions(taste),
           "active": taste, "tastes": list_tastes(),
           "families": [{"key": f["prefix"], "label": f["label"], "kind": f["kind"]} for f in _catalog.FAMILIES],
           "items": items, "tags": sorted(tags.values(), key=lambda r: -r["count"]), "removed": removed}
    if taste != MINE:
        out["gtasteMine"] = {nid: _taste_view(n) for nid, n in mine.items() if nid.startswith("g:")}
        out["regionsMine"] = regions(MINE)
    return out


# ── the taste map: embeddings and regions ──────────────────────────────────
# The page embeds pictures with CLIP in the browser and keeps the vectors
# here, so a picture is embedded once. Regions are named groups the user
# lassoes on the map; they live as notes like pins do.

def _model_file(model: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", model or "")[:80]
    if not safe:
        raise ValueError("no model")
    return _p(".embeddings", safe + ".json")


def load_embeddings(model: str) -> dict:
    try:
        with open(_model_file(model), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def save_embeddings(body: dict) -> dict:
    model = str(body.get("model") or "")
    vecs = body.get("vectors") or {}
    if not isinstance(vecs, dict):
        raise ValueError("vectors must map a key to a base64 vector")
    with _LOCK:
        cur = load_embeddings(model)
        for k, v in list(vecs.items())[:2000]:
            if isinstance(v, str) and len(v) < 20000 and len(str(k)) < 600:
                cur[str(k)] = v
        path = _model_file(model)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cur, f)
        os.replace(path + ".tmp", path)
    return {"ok": True, "count": len(cur)}


def _vec(b64: str) -> list:
    raw = base64.b64decode(b64)
    return list(struct.unpack("<%df" % (len(raw) // 4), raw))


def _region_path(name: str, taste: str = MINE) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:60]
    if not slug:
        raise ValueError("name the region")
    return _tp(taste, "regions", slug + ".md")


def regions(taste: str = MINE) -> list:
    out = []
    d = _tp(taste, "regions")
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if n.endswith(".md"):
            try:
                with open(os.path.join(d, n), encoding="utf-8") as f:
                    r = _parse(f.read())
            except Exception:
                continue
            if r.get("name"):
                out.append({"name": r["name"], "members": r.get("members") or [], "pol": _pol(r.get("pol")),
                            "notes": r.get("notes") or "", "createdAt": r.get("createdAt") or 0})
    return out


def save_region(body: dict) -> dict:
    name = str(body.get("name") or "").strip()[:80]
    path = _region_path(name, taste_name(body.get("taste")))
    if body.get("delete"):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return {"ok": True, "deleted": name}
    members = [m for m in (body.get("members") or []) if isinstance(m, str) and ID_RE.match(m)][:500]
    if not members:
        raise ValueError("a region needs cards in it")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["---", "name: %s" % json.dumps(name, ensure_ascii=False), "members: %s" % json.dumps(members),
             "pol: %d" % _pol(body.get("pol")), "createdAt: %s" % json.dumps(time.time()), "---"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n" + str(body.get("notes") or "").strip() + "\n")
    return {"ok": True, "region": {"name": name, "members": members, "pol": _pol(body.get("pol"))}}


def _near_liked(items: list, model: str, limit: int = 6) -> list:
    """Unmarked cards whose picture sits closest to what the user likes."""
    vecs = load_embeddings(model)
    if not vecs:
        return []
    def key(it):
        img = (it.get("images") or [None])[0]
        return img and img.get("thumb")
    liked = [_vec(vecs[key(it)]) for it in items if (it.get("taste") or {}).get("pol", 0) > 0 and vecs.get(key(it))]
    if not liked:
        return []
    c = [sum(col) / len(liked) for col in zip(*liked)]
    scored = []
    for it in items:
        k, t = key(it), it.get("taste") or {}
        if not k or not vecs.get(k) or t.get("pol") or t.get("tags"):
            continue
        v = _vec(vecs[k])
        scored.append((sum(a * b for a, b in zip(v, c)), it))
    scored.sort(key=lambda x: -x[0])
    return [it["id"].split(":", 1)[1] if it["id"].startswith("e:") else it["title"] for _, it in scored[:limit]]


# ── digest (what agents read) ──────────────────────────────────────────────

def _covers(scope: str, family: str) -> bool:
    if not family or scope == "global":
        return True
    return scope == family or scope == _catalog.kind_of(family)


def _digest_block(family: str, taste: str, title: list, cap: int, near: bool = True,
                  gone: bool = True, empty: str = "Nothing marked yet."):
    """One taste's marks as plain text, and whether it has any that cover the
    family. With a family, only marks whose scope covers it (global, its
    kind, itself)."""
    notes = all_notes(taste)
    tag_score = {}
    liked, disliked, recent = [], [], []
    # a part kept from a reference speaks for itself below, not as a card
    kept = [r for r in parts(taste) if _covers(r["scope"], family) or r["family"] == family]
    part_ids = {r["id"] for r in kept}
    for nid, n in notes.items():
        fam = n.get("family") or (nid.split(":", 1)[1].split("-", 1)[0] if nid.startswith("e:") else "")
        if nid in part_ids:
            pass
        elif n.get("pol") and (not family or fam == family):
            (liked if n["pol"] > 0 else disliked).append(nid.split(":", 1)[1] if nid[0] == "e" else
                                                          "%s (%s)" % (n.get("title") or nid, nid))
        for t in n.get("tags") or []:
            if t.get("pol") and _covers(t.get("scope") or "global", family):
                key = (t["tag"], t.get("scope") or "global")
                tag_score[key] = tag_score.get(key, 0) + t["pol"]
        for r in n.get("regions") or []:
            if r.get("pol") and r.get("tag") and _covers(r.get("scope") or "global", family):
                key = (r["tag"], r.get("scope") or "global")
                tag_score[key] = tag_score.get(key, 0) + r["pol"]
        if (n.get("notes") or "").strip() and (not family or fam == family) and nid not in part_ids:
            recent.append((n.get("updatedAt") or 0, n.get("title") or nid, n["notes"].strip()))
    def fmt(pairs):
        return ", ".join("%s%s" % (t, "" if s == "global" else " (%s)" % s) for (t, s), _ in pairs)
    likes = sorted([kv for kv in tag_score.items() if kv[1] > 0], key=lambda kv: -kv[1])[:20]
    dislikes = sorted([kv for kv in tag_score.items() if kv[1] < 0], key=lambda kv: kv[1])[:20]
    lines = list(title) + ["Marks are scoped: (photo) means it holds for that family only; no scope means everywhere."]
    head = len(lines)
    if likes:
        lines.append("Liked tags: " + fmt(likes))
    if dislikes:
        lines.append("Disliked tags: " + fmt(dislikes))
    def part_line(rows):
        return "; ".join("%s%s from %s" % (("#" + r["tag"]) if r["tag"] else "a part",
                                           (' ("%s")' % r["why"]) if r["why"] else "", json.dumps(r["from"]))
                         for r in rows[:8])
    yes, no = [r for r in kept if r["pol"] > 0], [r for r in kept if r["pol"] < 0]
    if yes:
        lines.append("Parts kept from references (only this part was wanted, the rest was thrown away): "
                     + part_line(yes))
    if no:
        lines.append("Parts turned down on references: " + part_line(no))
    if liked:
        lines.append("Liked cards: " + ", ".join(sorted(liked)[:30]))
    if disliked:
        lines.append("Disliked cards: " + ", ".join(sorted(disliked)[:30]))
    marked = len(lines) > head
    for _, name, text in sorted(recent, reverse=True)[:5]:
        lines.append("Note on %s: %s" % (name, re.sub(r"\s+", " ", text)[:200]))
    for r in regions(taste)[:6]:
        tags = {}
        for m in r["members"]:
            for t in (notes.get(m) or {}).get("tags") or []:
                if (t.get("pol") or 0) >= 0:
                    tags[t["tag"]] = tags.get(t["tag"], 0) + 1
        top = ", ".join(t for t, _ in sorted(tags.items(), key=lambda kv: -kv[1])[:5])
        mood = {1: "liked", -1: "not their taste"}.get(r["pol"], "a group they named")
        lines.append("Region \"%s\" (%s, %d cards%s): e.g. %s" % (
            r["name"], mood, len(r["members"]), "; tags " + top if top else "",
            ", ".join(m.split(":", 1)[1] for m in r["members"][:4])))
    try:
        near_ids = _near_liked(board(taste)["items"], CLIP_MODEL) if near and not family else []
    except Exception:
        near_ids = []
    if near_ids:
        lines.append("Near what they like, not marked yet (worth showing them): " + ", ".join(near_ids))
    removed = [r["slug"] for r in removed_entries()] if gone else []
    if removed:
        lines.append("Removed from the catalog (not a dislike, just not wanted): " + ", ".join(removed[:30]))
    if len(lines) == head:
        lines.append(empty)
    out = "\n".join(lines)
    return out[:cap] + ("\n" if len(out) <= cap else "...\n"), marked


def digest(family: str = "", taste: str = MINE, project: str = "", with_mine: bool = True) -> str:
    """A short plain-text summary of taste for agents. A project that follows
    a brand (or an explicit brand taste) gets the brand first, then the
    user's own taste for where the brand says nothing; otherwise the user's
    own taste alone, as it always was."""
    family = family if family in _catalog.BY_PREFIX else ""
    label = _catalog.BY_PREFIX[family]["label"] if family else ""
    brand = project_brand(project) if project else ""
    if not brand and brand_exists(taste):
        brand = taste
    if not brand:
        return _digest_block(family, MINE, ["# The user's taste%s" % (" for %s" % label if family else "")], 1500)[0]
    b = load_brand(brand)
    title = ["# Brand taste: %s%s (%s)" % (b["name"], " for %s" % label if family else "",
                                          "this project follows it" if project else "a brand")]
    if b["description"].strip():
        title.append("About the brand: " + re.sub(r"\s+", " ", b["description"]).strip()[:400])
    title.append("Where the brand says something below, it wins over the user's own taste.")
    empty = ("The brand has no marks for %s yet: lean on the user's own taste below." % label if family
             else "The brand has nothing marked yet: lean on the user's own taste below.")
    btext, marked = _digest_block(family, brand, title, 1500, gone=False, empty=empty)
    if family and not marked and empty not in btext:
        btext = btext.rstrip("\n") + "\n" + empty + "\n"
    if not with_mine:
        return btext
    mtext, _ = _digest_block(family, MINE, ["# The user's own taste (use only where the brand is silent)"], 900,
                             near=False)
    return btext + mtext


# ── brands ─────────────────────────────────────────────────────────────────
# A brand is a named taste: a client's or product's eye, apart from the
# user's own. A project follows at most one (<project>/.brand.json); a global
# design system may name the brand it belongs to (meta.json "brand"), which
# the new-project wizard uses to preselect it.

def brand_slugs() -> list:
    d = _p("brands")
    return [n for n in sorted(os.listdir(d)) if brand_exists(n)] if os.path.isdir(d) else []


def load_brand(slug: str) -> dict:
    try:
        with open(os.path.join(_brand_dir(slug), "_brand.md"), encoding="utf-8") as f:
            b = _parse(f.read())
    except FileNotFoundError:
        return {}
    return {"slug": slug, "name": str(b.get("name") or slug), "description": b.get("notes") or "",
            "createdAt": b.get("createdAt") or 0}


def _save_brand(slug: str, name: str, description: str, created: float) -> None:
    d = _brand_dir(slug)
    os.makedirs(os.path.join(d, "pins"), exist_ok=True)
    desc = (description or "").strip()
    text = "---\nname: %s\ncreatedAt: %s\n---\n%s" % (json.dumps(name, ensure_ascii=False), json.dumps(created),
                                                    desc + "\n" if desc else "")
    path = os.path.join(d, "_brand.md")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def _count_notes(taste: str) -> int:
    d = _tp(taste, "pins")
    return sum(1 for n in os.listdir(d) if n.endswith(".md")) if os.path.isdir(d) else 0


def _global_ds_metas() -> list:
    try:
        root = S._global_ds_root()
    except Exception:
        return []
    out = []
    for gid in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if gid.startswith("."):
            continue
        try:
            with open(os.path.join(root, gid, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            continue
        if isinstance(meta, dict):
            out.append((gid, meta))
    return out


def _read_brand_file(root: str) -> str:
    if not root:
        return ""
    try:
        with open(os.path.join(root, BRAND_FILE), encoding="utf-8") as f:
            b = str((json.load(f) or {}).get("brand") or "")
    except Exception:
        return ""
    return b if brand_exists(b) else ""


def brand_at(root: str) -> dict:
    """{"brand", "brandName"} for a project folder that follows a brand, else {}."""
    slug = _read_brand_file(root)
    return {"brand": slug, "brandName": load_brand(slug).get("name") or slug} if slug else {}


def write_brand_file(root: str, brand: str) -> None:
    """Point a project folder at a brand ("" or "mine" clears it)."""
    path = os.path.join(root, BRAND_FILE)
    if not brand or brand == MINE:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"brand": brand}, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)


def _project_dir(project: str) -> str:
    if not project:
        return ""
    try:
        return S.resolve_project_root({"project": project})
    except Exception:
        return ""


def project_brand(project: str) -> str:
    """The brand a project follows, or "" (the user's own taste only)."""
    return _read_brand_file(_project_dir(project))


def set_project_brand(project: str, brand) -> dict:
    root = _project_dir(project)
    if not root:
        raise ValueError("no such project %r" % project)
    brand = taste_name(brand)
    write_brand_file(root, brand)
    return {"ok": True, "project": project, "brand": "" if brand == MINE else brand}


def _brand_usage() -> dict:
    """{brand: {"projects": [...], "designSystems": [...]}} that name it."""
    out = {}
    try:
        projects = S._list_projects()
    except Exception:
        projects = []
    for pr in projects:
        b = _read_brand_file(pr.get("path") or "")
        if b:
            out.setdefault(b, {"projects": [], "designSystems": []})["projects"].append(
                {"id": pr["id"], "label": pr.get("label") or pr["id"]})
    for gid, meta in _global_ds_metas():
        b = str(meta.get("brand") or "")
        if brand_exists(b):
            out.setdefault(b, {"projects": [], "designSystems": []})["designSystems"].append(
                {"id": gid, "label": meta.get("label") or gid})
    return out


def list_tastes() -> list:
    usage = _brand_usage()
    out = [{"slug": MINE, "name": "Mine", "brand": False, "description": "", "marks": _count_notes(MINE)}]
    for slug in brand_slugs():
        u = usage.get(slug) or {}
        out.append(dict(load_brand(slug), brand=True, marks=_count_notes(slug),
                        projects=u.get("projects") or [], designSystems=u.get("designSystems") or []))
    return out


def brand_op(body: dict) -> dict:
    """create / rename / describe / delete / restore / link-ds, from the page."""
    op = str(body.get("op") or "")
    with _LOCK:
        if op == "create":
            name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:80]
            if not name:
                raise ValueError("name the brand")
            base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:36] or "brand"
            slug, i = base, 2
            while slug == MINE or os.path.exists(_brand_dir(slug)):
                slug, i = "%s-%d" % (base, i), i + 1
            _save_brand(slug, name, str(body.get("description") or "")[:4000], time.time())
            return {"ok": True, "brand": load_brand(slug)}
        if op == "restore":
            slug = str(body.get("slug") or "")
            tdir = _p(".trash", "brands")
            cands = sorted(n for n in os.listdir(tdir) if n.rsplit("-", 1)[0] == slug) if os.path.isdir(tdir) else []
            if not cands or os.path.exists(_brand_dir(slug)):
                raise ValueError("nothing to restore for brand %r" % slug)
            os.makedirs(_p("brands"), exist_ok=True)
            shutil.move(os.path.join(tdir, cands[-1]), _brand_dir(slug))
            return {"ok": True, "brand": load_brand(slug)}
        slug = taste_name(body.get("slug"))
        if slug == MINE:
            raise ValueError("that is your own taste, not a brand")
        b = load_brand(slug)
        if op == "rename":
            name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:80]
            if not name:
                raise ValueError("name the brand")
            _save_brand(slug, name, b["description"], b["createdAt"])
        elif op == "describe":
            _save_brand(slug, b["name"], str(body.get("description") or "")[:4000], b["createdAt"])
        elif op == "delete":
            dest = _p(".trash", "brands", "%s-%d" % (slug, int(time.time() * 1000)))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(_brand_dir(slug), dest)
            return {"ok": True, "deleted": slug}
        elif op == "link-ds":
            want = {str(x) for x in body.get("designSystems") or []}
            for gid, meta in _global_ds_metas():
                if (gid in want) == (meta.get("brand") == slug):
                    continue
                if gid in want:
                    meta["brand"] = slug
                else:
                    meta.pop("brand", None)
                path = os.path.join(S._global_ds_root(), gid, "meta.json")
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2, ensure_ascii=False)
                    f.write("\n")
                os.replace(path + ".tmp", path)
        else:
            raise ValueError("unknown brand op %r" % op)
    return {"ok": True, "brand": load_brand(slug)}


def fonts_taste(project: str = "") -> str:
    """Which taste GET /__fonts reads for a project: its brand once the brand
    has marked any font, else the user's own (brand first, mine for the gaps)."""
    brand = project_brand(project) if project else ""
    if not brand:
        return MINE
    for nid, n in all_notes(brand).items():
        if nid[:2] in ("f:", "g:") and (n.get("pol") or n.get("tags")):
            return brand
        if any(t.get("pol") and t.get("scope") == "font" for t in n.get("tags") or []):
            return brand
    return MINE


# ── HTTP ───────────────────────────────────────────────────────────────────

def _q(qs, k):
    v = (qs or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def _body(h) -> dict:
    try:
        n = int(h.headers.get("Content-Length", "0") or 0)
    except Exception:
        n = 0
    if n <= 0:
        return {}
    if n > MAX_BODY:
        raise ValueError("body too large")
    return json.loads(h.rfile.read(n).decode("utf-8") or "{}")


def _send_file(h, path: str) -> None:
    _media.send_file(h, path)


def _from_page(h) -> bool:
    return bool(h.headers.get("Origin") or "/editor" in (h.headers.get("Referer") or ""))


def handle_get(h, path: str, qs):
    try:
        if path == "/__catalog/board":
            return h._reply(200, board(_q(qs, "taste")))
        if path == "/__thumb":
            p = thumb(_q(qs, "src"), int(_q(qs, "w") or 480))
            if not p:
                return h._reply(404, {"error": "no such image"})
            return _send_file(h, p)
        if path == "/__taste/pin":
            card_id = _check_id(_q(qs, "id"))
            taste = taste_name(_q(qs, "taste"))
            note = load_note(card_id, taste)
            view = note_view(note) if note else {"id": card_id, "tagsAll": [], "links": []}
            view["backlinks"] = backlinks(card_id, note.get("title") or "", all_notes(taste))
            return h._reply(200, {"ok": True, "note": view})
        if path == "/__taste/brands":
            return h._reply(200, {"ok": True, "tastes": list_tastes()})
        if path == "/__taste/project-brand":
            b = project_brand(_q(qs, "project"))
            return h._reply(200, {"ok": True, "brand": b, "name": load_brand(b).get("name") if b else ""})
        if path == "/__taste/embeddings":
            return h._reply(200, {"ok": True, "vectors": load_embeddings(_q(qs, "model"))})
        if path == "/__taste/digest":
            # never a 400: Caretaker workers and older docs send no project
            data = digest(_q(qs, "family"), _q(qs, "taste"), _q(qs, "project")).encode("utf-8")
            h.send_response(200)
            h.send_header("Content-Type", "text/plain; charset=utf-8")
            h.send_header("Content-Length", str(len(data)))
            h.end_headers()
            h.wfile.write(data)
            return
        m = re.match(r"^/__taste/(file|specimen)/(.+)$", path)
        if m:
            p = resolve_src(path)
            if not p:
                return h._reply(404, {"error": "not found"})
            return _send_file(h, p)
        return h._reply(404, {"error": "unknown taste endpoint"})
    except ValueError as e:
        return h._reply(400, {"error": str(e)})
    except Exception as e:
        return h._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})


def handle_post(h, path: str, qs):
    try:
        if not _from_page(h):
            return h._reply(403, {"error": "taste is changed from the editor page only"})
        body = {} if path == "/__taste/own-file" else _body(h)
        if path == "/__taste/pin":
            return h._reply(200, save_marks(body))
        if path == "/__taste/own":
            return h._reply(200, create_own(body))
        if path == "/__taste/own-file":
            return h._reply(200, create_own_file(h, qs))
        if path == "/__taste/parts":
            return h._reply(200, keep_parts(body))
        if path == "/__taste/remove":
            return h._reply(200, remove_cards(body.get("ids") or []))
        if path == "/__taste/restore":
            return h._reply(200, restore_cards(body.get("ids") or []))
        if path == "/__taste/specimen":
            return h._reply(200, save_specimen(body))
        if path == "/__taste/embeddings":
            return h._reply(200, save_embeddings(body))
        if path == "/__taste/region":
            return h._reply(200, save_region(body))
        if path == "/__taste/brands":
            return h._reply(200, brand_op(body))
        if path == "/__taste/project-brand":
            return h._reply(200, set_project_brand(_q(qs, "project") or str(body.get("project") or ""),
                                                   body.get("brand")))
        return h._reply(404, {"error": "unknown taste endpoint"})
    except ValueError as e:
        return h._reply(400, {"error": str(e)})
    except Exception as e:
        return h._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})


def save_specimen(body: dict) -> dict:
    """A font specimen picture the page drew on a canvas (for the map and checks)."""
    slug = re.sub(r"[^a-z0-9-]+", "-", str(body.get("slug") or "").lower()).strip("-")[:80]
    m = re.match(r"^data:image/png;base64,(.+)$", str(body.get("image") or ""), re.S)
    if not slug or not m:
        raise ValueError("send slug and a PNG data URL")
    data = base64.b64decode(m.group(1))
    if _image_ext(data) != ".png" or len(data) > 4 * 1024 * 1024:
        raise ValueError("not a PNG, or too large")
    os.makedirs(_p("specimens"), exist_ok=True)
    with open(_p("specimens", slug + ".png"), "wb") as f:
        f.write(data)
    return {"ok": True, "src": "/__taste/specimen/%s.png" % slug}

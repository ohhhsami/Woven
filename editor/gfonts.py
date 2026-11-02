"""Google Fonts on the catalog board.

Fonts are one kind of vibe card. Installed families come from the workspace
font library; Google Fonts adds discovery: the families Google lists, with
their metadata (category, axes, designers, when added, trending rank, and
per-weight thickness / width / slant numbers the taste map can use as axes)
and their written description from the google/fonts repository.

  GET  /__gfonts/meta?sort=trending|newest|popular&limit=&q=&cat=
  GET  /__gfonts/about?family=
  POST /__gfonts/install {family}       page only: downloads the latin files
                                        into the workspace font library

Everything fetched is cached under <workspace>/.cache/gfonts/ (the list for a
day, descriptions until removed); a failed fetch falls back to the cache.

Bound to serve.py at import (first binder wins, like caretaker.bind).
"""
from __future__ import annotations

import html as _html
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

S = None

META_URL = "https://fonts.google.com/metadata/fonts"
ABOUT_URL = "https://raw.githubusercontent.com/google/fonts/main/%s/%s/DESCRIPTION.en_us.html"
CSS2_URL = "https://fonts.googleapis.com/css2?family=%s&display=swap"
LICENCES = {"ofl": "SIL Open Font License 1.1", "apache": "Apache License 2.0", "ufl": "Ubuntu Font Licence 1.0"}
CATS = {"Sans Serif": "sans", "Serif": "serif", "Monospace": "mono", "Handwriting": "script"}
# Google answers woff2 to a current browser.
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
META_TTL = 24 * 3600

_LOCK = threading.Lock()
_MEM = {}


def bind(serve_module) -> None:
    global S
    if S is None:
        S = serve_module
    return ""


def _cache(*parts) -> str:
    return os.path.join(S.WORKSPACE_DIR or S.INSTALL_ROOT, ".cache", "gfonts", *parts)


def _get(url: str, limit: int = 40 * 1024 * 1024) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response too large")
    return data


def _slim(f: dict) -> dict:
    fonts = f.get("fonts") or {}
    weights = sorted({int(k.rstrip("i")) for k in fonts if k.rstrip("i").isdigit()})
    m = fonts.get("400") or (next(iter(fonts.values())) if fonts else {}) or {}
    return {"family": f.get("family"), "category": f.get("category") or "", "stroke": f.get("stroke") or "",
            "classifications": f.get("classifications") or [], "designers": f.get("designers") or [],
            "dateAdded": f.get("dateAdded") or "", "lastModified": f.get("lastModified") or "",
            "popularity": f.get("popularity") or 0, "trending": f.get("trending") or 0,
            "weights": weights, "hasItalic": any(k.endswith("i") for k in fonts),
            "axes": [{"tag": a.get("tag"), "min": a.get("min"), "max": a.get("max")} for a in f.get("axes") or []],
            "metrics": {"thickness": m.get("thickness"), "width": m.get("width"), "slant": m.get("slant")},
            "isNoto": bool(f.get("isNoto")), "subsets": f.get("subsets") or []}


def metadata(fresh: bool = False) -> dict:
    """{fetchedAt, families: [slim rows]}; cached for a day, stale on failure."""
    path = _cache("metadata.json")
    with _LOCK:
        cur = _MEM.get("meta")
        if cur is None:
            try:
                with open(path, encoding="utf-8") as fh:
                    cur = json.load(fh)
            except Exception:
                cur = None
        if cur and not fresh and time.time() - float(cur.get("fetchedAt") or 0) < META_TTL:
            _MEM["meta"] = cur
            return cur
        try:
            raw = _get(META_URL).decode("utf-8")
            data = json.loads(raw[raw.index("{"):])
            cur = {"fetchedAt": time.time(), "families": [_slim(f) for f in data.get("familyMetadataList") or []]}
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(cur, fh)
            os.replace(path + ".tmp", path)
        except Exception as e:
            if not cur:
                raise ValueError("could not reach Google Fonts: %s" % e)
        _MEM["meta"] = cur
        return cur


def find(family: str) -> dict:
    for f in metadata()["families"]:
        if (f["family"] or "").lower() == (family or "").strip().lower():
            return f
    raise ValueError("Google Fonts has no family %r" % family)


def listing(sort: str = "trending", limit: int = 60, q: str = "", cat: str = "") -> list:
    rows = metadata()["families"]
    q = (q or "").strip().lower()
    if q:
        rows = [f for f in rows if q in (f["family"] or "").lower()
                or any(q in d.lower() for d in f["designers"])]
    else:
        rows = [f for f in rows if not f["isNoto"]]
    if cat:
        rows = [f for f in rows if CATS.get(f["category"], f["category"].lower()) == cat or f["category"] == cat]
    if sort == "newest":
        rows = sorted(rows, key=lambda f: f["dateAdded"] or "", reverse=True)
    elif sort == "popular":
        rows = sorted(rows, key=lambda f: f["popularity"] or 10 ** 6)
    else:
        rows = sorted(rows, key=lambda f: f["trending"] or 10 ** 6)
    # One card per superfamily: "Redaction 10" ... "Redaction 100" are cuts of Redaction.
    out, seen = [], set()
    for f in rows:
        base = re.sub(r"\s+[A-Z]{2,3}\b.*$", "", re.sub(r"\s+\d+$", "", f["family"] or ""))
        if base in seen and not q:
            continue
        seen.add(base)
        out.append(f)
    return out[:max(1, min(int(limit or 60), 300))]


def _dir_name(family: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (family or "").lower())


def about(family: str) -> dict:
    """{text, licence, licenceKey} from the family's DESCRIPTION in google/fonts."""
    d = _dir_name(family)
    if not d:
        raise ValueError("no family")
    path = _cache("about", d + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        pass
    for lic in ("ofl", "apache", "ufl"):
        try:
            raw = _get(ABOUT_URL % (lic, d), 512 * 1024).decode("utf-8", "replace")
        except Exception:
            continue
        text = re.sub(r"</p>|<br\s*/?>", "\n", raw, flags=re.I)
        text = _html.unescape(re.sub(r"<[^>]+>", "", text))
        text = "\n".join(re.sub(r"\s+", " ", p).strip() for p in text.split("\n"))
        text = re.sub(r"\n{2,}", "\n", text).strip()
        out = {"text": text[:3000], "licence": LICENCES[lic], "licenceKey": lic}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(out, fh)
        return out
    return {"text": "", "licence": "", "licenceKey": ""}


def _axis_spec(f: dict) -> str:
    wght = next((a for a in f["axes"] if a["tag"] == "wght"), None)
    if wght:
        rng = "%d..%d" % (int(wght["min"]), int(wght["max"]))
        return "ital,wght@0,%s;1,%s" % (rng, rng) if f["hasItalic"] else "wght@%s" % rng
    ws = f["weights"] or [400]
    if f["hasItalic"]:
        return "ital,wght@" + ";".join(["0,%d" % w for w in ws] + ["1,%d" % w for w in ws])
    return "wght@" + ";".join(str(w) for w in ws)


def _faces(css: str) -> list:
    """[(style, weight, url)] for the latin subset of a css2 stylesheet."""
    out, seen = [], set()
    for m in re.finditer(r"/\*\s*([\w-]+)\s*\*/\s*@font-face\s*\{([^}]*)\}", css):
        if m.group(1) != "latin":
            continue
        body = m.group(2)
        style = (re.search(r"font-style:\s*(\w+)", body) or [None, "normal"])[1]
        weight = (re.search(r"font-weight:\s*([\d ]+);", body) or [None, "400"])[1].strip()
        url = re.search(r"url\(([^)]+)\)", body)
        if url and (style, weight) not in seen:
            seen.add((style, weight))
            out.append((style, weight, url.group(1).strip("'\"")))
    return out


def install(family: str) -> dict:
    """Download a Google Fonts family (latin) into the workspace font library."""
    f = find(family)
    fonts_dir = S._global_fonts_dir()
    slug = S._font_slug(f["family"])
    rows = S._read_fonts_manifest(fonts_dir)
    if slug in rows:
        return {"ok": True, "slug": slug, "already": True}
    css = _get(CSS2_URL % (urllib.parse.quote(f["family"]).replace("%20", "+") + ":" + _axis_spec(f)),
               2 * 1024 * 1024).decode("utf-8")
    faces = _faces(css)
    if not faces:
        raise ValueError("Google Fonts sent no latin files for %s" % f["family"])
    os.makedirs(fonts_dir, exist_ok=True)
    rows_faces = []
    for style, weight, url in faces:
        data = _get(url, 8 * 1024 * 1024)
        ext = ".woff2" if data[:4] == b"wOF2" else ".ttf"
        name = "%s--%s%s%s" % (slug, weight.replace(" ", "-"), "-i" if style == "italic" else "", ext)
        with open(os.path.join(fonts_dir, name), "wb") as fh:
            fh.write(data)
        rows_faces.append({"file": name, "weight": weight, "style": style, "stretch": "100%"})
    info = about(f["family"])
    cat = CATS.get(f["category"]) or ("serif" if "Serif" in (f["stroke"] or "") and "Sans" not in f["stroke"] else "sans")
    roles = ["display"] if f["category"] in ("Display", "Handwriting") else (["mono"] if cat == "mono" else ["display", "text"])
    first = (info.get("text") or "").split(". ")[0][:200]
    rows[slug] = {"family": f["family"], "cat": cat, "roles": roles, "faces": rows_faces, "file": rows_faces[0]["file"],
                  "note": ("From Google Fonts. Licence: %s. %s" % (info.get("licence") or "open", first)).strip()[:400]}
    with open(os.path.join(fonts_dir, "fonts.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)
    os.replace(os.path.join(fonts_dir, "fonts.json.tmp"), os.path.join(fonts_dir, "fonts.json"))
    S._rebuild_fontface_css(fonts_dir, rows)
    try:   # marks made on the Google card follow the family into the library
        S._taste.rename_card("g:" + f["family"], "f:" + slug)
    except Exception:
        pass
    return {"ok": True, "slug": slug, "faces": len(rows_faces)}


def _q(qs, k):
    v = (qs or {}).get(k)
    return (v[0] if isinstance(v, list) else v) or ""


def handle_get(h, path: str, qs):
    try:
        if path == "/__gfonts/meta":
            m = metadata()
            return h._reply(200, {"ok": True, "fetchedAt": m["fetchedAt"],
                                  "families": listing(_q(qs, "sort") or "trending", int(_q(qs, "limit") or 60),
                                                      _q(qs, "q"), _q(qs, "cat"))})
        if path == "/__gfonts/about":
            return h._reply(200, dict(about(_q(qs, "family")), ok=True))
        return h._reply(404, {"error": "unknown endpoint"})
    except ValueError as e:
        return h._reply(502, {"error": str(e)})
    except Exception as e:
        return h._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})


def handle_post(h, path: str, qs):
    try:
        if not bool(h.headers.get("Origin") or "/editor" in (h.headers.get("Referer") or "")):
            return h._reply(403, {"error": "fonts are added from the editor page"})
        n = int(h.headers.get("Content-Length", "0") or 0)
        body = json.loads(h.rfile.read(n).decode("utf-8") or "{}") if 0 < n < 65536 else {}
        if path == "/__gfonts/install":
            return h._reply(200, install(str(body.get("family") or "")))
        return h._reply(404, {"error": "unknown endpoint"})
    except ValueError as e:
        return h._reply(400, {"error": str(e)})
    except Exception as e:
        return h._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})

#!/usr/bin/env python3
"""
Build per-library index.json files by SCANNING the per-entry source files in
catalog/<prefix>-*.md (these are the source of truth).

Output (one per library):
  docs/research/photography-catalog.index.json
  docs/research/illustration-catalog.index.json
  docs/research/material-catalog.index.json

Each index contains:
  - version, library, totalEntries
  - decisionTree: {prototypeSlug: {default, alternatives[]}}
    (built from each entry's pairsPrototypes field - first entry to claim a
     slug is the default; subsequent entries become alternatives)
  - entries: {styleId|materialId: {name, category, family, oneLine, roleAffinity,
              notForUseWhen, pairsPrototypes, sourceFile}}
    (sourceFile is a path string the orchestrator/drawer reads at dispatch)

Per-entry files are at catalog/<prefix>-<entryId>.md with YAML
frontmatter. This script ONLY reads those - no big library file is
consulted.

(The folder was renamed from prototype/ → catalog/ in the
"Split prototype/ → catalog/" commit. Library entries live in
catalog/; skill-detail files - step-*, scene-addendum-details,
gallery-html, demo-dock, etc. - live in prototype/ and are NOT scanned
by this script.)

Run after editing any catalog/<prefix>-*.md file:
    python3 scripts/build-catalog-indexes.py
"""

import json
import os
import re
import sys
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG_DIR = os.path.join(ROOT, "catalog")

# Which families get an index, and under which id key, comes from the shared
# family table in editor/catalog.py.
sys.path.insert(0, os.path.join(ROOT, "editor"))
import catalog as _catalog  # noqa: E402

LIBS = _catalog.index_specs()

# Emitted into the motion-scene index only. The researcher reads the index and
# nothing else in the dispatch hot path, so the distinction between a POSITION
# VARIABLE and the TRANSPORT that produces it has to live here or it does not
# exist for the agent that needs it.
#
# Bug history: a nine-scene museum film committed binding=self, then ruled out
# all seven scroll-driven techniques with "require scroll runway - structurally
# unavailable, not rejected on taste", and shipped a wheel-advanced slideshow of
# nine separately-generated clips. Its own art-direction contract had asked for
# "descent through darkness, NOT cutting" and "not a slideshow". The scrub was
# both reachable and MORE compliant; the rule-out was an artefact of this
# metadata being missing from the index.
BINDING_MODEL = OrderedDict([
    ("summary",
     "`binding` names a technique's canonical input ADAPTER. It is not a "
     "prerequisite. A scrub is video.pause() plus currentTime = f(progress) plus "
     "a damped pursuit; it needs exactly one thing, a monotonic progress "
     "variable. WHERE that variable comes from is an adapter detail. Any "
     "transport listed in producesProgress can drive any technique whose binding "
     "is scroll-progress or pointer-x."),
    ("producesProgress", OrderedDict([
        ("scroll-progress", "Host scroll offset over a pinned runway: progress = -rect.top / (rect.height - innerHeight)."),
        ("wheel-step", "A wheel/swipe accumulator. TWO valid readings, both legitimate progress sources. (a) CONTINUOUS - map raw accumulated delta straight onto progress; no runway needed. (b) STEPPED-SCRUB - each discrete step sets a WAYPOINT target and a damped pursuit (current += (target-current)*0.06 per rAF) walks currentTime to it, so one flick reads as one authored move along a continuous timeline. Reading (b) is what a linear authored film wants, and scroll-scrub-journey already documents it when it says its waypoints 'become the page's section anchors'. A stepped input does NOT imply stepped media."),
        ("pointer-x", "Pointer position normalised across the viewport."),
        ("scroll-velocity", "Rate of change of scroll offset; drives playbackRate, not currentTime."),
        ("user-gesture", "One-shot trigger. NOT a progress source - gates a play-once or an entrance only."),
        ("hover", "Boolean. Not a progress source."),
        ("none", "Autonomous or time-driven. Not a progress source."),
    ])),
    ("invalidRuleOuts", [
        "\"requires scroll runway\" / \"no runway exists\" / \"structurally unavailable\" applied to a scroll-progress technique because the piece is binding=self. Under binding=self the wheel accumulator IS the progress source - see producesProgress['wheel-step'].",
        "\"the id starts with scroll- so it needs scroll\". Ids name the canonical adapter, not a requirement.",
        "\"category is scroll-driven and this piece does not scroll\". The same error one level up.",
    ]),
    ("validRuleOuts", [
        "The technique's own notForUseWhen clause bites - quote it verbatim.",
        "A binding art-direction contract clause forbids it - quote it verbatim. Note a clause about POINTER reactivity does not reach a wheel-driven or scroll-driven scrub; those are different inputs.",
        "The asset cannot support seeking and cannot be re-encoded - see seekability.",
    ]),
    ("seekability",
     "The one real engineering gate on any scrub, and it is ALREADY SOLVED - do "
     "not hand-roll a parallel fix. Generated-video routes return web-delivery "
     "encodes at GOP ~64, so a seek snaps to the nearest keyframe ~2.7s away and "
     "the scrub reads as broken however good the generated motion is. Keyframe "
     "density is a property of the provider's ENCODER and cannot be prompted "
     "for. The sanctioned path: pass `options.scrub: true` in the "
     "/__asset_generate request for every technique whose binding writes "
     "currentTime, then VERIFY the `scrubGop` echoed in the reply is <= 12 "
     "before composing the scene. A `scrubGop` of null means ffmpeg is missing - "
     "say so and downgrade to a non-scrub sibling rather than shipping a "
     "snapping scrub. See ms-scene-composer step 5b. For assets ALREADY on disk "
     "from an earlier run, the same fix is a local `ffmpeg -g 12` re-encode - no "
     "regeneration, no provider spend. Verify either with `ffprobe "
     "-select_streams v:0 -show_entries frame=key_frame`. If it still judders, "
     "the library's own named substitute is scroll-sequence-frames (preloaded "
     "stills drawn to a canvas)."),
])


def parse_frontmatter(text):
    """Parse YAML frontmatter between leading --- ... --- markers. Returns dict."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not m:
        return {}
    body = m.group(1)
    result = {}
    for line in body.split("\n"):
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1]
            result[key] = [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()]
        elif val.startswith('"') and val.endswith('"'):
            result[key] = val[1:-1]
        elif val.startswith("'") and val.endswith("'"):
            result[key] = val[1:-1]
        else:
            result[key] = val
    return result


def parse_oneline_summary(text):
    """Extract the first non-empty paragraph after the H1 title."""
    text2 = re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, count=1, flags=re.DOTALL)
    m = re.search(r"^#\s+.+?\n", text2, re.MULTILINE)
    if not m:
        return ""
    after = text2[m.end():]
    for chunk in after.split("\n\n"):
        chunk = chunk.strip()
        if chunk and not chunk.startswith("#") and not chunk.startswith("<!--"):
            return chunk.split("\n")[0]
    return ""


def role_affinity_from_category(prefix, category):
    """Derive roleAffinity from category for photo entries (illustration uses explicit role; materials skip)."""
    if not category:
        return []
    if prefix == "photo":
        cat = category.lower()
        if "editorial" in cat or "fashion" in cat:
            return ["hero", "section"]
        if cat == "product":
            return ["product"]
        if cat == "food":
            return ["food"]
        if cat == "documentary":
            return ["hero", "section", "portrait"]
        if cat == "street":
            return ["hero", "section"]
        if cat in ("conceptual", "fine-art"):
            return ["hero", "bg"]
        if cat == "lifestyle":
            return ["hero", "section", "portrait"]
        return ["hero", "section"]
    return []


def build_index(lib):
    prefix = lib["prefix"]
    id_key = lib["id_key"]
    entries = OrderedDict()
    decision_tree = OrderedDict()

    files = sorted(f for f in os.listdir(CATALOG_DIR) if f.startswith(prefix + "-") and f.endswith(".md"))

    for fname in files:
        path = os.path.join(CATALOG_DIR, fname)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        fm = parse_frontmatter(text)
        eid = fm.get(id_key)
        if not eid:
            continue

        entry = OrderedDict()
        entry["name"] = fm.get("name", "")
        if fm.get("category"):
            entry["category"] = fm["category"]
        if fm.get("family"):
            entry["family"] = fm["family"]
        if fm.get("surfaceFinish"):
            entry["surfaceFinish"] = fm["surfaceFinish"]
        # material scope axis: object (per-element, default) | medium (whole-frame
        # process - subsumes live render slots) | both. fxStack = ordered live
        # fx-engine ids (editor/tools/_shared/fx.js) that express the material as a
        # composite stack; the drawer attaches starting params at dispatch.
        if prefix == "material":
            entry["scope"] = fm.get("scope", "object")
            if fm.get("fxStack"):
                entry["fxStack"] = fm["fxStack"]
        # shader-family stack metadata (the source/filter + blend + layer contract)
        for k in ("defaultBlend", "animated", "needsSource", "stackable"):
            if fm.get(k):
                entry[k] = fm[k]
        if fm.get("era"):
            entry["era"] = fm["era"]
        if fm.get("subCategory"):
            entry["subCategory"] = fm["subCategory"]
        # `binding` names a technique's canonical INPUT ADAPTER - never a
        # prerequisite. It MUST reach the index: the researcher reads only the
        # index in the dispatch hot path, so when this field is absent the
        # `scroll-` id prefix becomes the de-facto binding declaration and every
        # scrub technique gets ruled out as "structurally unreachable" the moment
        # the piece is not scroll-bound. See BINDING_MODEL below.
        if fm.get("binding"):
            entry["binding"] = fm["binding"]
        if fm.get("role"):
            role_val = fm["role"]
            entry["role"] = role_val
            entry["roleAffinity"] = [role_val] if isinstance(role_val, str) else role_val
        else:
            ra = role_affinity_from_category(prefix, fm.get("category", ""))
            if ra:
                entry["roleAffinity"] = ra

        one_line = parse_oneline_summary(text)
        if one_line:
            entry["oneLine"] = one_line

        if fm.get("notForUseWhen"):
            entry["notForUseWhen"] = fm["notForUseWhen"]

        pairs = fm.get("pairsPrototypes", [])
        if pairs:
            entry["pairsPrototypes"] = pairs

        entry["sourceFile"] = f"catalog/{fname}"

        entries[eid] = entry

        for slug in pairs:
            slug = slug.strip().strip("`")
            if not slug:
                continue
            if slug not in decision_tree:
                decision_tree[slug] = OrderedDict([("default", eid), ("alternatives", [])])
            else:
                if eid != decision_tree[slug]["default"] and eid not in decision_tree[slug]["alternatives"]:
                    decision_tree[slug]["alternatives"].append(eid)

    out = OrderedDict()
    out["version"] = "2.0"
    out["library"] = lib["name"]
    out["sourceDir"] = "catalog/"
    out["totalEntries"] = len(entries)
    if lib["prefix"] == "motion":
        out["bindingModel"] = BINDING_MODEL
    out["decisionTree"] = decision_tree
    out["entries"] = entries

    out_path = os.path.join(ROOT, lib["out"])
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    size_kb = os.path.getsize(out_path) / 1024
    print(f"[{lib['name']}] {len(entries)} entries, decisionTree={len(decision_tree)} slugs → {os.path.basename(out_path)} ({size_kb:.1f}KB)")


def main():
    for lib in LIBS:
        build_index(lib)
    print(f"\nIndexes regenerated by scanning {os.path.relpath(CATALOG_DIR, ROOT)}/ - per-entry files are the source of truth.")


if __name__ == "__main__":
    main()

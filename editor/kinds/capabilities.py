"""editor/kinds/capabilities.py - single source of truth for "what this app can do".

The problem this solves: when a user asks an agent "do you have <X>?", today
the agent answers from whatever happens to be in its context window. If the
capability is real (e.g. Quiver AI image-gen, the visual-orchestrator subagent,
the /commit endpoint) but wasn't in the agent's preamble, the agent says "no"
incorrectly. This is the same shape as the kinds-registry problem: the app
HAS the capability, the agent just doesn't know.

This module aggregates four sources into a single CAPABILITIES dict the agent
can consult (via `GET /__capabilities`) or that's summarised into every spawn
preamble:

  1. Image-gen providers + their models  - read from prompts/media-models.js
  2. Subagent drawers (raster-foreground, vector-icon, lottie, …) - read from
     .claude/agents/*.md frontmatter
  3. Daemon endpoints + their purposes
  4. Node kinds - from kinds/registry.py (already canonical)

The agent is told at spawn: "Before saying you don't have a capability, check
/__capabilities - it's authoritative."
"""
from __future__ import annotations
import json
import os
import re
from typing import Any, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_EDITOR_DIR = os.path.dirname(_HERE)
_PROTOCOL_ROOT = os.path.dirname(_EDITOR_DIR)


def _editor_import(module: str = "serve"):
    """Import a top-level editor/ module (serve by default) with _EDITOR_DIR
    on sys.path. Deliberately lazy - call it inside functions, never at module
    load: serve imports this package back (see the recursion note in
    _live_provider_availability), and tests import kinds.* without the daemon
    present."""
    import sys
    import importlib
    if _EDITOR_DIR not in sys.path:
        sys.path.insert(0, _EDITOR_DIR)
    return importlib.import_module(module)


# ── 1. Image-gen providers + skills ── parsed from prompts/media-models.js ──
# media-models.js is a JS file the frontend loads synchronously. We parse it
# with regexes (not a JS interpreter) to avoid runtime dependency on node.
# If the parse breaks because the file shape changes, the test below
# (get_capabilities()['providers']) will return empty; that's the signal to
# update the regex.

_MEDIA_MODELS_PATH = os.path.join(_EDITOR_DIR, "prompts", "media-models.js")

def _parse_media_models() -> dict:
    out = {"providers": [], "skills": [], "imageModels": [], "textModels": [],
           "videoModels": [], "models3d": [], "audioModels": [],
           "defaultImageModel": None}
    if not os.path.isfile(_MEDIA_MODELS_PATH):
        return out
    try:
        with open(_MEDIA_MODELS_PATH, "r", encoding="utf-8") as f:
            src = f.read()
    except Exception:
        return out

    # Providers: each is a block `{ id: "...", label: "...", hint: "...", docsUrl: "..." }`
    # inside the PROVIDERS object. We extract id+label+hint+docsUrl+integrated.
    provider_block_re = re.compile(
        r"id:\s*\"([^\"]+)\"[,\s]+label:\s*\"([^\"]+)\"[^}]*?"
        r"(?:hint:\s*\"([^\"]*)\")?[^}]*?"
        r"(?:docsUrl:\s*\"([^\"]+)\")?[^}]*?"
        r"(?:integrated:\s*(true|false))?",
        re.DOTALL,
    )
    seen_provider_ids = set()
    # First scan: just inside PROVIDERS section
    provider_section = re.search(r"const\s+PROVIDERS\s*=\s*\{(.+?)\n\s*\};", src, re.DOTALL)
    if provider_section:
        section_src = provider_section.group(1)
        for m in provider_block_re.finditer(section_src):
            pid, label, hint, docs, integ = m.group(1), m.group(2), m.group(3) or "", m.group(4) or "", m.group(5) or ""
            if pid in seen_provider_ids: continue
            seen_provider_ids.add(pid)
            out["providers"].append({
                "id":         pid,
                "label":      label,
                "hint":       hint,
                "docsUrl":    docs,
                "integrated": (integ == "true") if integ else None,
            })

    # Model rows: `{ id: "...", provider: "...", label: "...", hint: "...",
    #                caps: [...], integrated: ..., variantOf?: "..." }`
    # Scanned PER CATALOG ARRAY, not globally: one global sweep dumped every
    # video / 3d / audio row into imageModels, which left the daemon with no way
    # to tell an agent what it may pick for a given capability. The preamble's
    # model-catalog block is built from these lists, so a family that isn't
    # parsed here is a family agents can only reach by guessing an id.
    model_row_re = re.compile(
        r"\{\s*id:\s*\"([^\"]+)\"\s*,\s*provider:\s*\"([^\"]+)\"\s*,\s*label:\s*\"([^\"]+)\"\s*,"
        r"[^}]*?caps:\s*\[([^\]]*)\][^}]*?(?:integrated:\s*(true|false))?[^}]*?\}",
        re.DOTALL,
    )
    for const_name, out_key in (("IMAGE_MODELS", "imageModels"),
                                ("TEXT_MODELS",  "textModels"),
                                ("VIDEO_MODELS", "videoModels"),
                                ("MODELS_3D",    "models3d"),
                                ("AUDIO_MODELS", "audioModels")):
        out.setdefault(out_key, [])
        sect = re.search(r"const\s+" + const_name + r"\s*=\s*\[(.+?)\n\s*\];", src, re.DOTALL)
        if not sect:
            continue
        seen_model_ids = set()
        for m in model_row_re.finditer(sect.group(1)):
            mid, prov, label, caps_str = m.group(1), m.group(2), m.group(3), m.group(4)
            # group(5) never fires - the lazy [^}]*? before it eats the field -
            # so `integrated` read None for EVERY row and nothing could be
            # filtered on it. Search the matched row text instead, same as
            # `default` and `variantOf` below.
            _ig = re.search(r"integrated:\s*(true|false)", m.group(0))
            integ = _ig.group(1) if _ig else ""
            if mid in seen_model_ids: continue
            seen_model_ids.add(mid)
            caps = [c.strip().strip('"') for c in caps_str.split(",") if c.strip()]
            # `default: true` marks the catalog's own default for that family.
            is_default = bool(re.search(r"default:\s*true", m.group(0)))
            # `light: true` marks a provider's fastest, cheapest image model
            # (quick previews such as the direction card's mockups).
            is_light = bool(re.search(r"light:\s*true", m.group(0)))
            _vo = re.search(r"variantOf:\s*\"([^\"]+)\"", m.group(0))
            out[out_key].append({
                "id":         mid,
                "provider":   prov,
                "label":      label,
                "caps":       caps,
                "integrated": (integ == "true") if integ else None,
                "default":    is_default,
                "light":      is_light,
                "variantOf":  _vo.group(1) if _vo else None,
            })
            # Surface the image default so agents read it here instead of
            # guessing one.
            if (out_key == "imageModels" and is_default
                    and not out.get("defaultImageModel")
                    and any(c in caps for c in ("t2i", "i2i", "inpaint"))):
                out["defaultImageModel"] = {"id": mid, "provider": prov}

    # Fallback: if no model carried `default: true` (parser miss / config drift),
    # mirror the daemon's own dispatch default (model = model or "gpt-image-2")
    # so the field is never null and agents never have to guess.
    if not out.get("defaultImageModel") and out["imageModels"]:
        _pref = next((im for im in out["imageModels"] if im["id"] == "gpt-image-2"), None) \
                or next((im for im in out["imageModels"] if im.get("integrated")), None) \
                or out["imageModels"][0]
        out["defaultImageModel"] = {"id": _pref["id"], "provider": _pref["provider"]}

    # Skills: EVERY entry in the `const SKILLS = [ ... ];` array. Membership in
    # the SKILLS array IS the definition - no heuristic filter here, and do not
    # re-filter downstream. Each object's block is sliced by `id:` position so
    # label/hint/output/pathway are captured even past long inline comments.
    skills_section = re.search(r"const\s+SKILLS\s*=\s*\[(.+?)\n\s*\];", src, re.DOTALL)
    if skills_section:
        sect = skills_section.group(1)
        id_positions = [(im.start(), im.group(1))
                        for im in re.finditer(r'^\s*id:\s*"([^"]+)"', sect, re.M)]
        for i, (pos, sid) in enumerate(id_positions):
            end = id_positions[i + 1][0] if i + 1 < len(id_positions) else len(sect)
            block = sect[pos:end]

            def _field(key, _b=block):
                fm = re.search(key + r':\s*"([^"]*)"', _b)
                return fm.group(1) if fm else ""

            out["skills"].append({
                "id":      sid,
                "label":   _field("label"),
                "hint":    _field("hint"),
                "output":  _field("output"),
                "pathway": _field("pathway"),
            })

    return out


# ── 2. Subagent drawers ── scanned from .claude/agents/*.md frontmatter ──

def _scan_subagents() -> list:
    """Walk .claude/agents/*.md, extract `name:` + `description:` from frontmatter."""
    out = []
    agents_dir = os.path.join(_PROTOCOL_ROOT, ".claude", "agents")
    if not os.path.isdir(agents_dir):
        return out
    for fn in sorted(os.listdir(agents_dir)):
        if not fn.endswith(".md"): continue
        path = os.path.join(agents_dir, fn)
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read(2000)        # first 2KB enough for frontmatter
        except Exception:
            continue
        # YAML-ish frontmatter between two `---` lines
        fm_match = re.match(r"^---\s*\n(.+?)\n---", text, re.DOTALL)
        if not fm_match:
            continue
        fm = fm_match.group(1)
        name_m = re.search(r"^name:\s*(.+?)$", fm, re.MULTILINE)
        desc_m = re.search(r"^description:\s*(.+?)(?:\n[a-z]+:|\Z)", fm, re.MULTILINE | re.DOTALL)
        tools_m = re.search(r"^tools:\s*(.+?)$", fm, re.MULTILINE)
        if not name_m: continue
        name = name_m.group(1).strip()
        desc = (desc_m.group(1) if desc_m else "").strip().replace("\n", " ")[:300]
        tools = (tools_m.group(1) if tools_m else "").strip()
        out.append({"name": name, "description": desc, "tools": tools, "file": f".claude/agents/{fn}"})
    return out


# ── 3. Daemon HTTP endpoints (curated; the actual list is in serve.py routing) ──

def _daemon_endpoints() -> list:
    return [
        {"method": "GET",  "path": "/__direction_previews", "purpose": "How the direction card previews each option: {mode: generate, provider, model} (the light image model to use) or {mode: recolor, reason}"},
        {"method": "GET",  "path": "/__healthz",            "purpose": "Liveness probe - lockless, <5ms"},
        {"method": "GET",  "path": "/__workspace",          "purpose": "Workspace mode + default project id"},
        {"method": "GET",  "path": "/__projects",           "purpose": "Enumerate every project"},
        {"method": "POST", "path": "/__projects/new",       "purpose": "Scaffold a new project"},
        {"method": "GET",  "path": "/__workflow",           "purpose": "Get the canvas (nodes + edges + projections)"},
        {"method": "POST", "path": "/__workflow",           "purpose": "Save the canvas (full or partial)"},
        {"method": "POST", "path": "/__workflow/nodes/add",  "purpose": "Race-safe APPEND of nodes+edges (no full-graph rewrite) - e.g. an agent dropping a 'Design materials' section + palette/type/image nodes onto the canvas mid-build. Body {addNodes:[...], addEdges:[...]}. OVERLAP AVOIDANCE: add \"placement\":\"below\"|\"right\"|\"anchor\" (+ \"anchorId\":\"<node id>\" for anchor) and send your batch in RELATIVE coords (your own layout around 0,0) - the daemon resolves an origin against the live graph and translates the whole batch so it never lands on existing nodes. Omit placement to write absolute x/y verbatim (legacy)."},
        {"method": "GET",  "path": "/__workflow/events",    "purpose": "SSE stream: workflow-changed / asset-changed events"},
        {"method": "POST", "path": "/__workflow/node/<id>/run",    "purpose": "Dispatch one node (skill/agent)"},
        {"method": "POST", "path": "/__workflow/node/<id>/status", "purpose": "Patch runStatus/text on a node"},
        {"method": "POST", "path": "/__workflow/node/<id>/commit", "purpose": "Atomic producer commit - outputs + files + status, all-or-nothing"},
        {"method": "POST", "path": "/__run",                "purpose": "Spawn an agent subprocess (freeform / per-node)"},
        {"method": "GET",  "path": "/__runs",               "purpose": "Enumerate active + recent runs"},
        {"method": "GET",  "path": "/__stream?runId=<id>",  "purpose": "SSE stream of agent events"},
        {"method": "POST", "path": "/__run/<id>/stop",      "purpose": "Stop a running agent (SIGTERM)"},
        {"method": "POST", "path": "/__run/<id>/resume",    "purpose": "Respawn a stopped agent with --resume sessionId (preserves conversation)"},
        {"method": "GET",  "path": "/__kinds/registry",     "purpose": "Per-kind contracts: inputs, outputs, dispatch, fanOut"},
        {"method": "GET",  "path": "/__kinds/reconcile",    "purpose": "Drift detection across workflow.json vs disk"},
        {"method": "GET",  "path": "/__qa/resolve",         "purpose": "Resolve a baked node OR a composed page to the daemon-served runtime URL (node=<id> | page=<slug|path>)"},
        {"method": "GET",  "path": "/__qa/guide",           "purpose": "How to run /__qa/run by hand: the targets (page, node, the canvas), the camera mock, every verdict and judge= (plain text)"},
        {"method": "GET",  "path": "/__qa/run",             "purpose": "VERIFY VISUAL WORK - THE PRIMARY verification path (drives real Chrome via Playwright inside the daemon; needs NO preview/chrome MCP, so it works even when those tools are absent or their handshake failed). headless-render a node (mode=interactive) or page (mode=render) in real Chrome, capture frames + simulate input, return a pass/static/no-reaction/blank/error/effect-wrong verdict. MANDATORY discipline: HTTP 200 + clean console is plumbing, NOT verification - you MUST then READ the returned idleFrames[].path PNGs (open them with Read) and confirm with your eyes that the intended content actually rendered and the load-bearing text is readable; add judge=<expected> for a vision-LLM 'right thing rendered?' check. If preview_*/chrome MCP tools are unavailable (common in this runtime), DO NOT report 'can't verify' - use THIS endpoint and read the frames. Never claim 'verified' off status codes alone. When a test-cases.json sits next to the target (written at research time), this endpoint auto-runs CASES mode instead: every planned case end to end (journeys / intent x phase matrix / abuse / seeded soak), verdict pass|cases-fail with per-case repro; &cases=0 forces the generic battery. &checks=<json> (or a visual-checks.json next to the target) adds TYPED VISUAL CHECKS when the user has typed judgment for visual checks on: {\"checks\":[{\"id\",\"statement\":\"<one literal sentence about what is visible>\",\"at\":\"page|idle:start|idle:end|before:<step>|after:<step>\",\"compare?\":\"<capture, sent as image 1>\",\"selector?\":\"<css, crops to that element at that moment>\"}]}; answers come back in typedChecks (vague statements like 'works as expected' are rejected, an element not on the page is reported without a model call)"},
        {"method": "GET",  "path": "/__capabilities",       "purpose": "This catalog - what the app can do"},
        {"method": "POST", "path": "/__render_3d",          "purpose": "Render an editable 3D composition to MP4 without generation credits. Requires ?project=<id>; body {document:<composer JSON>,output:'source/<prototype>/video/composer3d-<nodeId>.mp4'}. Publishes video bytes, not canvas node state. Guide: docs/agents/3d-draft-video.md."},
        {"method": "GET",  "path": "/__stories",             "purpose": "USER STORIES + WHERE THEY LIVE. Returns the project's stories parsed out of docs/user-stories.xlsx (normalised - never parse the .xlsx yourself) joined to docs/story-map.json, plus a validation report. Each row: id, title/role/want/benefit/acceptance from the sheet, and screen/page/selector/reach from the map. When a project has this sheet, it is a REQUIREMENT SOURCE - read it before building or judging what was built."},
        {"method": "POST", "path": "/__stories/validate",    "purpose": "Re-check the story map against the sheet and the built pages. Reports stories with no location (unmapped), locations whose page or element is gone (missing-page / missing-element), map rows for IDs the sheet no longer has (orphan-mapping), and mappings whose story text changed since it was recorded (stale). Mechanical only - it checks that a mapping still RESOLVES, never whether the element satisfies the story."},
        {"method": "POST", "path": "/__stories/map",         "purpose": "Replace docs/story-map.json (body {prototype, rows:[...]}) - the whole table, same full-replace contract as /__workflow. Prefer writing the file directly when you are wired into a story-map node's edit port; that node carries the schema."},
        {"method": "POST", "path": "/__ds/validate",         "purpose": "Design-system drift check: runs the DS linter over the built pages and reports where the prototype forked away from the bound DS (component classes redefined in a page's local <style>, tokens that do not exist, hardcoded values duplicating a token, one class forked across sibling pages, a page hand-rolling a component the DS already ships, a variant the DS never declares). Read-only. status no-ds means no design system is bound, which is not a failure."},
        {"method": "POST", "path": "/__judge",              "purpose": "TYPED JUDGMENT - answers MANY small typed questions about ONE state in a single sub-second request and returns a calibrated probability each. Body {state, questions:{id:{type:noul|choice|score, instructions, criteria?}}, kind?, tier?: text|image, images?: [{path}|{node}] (tier image, ?project= required, at most 4)} -> {ok, answers, thresholds, provider, model, tier}. It does NOT generate: no prose, no fix text. The text tier serves requirement QA and ds_lint --jev (never art direction); for the image tier prefer /__qa/run &checks= (it crops each check to its element at the right moment); a raw /__judge image is a whole file path - never Read the PNG yourself. 503 {reason: off|no-key|no-image-judge} = run the check the way you would without it. POST /__jev is the same endpoint fixed to tier text and still works. GET /__judge/status names the judge each tier resolves to. See the typed-judgment block in your preamble when the user has it on"},
        {"method": "GET",  "path": "/__design_system",      "purpose": "Read DS metadata + token files (incl. per-DS local fonts)"},
        {"method": "POST", "path": "/__design_system",      "purpose": "Write a DS trio (vars/primitives/index)"},
        {"method": "GET",  "path": "/__fonts",              "purpose": "LOCAL FONT LIBRARY - every user-uploaded font under design-systems/*/fonts/ (family, cssUrl, ds, note = how the face reads)"},
        {"method": "POST", "path": "/__font_note",          "purpose": "Describe how a local face READS so it can be picked on fit (?ds=<id>&slug=<slug>[&scope=global], body {note})"},
        {"method": "GET",  "path": "/__resolve_font",       "purpose": "Resolve a font family: local library FIRST, then Google/Bunny/Fontsource (?name=<family>)"},
        {"method": "POST", "path": "/__upload_font",        "purpose": "Add a font to the local library (?name=<family>&ds=<id>, raw .woff2/.ttf/.otf body)"},
        {"method": "POST", "path": "/__delete_font",        "purpose": "Remove a font from the local library (?ds=<id>&slug=<slug>)"},
        {"method": "POST", "path": "/__decision/<id>",      "purpose": "Persist a checkpoint pick (DECISION_<id>.json)"},
        {"method": "POST", "path": "/__exa/search",         "purpose": "Exa (exa.ai) web search - PAID + METERED. Body {query, numResults?, type?, category?, contents?}. NEVER auto-run: only on explicit user request, and offer-first if you reach for it mid-task. See the 'Exa web search' capability rule"},
        {"method": "POST", "path": "/__assistant/tester",   "purpose": "Run ONE 'simple agent' subagent (bare preamble, per-node model) for a Testing-assistant persona row. Body {model, system, prompt, useBrowser?}. With useBrowser it gets the chrome MCP to open + screenshot + click an asset by sight. Returns {ok, text}"},
        {"method": "POST", "path": "/__assistant/research",  "purpose": "Run ONE 'simple agent' subagent with Claude Code's built-in WebSearch + WebFetch enabled (NO paid Exa key) for the Comparative research assistant node's agent mode. Body {model, system, prompt}. Returns {ok, text}"},
        {"method": "GET",  "path": "/__publish",             "purpose": "PUBLISH FEATURE - read a project's publish.json state (per prototype: ?prototype=<id>): deploy status, milestones, tasks, activity log"},
        {"method": "GET",  "path": "/__providers/status",    "purpose": "PUBLISH - which backend/db providers (supabase, cloudflare) are CONNECTED host-side; never returns the token"},
        {"method": "POST", "path": "/__providers/connect",   "purpose": "PUBLISH - connect a backend provider (?provider=supabase|cloudflare, body {token}); verifies + stores the token host-side (0600). Connect-once so publishing is hands-off - never ask the user to paste a token in chat"},
        {"method": "GET",  "path": "/__names/check",          "purpose": "PUBLISH - check a getwoven.design vanity subdomain's availability (?name=<n>) via the broker names registry"},
        {"method": "POST", "path": "/__names/claim",          "purpose": "PUBLISH - claim a getwoven.design subdomain for a published site (body {name, repo}); the daemon adds the verified GitHub login and the broker creates <name>.getwoven.design -> <login>.github.io. The BROKER holds the Cloudflare token, so NO Cloudflare/user token is ever needed here"},
    ]


# ── 4. Node kinds - delegate to registry.py ──

def _node_kinds() -> list:
    try:
        from .registry import KINDS, KIND_IO
    except Exception:
        try:
            from .registry import KINDS
            KIND_IO = {}
        except Exception:
            return []
    out = []
    for k, contract in KINDS.items():
        io = KIND_IO.get(k, {}) if isinstance(KIND_IO, dict) else {}
        provides = io.get("provides") or []
        accepts = io.get("accepts") or []
        # An agent can AUTHOR a node if its io contract exposes an editTarget
        # accept with a canonical file path (and ideally an authoring schema).
        edit = None
        for a in accepts:
            if isinstance(a, dict) and a.get("ingest") == "editTarget" and a.get("canonical"):
                edit = a
                break
        out.append({
            "kind":         k,
            "title":        contract.get("title", k),
            "category":     contract.get("category", ""),
            "dispatch":     contract.get("dispatch", ""),
            "openEnded":    bool(contract.get("openEnded")),
            "outputsRoot":  contract.get("outputsRoot"),
            "fanOut":       (contract.get("fanOut") or {}).get("kind"),
            "provides":     [p.get("label") for p in provides if isinstance(p, dict) and p.get("label")],
            "agentEditable": bool(edit),
            "canonical":    (edit or {}).get("canonical"),
        })
    return out


# ── 5. Harness-local custom skills ── <workspace>/.harness-skills/<slug>/SKILL.md ──
# Skills the user uploaded via landing → System → Custom skills.
# These are workspace-level docs, NOT loaded by the Claude CLI's own skill
# loader (spawned agents run with cwd = project root, away from the skills
# dir) - so the way an agent "has" one of these skills is by Reading its
# SKILL.md when the trigger matches. The preamble lists them with absolute
# paths for exactly that reason.

def _harness_skills_root() -> str:
    """Mirror serve.py's _cc_skills_root_user resolution: WORKSPACE_DIR if
    set (TH_WORKSPACE_DIR env), else the install root."""
    ws = (os.environ.get("TH_WORKSPACE_DIR") or "").strip()
    base = os.path.abspath(os.path.expanduser(ws)) if ws else _PROTOCOL_ROOT
    if not os.path.isdir(base):
        base = _PROTOCOL_ROOT
    return os.path.join(base, ".harness-skills")


def _harness_skills_roots() -> list:
    """Dirs to scan for harness skills: the BUNDLED skills shipped in the repo
    (INSTALL_ROOT/.harness-skills - always available so a skill like grill-me
    works for every install, even with a separate workspace) plus the WORKSPACE's
    user-installed skills. Workspace first so a user copy overrides a bundled one."""
    roots, seen = [], set()
    bundled = os.path.join(_PROTOCOL_ROOT, ".harness-skills")
    for r in (_harness_skills_root(), bundled):
        rr = os.path.abspath(r)
        if rr not in seen and os.path.isdir(rr):
            seen.add(rr)
            roots.append(rr)
    return roots


def _scan_harness_skills() -> list:
    """Walk every harness-skills root (workspace + bundled repo), extract
    frontmatter name/description. Deduped by slug, workspace winning."""
    out, seen_slugs = [], set()
    bundled_root = os.path.abspath(os.path.join(_PROTOCOL_ROOT, ".harness-skills"))
    for root in _harness_skills_roots():
        for slug in sorted(os.listdir(root)):
            if slug in seen_slugs:
                continue
            md = os.path.join(root, slug, "SKILL.md")
            if not os.path.isfile(md):
                continue
            try:
                with open(md, "r", encoding="utf-8") as f:
                    head = f.read(8192)
            except OSError:
                continue
            name, desc = slug, ""
            if head.startswith("---"):
                end = head.find("\n---", 3)
                if end > 0:
                    for line in head[3:end].splitlines():
                        line = line.strip()
                        if ":" not in line or line.startswith("#"):
                            continue
                        k, _, v = line.partition(":")
                        k = k.strip().lower()
                        v = v.strip().strip('"').strip("'")
                        if k == "name" and v:
                            name = v
                        elif k == "description" and v:
                            desc = v
            seen_slugs.add(slug)
            out.append({"slug": slug, "name": name, "description": desc[:300],
                        "path": md, "source": ("bundled" if root == bundled_root else "user")})
    return out


# ── 6. MCP servers ── .claude/mcp-catalog.json (display) ∪ mcp-config.json (runtime) ──
# Surfaces BOTH catalog-described servers and servers the user wired
# manually into mcp-config.json without a catalog entry (those get a minimal
# synthesized row so they're never invisible to agents).

def _mcp_config_path() -> str:
    return (os.environ.get("TH_MCP_CONFIG") or "").strip() or \
        os.path.join(_PROTOCOL_ROOT, ".claude", "mcp-config.json")


def _mcp_server_inventory(project_root: Optional[str] = None) -> list:
    """Catalog + config rows. With a project, the servers it switched off
    (editor/mcp_toggles.py) are left out: its spawns do not get them."""
    rows = _mcp_server_rows()
    if project_root:
        try:
            off = set(_editor_import("mcp_toggles").load_disabled(project_root))
        except Exception:
            off = set()
        rows = [r for r in rows if r.get("id") not in off]
    return rows


def _mcp_server_rows() -> list:
    catalog_path = os.path.join(_PROTOCOL_ROOT, ".claude", "mcp-catalog.json")
    entries: list = []
    by_id: dict = {}
    if os.path.isfile(catalog_path):
        try:
            with open(catalog_path, "r", encoding="utf-8") as f:
                cat = json.load(f) or {}
            for s in (cat.get("servers") or []):
                if isinstance(s, dict) and s.get("id"):
                    row = dict(s)
                    row["wired"] = False
                    entries.append(row)
                    by_id[row["id"]] = row
        except Exception:
            pass
    cfg_path = _mcp_config_path()
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f) or {}
            for sid, spec in (cfg.get("mcpServers") or {}).items():
                if sid in by_id:
                    by_id[sid]["wired"] = True
                    continue
                # Config-only server (manually wired, no catalog entry).
                cmd = ""
                if isinstance(spec, dict):
                    cmd = " ".join([spec.get("command", "")] + list(spec.get("args") or [])).strip()
                entries.append({
                    "id": sid,
                    "label": sid,
                    "purpose": "(manually wired - no catalog entry; tools are self-describing once listed)",
                    "whenToUse": "",
                    "command": cmd,
                    "toolPrefix": f"mcp__{sid}__",
                    "wired": True,
                    "source": "config-only",
                })
        except Exception:
            pass
    return entries


# ── 7. Dynamic orchestrator hard-rules ── manifest `hardRule` injection ──
# The per-orchestrator "## … dispatch <X> FIRST" prose for the SHIPPED
# families is static text inside capabilities_preamble (headers listed in
# _ORCHESTRATOR_SECTIONS below). Orchestrators added AFTER ship time (e.g.
# by a System-tab agent thread) carry their own rule in the manifest instead:
#     "hardRule": { "header": "Foo pieces: dispatch foo-orchestrator FIRST",
#                   "body":   "<markdown body>" }
# Those are appended to the preamble here - only when enabled for the
# project - so a new orchestrator surfaces in every spawn's capabilities
# without editing this file.

# Each SHIPPED orchestrator's hard-rule block in the setup preamble, as
# (id, header) pairs. _strip_disabled_orchestrator_blocks slices disabled
# blocks out by these headers; _STATIC_HARD_RULE_IDS derives from the ids.
_ORCHESTRATOR_SECTIONS = [
    ("visual-orchestrator",               "## Image creation: dispatch visual-orchestrator FIRST"),
    ("photography-orchestrator",          "## Photography art-direction: dispatch photography-orchestrator BEFORE visual-orchestrator"),
    ("illustration-orchestrator",         "## Illustration art-direction: dispatch illustration-orchestrator BEFORE visual-orchestrator"),
    ("creative-visual-orchestrator",      "## Creative-visual promotion: dispatch creative-visual-orchestrator AFTER visual-orchestrator"),
    ("material-orchestrator",             "## Material fidelity: dispatch material-orchestrator AFTER visual + creative-visual, BEFORE polish"),
    ("simulation-orchestrator",           "## Live view, 3D, real-world map, or living system: dispatch simulation-orchestrator FIRST"),
    ("interactive-media-orchestrator",    "## Interactive piece: dispatch interactive-media-orchestrator FIRST"),
    ("narrative-experience-orchestrator", "## Immersive narrative: dispatch narrative-experience-orchestrator FIRST"),
    ("game-experience-orchestrator",      "## Game-like immersive piece: dispatch game-experience-orchestrator FIRST"),
    ("scrapbook-experience-orchestrator", "## Raster-collage / scrapbook / internet-aesthetic: build the WHOLE PAGE in scrapbook mode (NOT an iframe)"),
    ("motion-studio-orchestrator",        "## Cinematic motion scenes: dispatch motion-studio-orchestrator FIRST"),
    ("interactive-polish-orchestrator",   "## Interactive polish: dispatch interactive-polish-orchestrator LAST (before QA)"),
]

_STATIC_HARD_RULE_IDS = [i for i, _ in _ORCHESTRATOR_SECTIONS]


def _dynamic_hard_rule_sections(enabled_ids: Optional[set]) -> str:
    """Markdown for every enabled orchestrator whose manifest carries a
    `hardRule` and whose id is NOT covered by the static preamble prose.
    enabled_ids=None means "all enabled" (no project context)."""
    try:
        _pl = _editor_import("orchestrators")
        manifests = _pl._scan_manifests()
    except Exception:
        return ""
    chunks = []
    for m in manifests:
        oid = m.get("id")
        if not oid or oid in _STATIC_HARD_RULE_IDS:
            continue
        if enabled_ids is not None and oid not in enabled_ids:
            continue
        rule = m.get("hardRule")
        if not isinstance(rule, dict):
            continue
        header = (rule.get("header") or "").strip()
        body = (rule.get("body") or "").strip()
        if not header or not body:
            continue
        chunks.append(f"## {header}\n\n{body}")
    return ("\n\n" + "\n\n".join(chunks)) if chunks else ""


# ── Public API ────────────────────────────────────────────────────────────

def get_capabilities() -> dict:
    """Aggregate every source into one snapshot. Cheap enough to call per
    request - file I/O against a handful of small files. No caching.

    Also includes live availability (which providers have keys, which local
    tools are installed) so agents curling /__capabilities mid-session get
    the truth, not just the integrable list."""
    media = _parse_media_models()
    return {
        "version":         "1",
        "summary":         "Canonical catalog of what this app supports. If the user asks about something not listed here, it genuinely isn't integrated.",
        "providers":       media.get("providers", []),
        "imageModels":     media.get("imageModels", []),
        # The other model families, parsed per catalog array. Before these were
        # split out, every one of them was folded into imageModels, so a caller
        # asking "what video models exist" had no answer but to guess.
        "textModels":      media.get("textModels", []),
        "videoModels":     media.get("videoModels", []),
        "videoDraftWorkflow": {
            "guide": "docs/agents/3d-draft-video.md",
            "composerKind": "composer-3d",
            "sources": ["spline-3d", "GLB/glTF assets", "image planes"],
            "output": "MP4",
            "renderEndpoint": "/__render_3d",
            "generationSkill": "video-gen",
            "generationCapability": "v2v",
            "stillReference": "Extract a frame from the rendered draft as a PNG image asset",
            "purpose": "Let the user edit actors, background, camera, and timing before image or video generation",
        },
        "imageCompositionWorkflow": {
            "guide": "docs/agents/composition-draft-image.md",
            "editors": ["mm-composer", "image-editor", "pixel-editor", "composer-3d"],
            "generationSkill": "generate-image",
            "inputFormat": "PNG",
            "referenceMode": "edit",
            "snapshot": "mm-composer Send back writes a PNG to sendBackTarget; its out port remains HTML",
            "purpose": "Arrange subjects, sketches, and backgrounds as an editable composition, then use its PNG as the image generator input",
        },
        "models3d":        media.get("models3d", []),
        "audioModels":     media.get("audioModels", []),
        # The user-default image model (the `default: true` row in media-models.js).
        # Agents told to "use the user-default image model" MUST read THIS, never
        # guess. Currently {id: "gpt-image-2", provider: "openai"}.
        "defaultImageModel": media.get("defaultImageModel"),
        "skills":          media.get("skills", []),
        "subagents":       _scan_subagents(),
        "endpoints":       _daemon_endpoints(),
        "kinds":           _node_kinds(),
        # Workspace-level custom skills + MCP inventory. Both are user-mutable
        # from the landing System tab (skill upload / MCP add), re-scanned per
        # call so additions surface without a daemon restart.
        "harnessSkills":   _scan_harness_skills(),
        "mcpServers":      _mcp_server_inventory(),
        # Live state. Re-probed on every call (no caching).
        "providerAvailability": _live_provider_availability(),
        "localTools":           _local_tool_availability(),
    }


def _strip_disabled_orchestrator_blocks(text: str, enabled_ids: set) -> str:
    """Remove the hard-rule block for any orchestrator not in `enabled_ids`.

    Each orchestrator's hard-rule block is a markdown section starting with one
    of the _ORCHESTRATOR_SECTIONS headers; it runs until the next `\n## `
    heading (or EOF). We remove `[start_of_section .. start_of_next_section)`
    for disabled IDs.

    Conservative: if a section header isn't found, leave the text alone - the
    preamble is the source of truth and any inconsistency between this
    filter's known headers and the actual prose surfaces as a no-op."""
    for orchestrator_id, header_marker in _ORCHESTRATOR_SECTIONS:
        if orchestrator_id in enabled_ids:
            continue
        start = text.find(header_marker)
        if start == -1:
            continue
        next_section = text.find("\n## ", start + len(header_marker))
        end = next_section + 1 if next_section != -1 else len(text)
        # Trim trailing blank lines after the removed block to keep the prose tidy.
        text = text[:start].rstrip() + ("\n\n" if end < len(text) else "\n") + text[end:].lstrip("\n")
    return text


# ── Leaf tier ── slim preamble for per-node drawer / lens spawns ────────────
# A LEAF agent (a drawer building one slot, a lens judging one artifact) is
# dispatched per-node and is already PAST the routing decision - it never
# dispatches a sibling orchestrator. So the 21K of orchestrator-routing prose
# is dead weight for it. `tier="slim"` strips all routing and appends the stub
# below. The two framing sections (mental-model + plan-gate) are routing too,
# so they go with the 12 hard-rule blocks; App-capabilities + verify gates stay.
_ROUTING_FRAME_HEADERS = [
    "## THE MENTAL MODEL FOR THE ORCHESTRATOR FAMILY",
    "## Orchestrator plan gate",
]


def _strip_sections_by_header(text: str, headers: list) -> str:
    """Remove each `## <header>` section (header line through the line before
    the next `## ` heading, or EOF). Same cut shape as the orchestrator strip,
    generalised to arbitrary `## ` headers. Header not found → no-op."""
    for marker in headers:
        start = text.find(marker)
        if start == -1:
            continue
        nxt = text.find("\n## ", start + len(marker))
        end = nxt + 1 if nxt != -1 else len(text)
        text = text[:start].rstrip() + ("\n\n" if end < len(text) else "\n") + text[end:].lstrip("\n")
    return text


# The router stub that REPLACES the stripped routing in the slim preamble. The
# Exact chat gate-card grammar. Appended to EVERY tier stub (normal / scoped /
# leaf) because gate cards are emitted from all of them and the chat UI parses
# them strictly - an improvised option shape (a blended <opt> body inside
# <decision-request>, or an AskUserQuestion-style JSON payload) degrades the
# card to raw XML the user cannot answer. This block used to exist only inside
# the setup-tier routing catalog ("## Orchestrator plan gate"), which normal
# threads are told not to fetch - vicelife + arena-battle (2026-07-15) both
# improvised and shipped unanswerable gates. The contract now rides on every
# spawn.
#
# GATE_REPLY_RULE rides with it (and on the setup tier, which has its own card
# exemplars instead of GATE_CARD_SYNTAX). Cards used to carry Steer / Review /
# Revise options; clicking one sent a bare pick, and the agent spent a whole
# turn asking "what do you want to change?" before the user typed the change
# anyway. The card now prints "Or reply below to change it." itself (app.js
# GateReplyHint) and hides such options (isReplyOnlyOption), so the reply IS
# the steer and lands in one turn.
GATE_REPLY_RULE = """
NO "TYPE SOMETHING" BUTTONS. Every option on a card must be a complete answer by itself: approve, one of the picks, reject / skip. Never add an option whose only job is to make the user write something next (Steer, Review, Revise, Trim, "change something", "none of these"): the card already prints "Or reply below to change it." under its buttons, and a click on such an option only spends a turn asking what they want. Do not add your own "or reply to adjust" line either. A plain chat reply while your card is open IS the change: apply it in that turn, then re-emit the updated card. Keep its id - a typed reply does not answer a card, so the id is still open - unless the user already clicked it, in which case append `-2`, `-3`."""

GATE_CARD_SYNTAX = """

### Chat gate cards - EXACT syntax (every stop-and-ask you emit: roster gate, plate pick, surface-reconciliation, checkpoints)
The chat UI parses these tags with a STRICT grammar - a wrong option shape renders as raw XML with no buttons and the user cannot answer. There are exactly TWO card vocabularies; never blend them and never substitute a JSON body (AskUserQuestion-style payloads do not render):
  - `<decision-request id="<gate-id>" prompt="<question>" [multiSelect="true" minPicks="1"]>` containing FLAT options only: `<option value="<pick-id>" [checked]>One plain-text line: name - what it does / why</option>` ... `</decision-request>`. No nested tags inside `<option>`.
  - `<direction-options id="<gate-id>" prompt="...">` containing RICH options: `<opt value="1" [recommended]><label>..</label><why>..</why><palette>#hex,#hex</palette><display font="..">Sample</display><image src="<path>" axis="aesthetic"/></opt>` ... `</direction-options>` - ONLY for picks that carry palette / type / image previews (the Step -1 direction pick, plate picks).
When a dispatch hands back a `gateBlock`, paste it into the chat VERBATIM - never restate it as prose, a path, or your own card.""" + GATE_REPLY_RULE


# Appended to the INTERACTIVE chat tiers (setup / normal / scoped), NOT leaf:
# a leaf is a throwaway per-node context where reading QA frames directly is
# the mandated behavior and costs pennies. A long-lived chat is the opposite:
# the harness keeps only the newest ~10 images in the prompt and swaps older
# ones for placeholders, and every swap mutates mid-conversation content,
# which invalidates the prompt cache from that point and forces a full
# re-upload + cache re-write of everything after it. Measured on sample-portal
# (2026-07-16): 44 such evictions in a ~300k-token session = ~$89 of a
# $122.72 run, ~$2 per screenshot past the cap.
#
# The rule is UNCONDITIONAL by design (not "when the session is long"): the
# delegation decision happens at ingest time, when the future length of the
# thread is unknowable. A conditional rule asks the agent to predict the
# future; it defaults to inline, and the small task that grows into a
# marathon is poisoned retroactively. Visual QA itself stays mandatory -
# the rule only moves WHERE the pixels live.
VISUAL_DELEGATION_DISCIPLINE = """

### Visual verification + bulk retrieval - ALWAYS delegate to a subagent (mandatory procedure)
Images and bulk tool payloads ingested into THIS conversation poison its prompt cache later (each image past the harness's ~10-image cap forces a full re-upload of the conversation; bulk dumps rush the context ceiling). You cannot know at ingest time whether this thread stays short, so these rules are unconditional - no session-length judgment call, ever:
  - VISUAL VERIFICATION: you MUST NOT take a browser screenshot or Read an image file to check or judge work yourself - not once, not "just a quick look". Whenever you need to LOOK at anything (browser state after an edit, `/__qa/run` idleFrames, a rendered page, THE WORKFLOW CANVAS after you created or rearranged nodes, before/after comparisons, generated plates or candidates), dispatch a `Task` subagent to do the whole look-loop (the `visual-verifier` agent type exists for exactly this; on runtimes without a Task tool, dispatch type `visual-verifier` through the planner-dispatch bridge). It screenshots as freely as QA needs in its own throwaway context and returns a text verdict; your context keeps only the verdict. The subagent does NOT get this preamble, so write a SELF-CONTAINED brief: the exact URL(s) or file paths, what must be true visually, which interactions to try, and that it must report pass/fail with specifics. When you ADDED something into an existing group (a card, list, table, form), name that group and say WHAT you added (labels, values), never HOW it looks: the verifier compares new entries with their neighbours itself, and a brief that states the new look as the target makes it grade your build against your own description. Visual QA rigor is unchanged - same checks, same screenshots, different context.
  - FIGMA / BULK RETRIEVAL: you MUST NOT call Figma MCP document/node-dump tools (or any tool returning a bulk single-use payload - large API responses, log dumps) directly in this chat. Dispatch a `Task` subagent that fetches the payload, extracts exactly what the task needs (tokens, measurements, component structure, layout spec), and returns it as structured text. If you later need a detail the brief missed, re-dispatch - never hold the raw dump here.
  - USER-PASTED images are the one exception physics forces: they are already in your context before you act. View each ONCE, write down what you concluded, and never Read that image again - your recorded observation is durable, the pixels are dead weight."""


# Rides on EVERY tier, because the failure it prevents hit every kind of thread
# on the same project in one night:
#   - a researcher said "I have enough research, writing the document now", the
#     turn's stream died mid-Write, and docs/research/ was still empty. The
#     driver had to talk it into re-writing from context. Twice.
#   - ms_storyboard ran as a node agent TWICE (13 min, ~$6, 28k output tokens
#     on the second) and storyboard.json never existed either time. Both runs
#     closed with an "API Error: Response stalled mid-stream" result.
# One giant terminal Write is the common factor: a stream that dies before the
# tool call closes takes the entire artefact with it, and the turn still ends
# with a done frame. Chunked writes lose one chunk. The daemon now marks a
# stalled turn as a failure (serve.py `_turn_result_failure`) instead of a
# success, but detection is not durability - only writing as you go is.
#
# The read half matters as much: that storyboard run pulled 3.5M cached tokens
# out of three overlapping prose research docs (425 KB, one of them over the
# 25k-token Read cap) before it tried to emit anything at all.
DURABLE_WRITE_DISCIPLINE = """

### Durability - write as you go, never in one final call (mandatory procedure)
A turn's stream can die mid-generation. When it does, the in-flight tool call never lands, everything composed in that message is gone, and the turn can still close as "done" - so a long silent build that ends in ONE big Write is a build you can lose entirely, having paid for it. Do not rely on the stall being reported.
  - PERSIST INCREMENTALLY. Create the artefact file with the first coherent unit (one scene, one station, one section), then Edit/append the rest unit by unit. A large artefact (a storyboard, a research doc, a long JSON) is NEVER composed in a single terminal Write. If your last action is a multi-thousand-token write of everything you have been thinking about, you have already made the mistake.
  - NEVER let a finished result live only in your context. Nothing you were asked to produce is real until it is on disk. Write it, then report it.
  - READ BY SLICE, NOT WHOLE. Grep/sed for the sections you need out of large inputs; a full Read of a big doc can be a large fraction of your budget and can hard-fail on the token cap. Never Read a file over ~1000 lines end to end when a grep for the headings tells you which 100 lines matter.
  - PRODUCING A DOC OTHER AGENTS CONSUME? Also write a compact machine-readable index beside it (one record per item, only the fields downstream needs), so no downstream agent has to read the prose to do its job.
  - DISPATCHING A SUBAGENT? It does NOT get this preamble. Put the same two rules in its brief verbatim: write incrementally, and report only what is already on disk."""


# Rides on EVERY tier. Motivating incident: the
# brief's final era, "extremely futuristic", survived VERBATIM into
# pipeline.json and every dispatch envelope, and research even committed a
# far-future station for it - yet the concept the user approved ("each age
# arrives on its own light across real stone") had already quietly foreclosed
# it, and the storyboard then rendered that era as the OLDEST form in the
# piece: an ancient megalith under sourceless light. Every derived doc was
# internally consistent, so the final gate - which verifies against the
# derived docs (successFeel, contract, research, storyboard), never the raw
# brief - passed a piece that missed an era the user explicitly asked for.
# The user approved the CONCEPT assuming the CONTENT stayed; no step ever
# surfaced that the concept had rewritten it. Concept gates show the HOW and
# silently carry a rewritten WHAT - this reflection is the only checkpoint
# where that rewrite is still visible and cheap to reverse.
CONTENT_FIDELITY_REFLECTION = """

### Content fidelity - reflect before every concept gate (mandatory procedure)
A concept can silently rewrite the content it was asked to carry, and the user cannot see that from the concept card: they approve the HOW (register, metaphor, vibe) assuming the WHAT (the things they literally asked for) is unchanged. Downstream QA verifies against the DERIVED docs, so a rewrite that happens at concept time is never caught later. This reflection is the only checkpoint.

WHEN: every time you are about to surface a concept for user approval - the Step -1 direction pick, a PRD / successFeel commit, brainstorm surface claims, a family research gate, a storyboard or plates gate, any `<decision-request>` whose subject is "here is the concept / plan for X". When you RELAY a gate block composed by a node or subagent, run the reflection YOURSELF before relaying, and if the block lacks a divergence section that the diff says it needs, prepend one above the verbatim block.

HOW:
  1. EXTRACT the brief's content list from the VERBATIM user request (`pipeline.json` `brief`, or this thread's request). TWO kinds of entries, both binding:
     - CONTENT: every concrete thing the user named - each item of an enumeration (eras, sections, chapters, levels), named subjects, named features. Mechanical extraction, no interpretation: if the user listed nine things, the list has nine entries.
     - STATED DETAILS: every smaller specific the user bothered to say about how it looks, moves, or is used - look/visual details ("bright and airy", "hand-drawn", "pastel"), interaction details ("drag to rotate", "click each one", "scroll like a film"), direction/motion details ("slides in from the left", "slow and calm"), tone/voice details. The test is effort, not weight: if they typed it, it's on the list.
  2. DIFF each entry against the concept you are presenting. For CONTENT, classify: INTACT (the thing is there, styled by the concept), REINTERPRETED (the label survives but the substance is replaced - test: would the user, shown the concept's treatment of this item, recognise the thing they asked for?), MERGED (folded into a sibling), or DROPPED. For STATED DETAILS, also check CLASH: the concept commits something that CONTRADICTS the detail (they said "drag to rotate" and the concept commits scroll-only; they said "bright and airy" and the concept commits a darkened room) - a clash is a divergence exactly like a reinterpretation, and so is a detail the concept silently drops. A detail the concept simply does not mention yet is NOT a divergence (it may land at build time) - only a contradiction or a foreclosure (the concept makes the detail impossible) counts.
  3. ALL INTACT -> present the gate as normal and say nothing extra. Do NOT ask the user to re-confirm content that did not change: a reflex confirmation on every gate trains the user to stop reading gates.
  4. ANY reinterpretation / merge / drop / clash -> the gate MUST open with a **Content changes from your request** section, one plain line per divergence stating what they asked for, what the concept does instead, and why (e.g. "you asked for 'extremely futuristic' as the final era; this concept renders it as the OLDEST stone form under a sourceless light - conceptually future, visually ancient", or "you said 'drag each object to rotate it'; this concept is scroll-driven with no per-object drag"). Offer the resolution explicitly: keep the concept's version / restore the literal content / adjust. Never bury the delta inside the concept prose - the user must see it without reading the docs.
  5. RECORD the user's resolution in the decision's `detail.steers` (`POST $TH_DAEMON_URL/__decision/<gate-id>?project=$TH_PROJECT_ID`, same shape as the direction lock), so the build thread and every later gate inherit it as committed intent. A divergence the user resolved is committed; a divergence discovered later that was NEVER surfaced and resolved (e.g. at the final gate's PROMISED diff against the ledger `brief`) is a gate FAILURE that routes back to the responsible step, not a footnote."""


# ── Per-thread guard toggles ────────────────────────────────────────────
# The chat composer's "Checks" dropdown (editor/app.js ChatGuardsPicker) lets
# the user drop either MANDATORY gate for one thread. Both default ON - the
# gates exist because self-certified "done" and silent DS drift are the two
# failures that cost the most rework - so the toggles are an escape hatch for
# the threads where the gate is pure overhead (a copy tweak, a docs pass, a
# question), never the normal way to work.
#
# A toggle changes the PREAMBLE the spawn carries, so it is fixed at spawn
# time like the tier: flipping it applies to the next chat, and /resume
# rebuilds the same prompt from the persisted flags (a resume that rebuilt a
# different preamble would cache-bust the whole session - see
# serve.py _run_resume).
# Per-guard DEFAULT. Not all default the same way: the two original gates are
# on because their failures (self-certified "done", silent DS drift) are silent
# and expensive, while requirement QA is off because most threads have no
# requirement document to check against - dispatching it there would burn a
# subagent to report "no source named". Impact QA is off for a different
# reason: it ends in a question to the user, and a caller that passes no flags
# (a node run, a planner) has nobody watching to answer it.
GUARD_DEFAULTS = {"visual": True, "dsGuard": True, "reqQa": False, "impactQa": False, "plan": False}


# Per-thread typed judgment, one flag per tier. NOT a check and not a
# boolean with a default: None means "follow Settings" (the two global
# switches, `jevJudge` / `typedJudgeVisual`), and only an explicit True or
# False overrides them for this thread. So every caller that passes nothing
# (node runs, planners, older clients) behaves exactly as before.
JUDGE_GUARD_TIERS = {"judgeText": "text", "judgeImage": "image"}

# How much the DS guard's lint covers (`dsScope`, chosen under the DS row of
# the Checks menu; ds_lint.py SCOPES): only the drift the edit added, every
# finding on the pages it touched, or the whole prototype. `auto` lets the
# typed judge pick per run and lints only the changes when no judge answers,
# so it is a safe default for a thread with typed judgment off too.
DS_SCOPES = ("auto", "changes", "pages", "prototype")
DS_SCOPE_DEFAULT = "auto"

# How the visual check looks at a changed screen (`visualMode`, chosen under
# the Visual verification row of the Checks menu). `full` is the look-loop
# subagent (`visual-verifier`) beside the screenshot QA. `quick` is the
# screenshot QA alone, scored by the image judge (Clef / Jev), which costs a
# fraction of a model that reads screenshots; it only applies while an image
# judge answers for the thread, and otherwise runs as `full`, so it is safe
# to leave saved. Not a boolean flag: it rides beside `visual`, like dsScope.
VISUAL_MODES = ("full", "quick")
VISUAL_MODE_DEFAULT = "full"


def normalize_guards(raw) -> dict:
    """Coerce whatever the client sent onto the known boolean flags.
    Missing / malformed -> each flag falls back to its GUARD_DEFAULTS value:
    an always-on gate is never dropped by an absent field, only by an
    explicit false, and an opt-in one is never armed by accident. The
    typed-judgment flags stay None unless set (see JUDGE_GUARD_TIERS), and
    `dsScope` is one of DS_SCOPES."""
    out = dict(GUARD_DEFAULTS)
    if isinstance(raw, dict):
        for k in out:
            if k in raw:
                out[k] = bool(raw[k])
    for k in JUDGE_GUARD_TIERS:
        v = raw.get(k) if isinstance(raw, dict) else None
        out[k] = v if isinstance(v, bool) else None
    v = raw.get("dsScope") if isinstance(raw, dict) else None
    out["dsScope"] = v if v in DS_SCOPES else DS_SCOPE_DEFAULT
    v = raw.get("visualMode") if isinstance(raw, dict) else None
    out["visualMode"] = v if v in VISUAL_MODES else VISUAL_MODE_DEFAULT
    return out


def judge_overrides(guards) -> dict:
    """{"text": bool|None, "image": bool|None} from a guards bag: a thread's
    own typed-judgment choice per tier, None where it follows Settings."""
    g = guards if isinstance(guards, dict) else {}
    return {tier: (g.get(k) if isinstance(g.get(k), bool) else None)
            for k, tier in JUDGE_GUARD_TIERS.items()}


# Header of the mandatory visual gate, stripped when the user turns the check
# off (the whole section, so its ~1.5K of QA protocol goes too).
_VISUAL_GATE_HEADER = "## Verify your visual work before you tell the user it is done (hard rule)"

# What replaces it. Deliberately short, and it still NAMES the endpoint: the
# user turned off the obligation, not the capability - an agent that answers
# "I can't check that" because the section is gone is a worse outcome than
# the gate it replaced.
VISUAL_GUARD_OFF_STUB = """

### Visual verification - turned OFF for this thread (by the user)
The user has switched the mandatory visual-verification gate off for this chat, so you are NOT required to render, screenshot, or QA what you build before reporting it, and you should NOT spend a subagent dispatch on a look-loop unless asked. Say plainly what you changed and that you did not verify it visually; never claim a visual result you did not see.
The tooling stays available for when the user DOES ask to check something: `GET $TH_DAEMON_URL/__qa/run?project=$TH_PROJECT_ID&page=<slug>` (composed page) or `&node=<nodeId>` (one baked interactive piece), plus the `mcp__claude_preview__*` browser tools. Screenshots you take land in THIS conversation, so take the fewest that answer the question."""


# The end-of-turn checks, named together at the END of the preamble, right
# after the delegation block. The visual-qa rule used to live only inside the
# verify section (about 15% into a ~45K-token preamble) while the last block
# the agent reads named only the visual-verifier, so threads ran the verifier
# and skipped the screenshot QA (sample-portal, 2026-10-15). The verify section and
# the DS GUARD block keep the HOW (briefs, verdicts); this is the WHEN and the
# whole set, built from the thread's own toggles.
#
# "No change is too small" lives in typed_judgment_block, not here: it holds
# only while typed judgment is on (the user keeps project rules like
# sample-portal's AGENTS.md "no verification screenshots on narrow edits", a
# token-cost rule, for threads without it), and P5 lets that toggle change
# exactly one block.
#
# The opt-in checks (requirement QA, impact QA) are rows here too, each with
# the condition it fires on. While they lived only in their own stubs, earlier
# in the preamble, three plan-split threads with impact QA on dispatched the
# four listed subagents and stopped, one reporting "All four checks passed"
# after renaming a category; only one ran impact QA, as an afterthought. With
# visual verification off the list still renders when an opt-in check is on.
#
# The outcome is reported as ONE fenced `checks` block, which the chat draws
# as one tab per check with a status icon on the check and on each point
# (ChecksCard in app.js, which also reads the status words loosely). The
# verdict lines the blocks above say to relay land in it as points.
def end_checks_block(slug: Optional[str] = None, ds_subagents: bool = False,
                     visual: bool = True, req_qa: bool = False, impact_qa: bool = False,
                     visual_quick: Optional[str] = None) -> str:
    """`visual_quick` is the name of the image judge when this thread's visual
    check runs in quick mode (see VISUAL_MODES), else None: the screenshot QA
    is then the whole visual check and the look-loop is left out."""
    rows = []
    quick = bool(visual and visual_quick)
    if visual:
        rows.append("  - `woven:visual-qa` - the screenshot QA. Its brief and how to act on its `VISUAL-QA` verdict: \"Verify your visual work\" above.")
        if quick:
            rows.append("  - Visual verification is in QUICK mode for this thread: %s scores each changed screen inside `woven:visual-qa`, so that is the whole visual check and you do NOT dispatch `woven:visual-verifier` for it (this replaces the look-loop the blocks above describe). Dispatch the verifier only when the user asks you to look at something, or when the `VISUAL-QA` verdict says it could not judge a screen or state (it could not reach it, or the capture was unreadable); give it a self-contained brief for just that. You still never take a screenshot or Read an image yourself." % visual_quick)
        else:
            rows.append("  - `woven:visual-verifier` - the look-loop for what this change must show, with a self-contained brief (the block above; name the group anything new was added into).")
    if ds_subagents:
        rows.append("  - `woven:ds-compare`, plus the DS lint you run yourself in that same message - the design-system gate (DS GUARD above). `woven:ds-guardian` follows only when the lint line is not `errors=0 warns=0`.")
    if req_qa:
        rows.append("  - requirement QA, a general-purpose subagent (REQUIREMENT QA above) - when the change was driven by a requirement source.")
    if impact_qa:
        rows.append("  - impact QA, a general-purpose subagent (IMPACT QA above) - when the reply removed, renamed, moved or reshaped anything another screen or flow could read (a label, field, value, code, status, page, step, id or rule), added a required input or step, or changed what the product keeps or lets a person do (a new field, one value becoming several, a link with its own details, a new kind of item, rule, status or stage). A relabel that keeps the internal ids still counts.")
    if not rows:
        return ""
    skip = ""
    if req_qa or impact_qa:
        skip = "\nAn opt-in check whose condition does not hold for this reply is not dispatched, and it still gets a section in the report below, `skipped` with the reason, so a skip is never silent."
    example = []
    if visual:
        example.append("## Visual QA: fixed\n- fixed: The totals row overlapped the table footer; it now sits below it.\n- pass: The new Status column shows on both screens.")
    if impact_qa:
        example.append("## Impact QA: ask\nKinds of change: One becomes several.\n- fail: A person can add a second phone number, but not remove one (small).\n  Fix: add a Remove button to each number.\n- fail: The receipt shows only the first phone number (small).\n  Fix: list every number, or only the main one.")
    if req_qa:
        example.append("## Requirement QA: skipped\nThis thread names no requirement source.")
    if len(example) < 2 and visual:
        example.append("## Visual %s: pass\n- pass: The new column lines up with its header at both widths." % ("QA" if quick else "verifier"))
    text = """

### The checks before you say a changed screen is done (mandatory)
A reply that changed what a page under `source/%s/` shows (its markup, copy, CSS, or the page JS and data it renders) dispatches these subagents together, in ONE message, covering every page that reply changed:
%s%s
Then act on each verdict the way its block above says, before you tell the user it is done. Codex / opencode / Gemini CLI: the same types through the planner-dispatch bridge.

REPORT the checks in ONE fenced `checks` block, which the chat draws as one tab per check, after you have acted on the verdicts and before any decision card. One section per check above, each opened by `## <check>: <status>`, then an optional one-line summary, then one bullet per point led by its own status, with a point's detail on an indented line under it. Statuses: `pass`, `fixed` (a problem you fixed), `warn`, `fail`, `ask` (needs the user's decision), `skipped`; a point that is only a fact is `info`. Each verdict line the blocks above say to relay is a point here, in plain words. For example:
```checks
%s
```""" % (slug or "<slug>", "\n".join(rows), skip, "\n".join(example))
    return text


# Rides on the interactive tiers. The reply names the screens it changed,
# each with the state that shows the change, so the chat can open them in
# Preview and the canvas can add a frame for each one no frame shows
# (editor/updated_screens.py reads the block, docs/features/updated-screens.md).
UPDATED_SCREENS_STUB = """

### Screens you changed - name them in ONE `<updated-screens>` block (mandatory)
A reply that changed what a page under `source/` shows ends with ONE `<updated-screens>` block, after the `checks` block and before any decision card. The chat draws a button per screen that opens it in Preview in that state, and the canvas adds a frame for each screen that no frame shows. The body is a JSON array, one entry per screen:
<updated-screens>
[{"page": "source/<slug>/orders.html", "label": "Orders, filter panel open", "search": "?role=manager", "hash": "#open", "steps": [{"t": "click", "sel": "#filter-toggle"}, {"t": "input", "sel": "input[name='q']", "value": "late"}]}]
</updated-screens>
  - `page` (required): the page file, project-relative. `label` (required): the screen and its state in a few plain words.
  - `search`, `hash` (optional): the query and the hash the page reads to reach the state.
  - `steps` (optional): what to do on a fresh load to reach the state, in order: `{"t":"click","sel"}`, `{"t":"input","sel","value"}`, `{"t":"select","sel","value":[...]}`, `{"t":"key","sel","key":"Enter"}` (or `"Escape"`). `sel` is a CSS selector that matches ONE element on a fresh load: prefer an id, a `data-testid` or a `name`. Give no steps when the fresh page already shows the change.
  - The state must show real data. When the change only shows with records that are not there (an empty list, a status no record has), add those records to the prototype's own seed data file first, then give the steps that reach them. Never name a state the page cannot reach from a fresh load.
  - One entry per changed page. Add a second entry for a page only when the change shows in two different states. For a change to shared CSS or JS, name the one or two pages that show it best, not every page.
  - Write the block as plain text, not inside a code fence. A reply that changed no page has no block."""


# Rides on the interactive tiers ONLY when the user ticks it on (default off).
# The failure it targets is the one no visual check and no linter can see: the
# build is rendered, styled and internally consistent, and it quietly says
# something the requirement never said. Wording drifts to a synonym, a rule is
# softened, a figure or a status is invented outright and reads as authoritative
# because everything around it is real.
#
# Report-only by design. The subagent finds and evidences; the MAIN agent
# decides, because only the main thread knows why it built what it built (a
# "missing" item may be deliberately deferred, an "invented" field may be
# something the user asked for in chat). See docs/agents/requirement-qa.md.
REQUIREMENT_QA_STUB = """

### REQUIREMENT QA - mandatory gate (the user turned this check ON for this thread)
This thread checks its work against THIS THREAD'S TASK: what the user asked this thread to do, plus the sources they pointed you at for it. A requirement source is any input that says what the thing must be: the user's own request when it carries concrete requirements, a document or file they pointed you at (a spec, a brief, a ticket, a transcript, a data dictionary, an uploaded PDF/doc under `source/uploads/` or `attachments/`), a `>>` project reference they named, or a project reference that covers what the task touches. It is NOT the project's whole backlog: a source covering more than this task is checked only for the parts this task touches, and nothing in it that this thread was not asked to build is ever a finding. If this thread has NO concrete requirement, this gate is a no-op - do not dispatch, and do not invent a source to check against.

- AFTER you finish a change that was DRIVEN by a requirement source, and BEFORE you tell the user it is done: dispatch ONE general-purpose `Task` subagent with this self-contained brief (it does not see this preamble): "Read $TH_PROTOCOL_ROOT/docs/agents/requirement-qa.md and execute it. Project root: <absolute cwd>. Requirement sources: <the task: the user's requests in this thread that this change answers, quoted verbatim; then each file path, upload, link and project reference they pointed you at for it, and each project reference that covers what the task touches, by name and exact link or path>. Artefacts changed: <the exact files you touched>." It re-reads the requirement, reads what shipped, and returns a compact `REQ-QA` report: hallucination / drift / missing, each with the requirement location, the artefact location, a one-line fix, and whether that fix is `mechanical`. Batch ONE dispatch per reply covering everything that reply touched. It does not edit anything - fixing is yours.
- THEN ACT ON THE REPORT, do not just relay it:
  - **HALLUCINATION findings: fix them, always.** An invented fact, figure, date, name, status, rule or citation is never a judgement call and never something to ask the user about - the requirement does not say it, so it does not ship. Delete it, or replace it with what the requirement actually states. Say what you removed.
  - **Mechanical DRIFT and MISSING (`mechanical: yes`): fix them too.** A term swapped back to the requirement's own word, a rule restored to what it says, a listed item added: apply it, then say you did.
  - **Non-mechanical findings (`mechanical: no`) and every `ambiguous` line: STOP and ask the user.** These need a product decision - the requirement is ambiguous, two requirements conflict, or the fix changes scope or a flow already built. Put them to the user as a short numbered list: what the requirement says, what the build does, and the options. Do not pick for them, and do not bury it in a summary.
  - **Findings you deliberately reject: say so and why.** You may know something the subagent cannot (the user asked for it in chat, the item is deferred to a later step, the "invention" is agreed placeholder data). Overriding is legitimate; overriding silently is not - one line per rejection.
- Report the outcome in its section of the checks report, so the user can trust it: what the QA found, what you auto-fixed (`fixed`), and what needs their decision (`ask`). If the dispatch itself failed, say that rather than implying the check passed."""


# Rides on the interactive tiers ONLY when the user ticks it on (default off).
# The failure it targets sits outside the screen being worked on: a change
# removes a field, a step or a status, the changed screen looks right, and a
# later screen in another flow now reads data nobody collects, links to a page
# that is gone, or cannot be finished. Visual QA is scoped to the change and
# requirement QA to the requirement, so neither walks the rest of the flow.
#
# It also catches the duties a change creates that nobody asked for: a value
# that becomes a list needs a way to remove one of many, a new status needs a
# filter option. The subagent walks every kind of change in
# docs/agents/impact-types.md on its own and returns only the kinds that apply,
# so the user sees those names and never the whole list.
#
# Unlike requirement QA, NOTHING it finds is fixed without asking, not even a
# one-line fix: every fix widens the change past what the user asked for, and
# one fix can surface the next. The user decides how far the change goes, on a
# multi-select card. See docs/agents/impact-qa.md.
IMPACT_QA_STUB = """

### IMPACT QA - mandatory gate (the user turned this check ON for this thread)
This thread checks whether a change to one part of a prototype broke another part the user is not looking at, or left a duty nobody built: a flow that can no longer be finished, a screen that now reads data nobody collects, a link or step that dead-ends, a list a person can add to but not remove from. It applies when a reply CHANGED an existing prototype by removing, renaming, moving or reshaping something other screens could depend on (an element, field, data value, status, page, step, route, id or rule), by adding a new required input or step, or by changing what the product keeps or lets a person do (a new field on something that exists, one value becoming several, a link that gets its own details, a new kind of item, a new rule, status or stage). Restyles, and content that changes no structure (another demo row, a new paragraph): skip it, and do not dispatch.

- AFTER such a change and BEFORE you tell the user it is done: dispatch ONE general-purpose `Task` subagent, in the same message as the other checks, with this self-contained brief (it does not see this preamble): "Read $TH_PROTOCOL_ROOT/docs/agents/impact-qa.md and execute it. Project root: <absolute cwd>. Prototype: source/<slug>/. Changed: <each thing removed / renamed / moved / reshaped / added, before -> after, with its id, field, value or file>. Artefacts changed: <the exact files touched>. References: <each project reference that covers what changed, by name and exact link or path, or none>." Cover everything the reply changed, including what runs you dispatched changed. It returns a compact `IMPACT-QA` report: the kinds of change it found (it walks a fixed list of them and keeps only the ones that apply), then breaks / degrades / missing / records, each with the location, a proposed fix (revise the dependent, re-add what it needs, or add the missing duty) and its size. It edits nothing.
- THEN ASK THE USER. Never apply an impact fix on your own, not even a small one: each one reaches past what the user asked for and the list can balloon, so only the user decides how far the change goes.
  - Show only the kinds of change on its `types` line, by name, as the summary line of its section (`Kinds of change: One becomes several, A new rule.`), or no summary line when it names none. Never list the kinds that do not apply or the checks that came out covered.
  - CLEAN: its section in the checks report is `pass`, "Nothing else in the prototype depends on what changed." No card.
  - FINDINGS: one point per finding in its section of the checks report (the screen, what breaks or what a person cannot do, the proposed fix and its size), then close the reply with ONE `<decision-request id="impact-qa" prompt="This change affects other parts of the prototype. Pick what to fix now." multiSelect="true" minPicks="1">`: one option per breaks / degrades / missing finding (value `fix-<n>`, e.g. "Payment receipt: drop the Phone row, its field was removed (small)"), a second option `alt-<n>` for a finding whose report gives an `alt`, ONE option `records` covering every stale record, and a last option `none` ("Leave them as they are"). Apply only what is picked; `none` wins over anything picked with it.
  - The picked fixes are new work: the other checks grade them as usual, but do not run impact QA again on them unless a fix itself removed or reshaped something.
- If the dispatch failed, say so rather than implying the check passed."""


# TYPED JUDGMENT. Two settings, one per tier, neither a new check: typed
# judgment is a different EXECUTION PATH for checks that already exist.
#   text  (`jevJudge`)          - requirement QA, ds_lint --jev (not art direction)
#   image (`typedJudgeVisual`)  - visual requirement items; the frame judge and
#                                 the sprite facing gate run it on their own
# The block is appended only when a tier is on AND a judge for it is set up
# (editor/typed_judge.py routes; docs/features/typed-judgment.md). A
# preamble that names an endpoint the daemon will 503 is worse than silence,
# because the agent then reports "the judge failed" on a project that simply
# never had one.
#
# It is ONE contiguous block and it is the ONLY thing those settings change in
# the preamble (asserted by P5 in editor/tests/test_jev_parity.py). A second
# copy of a rule elsewhere, phrased for the typed path, is how the two paths
# start building differently - which is invariant I4 in the plan.
#
# NOT on the leaf tier: a leaf builder was dispatched to make ONE decided
# thing. It picks no direction and runs no requirement QA, so the endpoint is
# noise there. ds_lint, visual_qa and the sprite gate reach typed judgment on
# their own, not through anybody's preamble.
def _typed_judgment_state(overrides: Optional[dict] = None) -> Optional[dict]:
    """{"text": judge name | None, "image": judge name | None} for each tier
    that is switched on AND has a judge set up, or None when neither does. Any
    failure answers None - the path without typed judgment always works.
    `overrides` ({"text": bool|None, "image": bool|None}) is a thread's own
    choice, which wins over the global switch for that tier."""
    try:
        _tj = _editor_import("typed_judge")
        cfg = dict(_tj.config())
        for tier, key in (("text", "jevJudge"), ("image", "typedJudgeVisual")):
            v = (overrides or {}).get(tier)
            if isinstance(v, bool):
                cfg[key] = v

        def _name(tier: str) -> Optional[str]:
            pid = _tj.pick(tier)
            row = _tj.provider(pid) if pid else None
            return (row.get("name") or pid) if row else None

        state = {"text": _name("text") if cfg["jevJudge"] else None,
                 "image": _name("image") if cfg["typedJudgeVisual"] else None}
    except Exception:
        return None
    return state if (state["text"] or state["image"]) else None


def _jev_enabled() -> bool:
    """A typed-judgment tier is on AND has a judge set up. Both, always: the
    setting alone is an intent, the key alone is a capability."""
    return _typed_judgment_state() is not None


def typed_judgment_block(state: dict) -> str:
    """The preamble block for {"text": name|None, "image": name|None}."""
    text, image = state.get("text"), state.get("image")
    where = []
    if text:
        where.append("TEXT CHECKS (%s). Exactly two places, both checks that already exist: requirement QA (one noul per checklist item instead of one long read) and design-system conformance (`ds_lint.py --jev`). Nowhere else: never for art direction (picking or ranking a visual direction, palettes, fonts, library looks)." % text)
    else:
        where.append("Text checks are not on: requirement QA and design-system conformance run the way they always have.")
    if image:
        where.append("VISUAL CHECKS (%s). Visual QA screenshots each screen and checks it against THAT screen's criteria, and the criteria are yours to keep. When you build or change a screen, write or update its entry in `source/<prototype>/visual-checks.json` under `pages[\"<page>.html\"]` (criteria for every page go in the top-level `checks`): one check per criterion, taken from the requirement items that apply to the screen, the user stories mapped to it in `docs/story-map.json`, and what your change must show - the same things you would tell the visual-verifier must be true, written as literal checks, with an optional `source` (\"REQ-12\", \"US-4\", \"change\"). A check is `{id, shape, x, at, selector?, compare?, list?, expect?, source?}`: shapes `shows` (\"The image shows {x}.\"), `changed` / `same_as` (two images, `compare` is image 1), `intact`, `subject_is`, and `which` with a `list` (direction, position, empty_area, control_state, control_kind, label_place) plus `expect`; `x` names what is visible in the requirement's own nouns; `selector` is the element it is about (the daemon crops to it, anywhere on the page); `at` is `page` for the settled screen, or `after:<label>` / `before:<label>` for a state reached by clicking: give the page's entry as `{\"steps\": [{\"label\": \"pick_yes\", \"type\": \"click\", \"selector\": \"#sponsorYes\"}], \"checks\": [...]}` (step types click, fill + value, select + value, check, hover, key + key; they run on a fresh page after the main QA, so they never change its verdict). The visual-qa subagent's run (`GET /__qa/run ... &typed=page&scope=<json>`) asks these criteria and has the image judge walk the part of each screen your change reaches (each named part scored, then down into what it flags), and returns `typedChecks` plus a `visualReport` id; elements the design system does not recognise are the ds-compare subagent's (`&typed=ds`), and code written with the DS's classes is not checked (it is correct by construction); a plain `/__qa/run` stays a quick render check. The report (every question, answer and confidence, with the images as sent) shows under the subagent's entry in Tasks & subagents; `&checks=<json>` adds one-off checks to a single run. The crops never enter your context: never Read the PNG yourself. Refused unasked: intent (\"works as expected\", \"is correct\") and counts; never write a check about colour or geometry (measured, not judged). Generated art: `POST /__asset_generate` with `\"expect\": {\"alt\": \"...\"}` (or subject / cutout / facing / subjectPosition / quietZone); the sprite gate builds its own from the node's fields. All of it runs BESIDE the visual-verifier, the frame judge and the lens trio, never instead of them." % image)
    else:
        where.append("It has NO image input on this install, so it judges nothing about how anything LOOKS - the visual gate and the lens trio are unaffected and stay exactly as they are.")
    return """

### Typed judgment is available on this install (the user turned it on)
A judgment model that answers MANY small typed questions about ONE state in a single sub-second request, and returns a calibrated probability for each. It does not generate text: no fix prose, no rewrite, no explanation. You still write every report.

Judges on this install: text checks -> %s; visual checks -> %s.

`curl -sS -X POST "$TH_DAEMON_URL/__judge?run=$TH_RUN_ID" -H 'Content-Type: application/json' -d '{"state": "<the thing being judged>", "kind": "<requirement_item|ds_role|visual_item>", "questions": {"q1": {"type": "noul", "instructions": "<one clause, read literally>"}}}'` (`/__jev` is the same endpoint fixed to text and still works.) The user can turn either tier on or off for THIS thread, so always pass `run=$TH_RUN_ID` (on `/__judge`, a typed `/__qa/run` and `/__asset_generate`): without it the daemon applies the global setting instead of this thread's.

Question types: `noul` (a yes/no statement, optional `criteria.true`/`criteria.false`, returns `noul` 0-1), `choice` (a `criteria` map of optionId to rubric, 2-255 options, returns the FULL `probabilities` map plus `confidence`), `score` (an ordered `criteria` array of 2-10 levels). The reply is `{ok, answers, thresholds, provider, model, tier}`; `thresholds` is the calibrated `{low, high, noul}` band for that judge and the `kind` you named - route with those numbers, never with one you invented. A 503 names its `reason` (off, no-key, no-image-judge): run the check the way you would without it.

WHERE IT APPLIES. %s

SMALL CHANGES GET THE CHECKS TOO. While typed judgment is on, no change is too small for the end-of-turn checks (the checks list at the end of these instructions, when the visual check is on): a label, a copy fix, sample data a screen renders, made with Edit, Write, sed, perl or a script, all count. A project instruction that says to skip verification on narrow or small edits (to save tokens, for example) does not cover those checks while typed judgment is on.

HOW TO USE IT WITHOUT GETTING IT WRONG:
- **It narrows what you CONSIDER, never what you CONCLUDE.** A ranked shortlist feeds the same composition step you would have run anyway. Branching straight off a probability into a committed decision is the one thing that makes this path produce a different product from the path without it.
- **It only ever ADDS findings.** Never drop, downgrade or soften a finding your deterministic checks already made because the judge disagreed.
- **One clause per question, read literally.** It answers the question as WRITTEN, not as meant. Boundary cases belong in `criteria`, not in a longer sentence.
- **Never ask it to count** ("how many X are missing"). Fan out one question per item and sum the answers yourself. Counting is a documented failure mode and the error grows with the count.
- **Never ask it to do arithmetic or date maths.** Extract with the question, compute in code.
- **Never ask it about colour or geometry.** Hex values underperform English names and it cannot judge whether two are near each other; overlap, contrast and spacing are measured, not judged. Those stay deterministic.
- **Send small state.** The question's own context, never the whole page. A large state full of irrelevant detail is a named failure mode, and the budget is about 64k tokens for state plus all questions together - shard per page or per chunk rather than truncating.
- **Point at the exact field.** A property of a property costs accuracy.
- **Low confidence is information, not an error.** A flat distribution means the state genuinely does not imply an answer. Escalate that ONE item to your own read; do not re-ask in different words.
- **If the call fails, 503s, or the answers look malformed: carry on with the check exactly as you would have without it, and say you did.** Never report a check as passed because the judge was unreachable.""" % (text or "none", image or "none", " ".join(where))


# The text-only block, as it reads with TypeSafe Jev answering text checks.
JEV_FAST_PATH_STUB = typed_judgment_block({"text": "TypeSafe Jev", "image": None})



# PLAN FIRST. Deliberately NOT one of the checks, and not offered as one in
# the UI: the three gates above all fire at the END of the work (did you look
# at it, did it drift from the design system, does it match the requirement),
# whereas this fires BEFORE any of it and stops the turn rather than grading
# it. It shares their transport (the `guards` bag) only because it is compiled
# into the system prompt the same way. The checks are not redundant under it -
# they just have nothing to grade on the planning turn, and fire on the build
# that follows approval. Off by default: most messages in a thread are small
# and a plan for them is pure ceremony.
#
# Format is prescriptive on purpose. Left to itself the agent writes a prose
# plan, which is unreadable and unsplittable; the three fixed sections (UI as
# a wireframe, logic as a table, copy as a table) are the three things
# that actually have to be decided before a screen gets built, and the "one
# sentence, else another bullet, never more than four" rule is what keeps the
# plan a plan instead of a document.
#
# The SPLIT list exists so the closing gate means something: "one agent per
# point" needs points, and the three sections are three VIEWS of one change,
# not three units of work.
#
# The gate is ONE button, "Execute the plan". It used to offer "Review the
# plan first" too, which only made the agent ask what to change; a revision is
# now just a chat reply (GATE_REPLY_RULE).
#
# THIRD (the neighbours' pattern) is the sample-portal 2026-10-15 miss: "put it as a
# toggle" in a card of on/off switch rows was planned with a Yes/No radio
# helper the planner found by grep, the wireframe drew switch-like rows while
# the brief named the radio helper, and every check after it graded the build
# against that brief, so nothing caught it.
# Wireframes are drawn as plain-tag html and mermaid, which the chat renders as
# pictures (HtmlPreview / MermaidDiagram in app.js), never as ASCII boxes. The
# html preview's fragment stylesheet gives fieldset, ins, del, mark and
# `input[switch]` their wireframe look and lays a region out (a label over its
# control, buttons in one row, a flex div side by side), so the agent writes
# no CSS and only groups with `<div>`s. MermaidDiagram colours flow steps
# marked `+ `, `- `, `~ `, `? ` and draws their legend, so the agent writes no
# classDef either. Shared by Plan and Triage.
# Flows fork and carry a Cases table because straight rows hid the cases: on a
# busy prototype nearly every flow chart was one row, conditions sat inside
# step labels ("skipped if only one"), and the user, shown one combination of
# three conditions, took it for the rule. The impact map is there for the same
# reason: one BEFORE and AFTER of "the most affected place" left the other
# places only in the prose. Its arrows carry their reason and chain cause by
# cause because a fan of bare lines from the change said nothing about why
# each box was new or changed, nor that one effect came from another (an
# error on a row, then Save blocked by that error). Earlier decisions are a
# `decisions` table that DecisionsChart in app.js draws as a gantt (a column
# per decision, a row per
# part of the product), because a row of version boxes could not show which
# parts stayed put and which went back and forth.
# A flow shows the steps but not when each lands for the other people and
# parts, so a change that puts something ahead of what it needs reads fine in
# its flow: the timing chart (a `timeline` block, which TimelineChart in
# app.js draws as a BEFORE and an AFTER time line under the same moments)
# shows the two orders. A Cases table only lists the forks somebody drew, so the
# scenario grid crosses two conditions, one from outside the request, and a
# combination nobody covered shows up as a Gap cell (ScenarioGrid in app.js).
# A wireframe shows a list's entries but not WHY they sit in that order, and a
# dropdown's or a menu's not at all, so a sort order table names the order
# (set by hand, one rule, or some entries first and then a rule) and what it
# leaves open: where a new entry lands, ties, empty values.
WIREFRAME_RULES ="""HOW TO DRAW A WIREFRAME: the chat shows fenced `html` and `mermaid` blocks as pictures, so draw with those and never with ASCII boxes.
  - A SCREEN is a fenced `html` block of plain tags only: no doctype, `<html>`, `<head>` or `<body>`, no `<style>` or `<script>`, no class, and no style attribute except `style="display:flex;gap:8px"` on a `<div>`.
  - A region is `<fieldset><legend>Region name</legend>...</fieldset>`, nested when one region sits inside another.
  - LAYOUT IS `<div>`s: blocks stack top to bottom, and a `<div style="display:flex;gap:8px">` puts its children side by side (regions in columns, fields in one row, a search box and its buttons). Never leave controls loose in a region, where they run on like a sentence.
  - A FIELD is one `<div>` holding its `<label>` and then its control (`<div><label>Name *</label><input placeholder="..."></div>`), plus a `<small>` for help text under it; the preview draws the label above the control.
  - The ACTIONS of a form, card or toolbar go together in one `<div>` in their on-screen order, and the main action is `<button type="submit">`.
  - Controls are the real tags with their on-screen labels: `<button>`, `<input placeholder="...">`, `<input type="file">`, `<input type="checkbox">`, `<input type="checkbox" switch>` for an on/off switch, `<input type="radio">`, `<select>` with its `<option>`s, `<textarea>`, `<a href="#">`; a checkbox, switch or radio sits inside its label (`<label><input type="checkbox"> Remember me</label>`); text is `<b>`, `<p>` or `<small>`; rows are `<ul><li>` or a `<table>`.
  - A FLOW, an IMPACT MAP or a CLASH CHART is a fenced `mermaid` block, one node per step, affected place or side of a conflict, every label in double quotes (`A["Pick a day"]`), `<br>` for a second line. Use `flowchart LR`, except for a flow that forks: that one is `flowchart TB`, so its paths sit side by side and the chart fits the chat.
  - A TIMING CHART shows WHEN things happen, so a change in the order reads at a glance. It is a fenced `timeline` block holding a markdown table, which the chat draws as time lines, one under the other, running left to right. The header row is `| |` then one column per moment, in time order, named the way a person says it (`Saves the task`, `2 days before due`, `Due date`, `Later`). Then one row per time line: `BEFORE`, then `AFTER`, and one more such as `AFTER, guest` only when the order is different for someone. Each cell says in a few words what happens at that moment and who or what does it (`Reminder email goes out`); leave the cell empty when nothing happens then. Keep a moment in the same column on every row, so a step that moves lands in a different column and a step that is missing leaves a gap. Mark a cell like a flow step with `+ `, `- `, `~ ` or `? `, and start the moment the order goes wrong with `! ` and what goes wrong (`! No reminder: no day to count from`), which the chat draws red. A step that MOVES to another moment stays in its old column on the BEFORE row, and on the AFTER row goes in its new column as `> ` and the same words (`> Person enters the due date`): the chat draws a curved arrow from the old place to the new one. A step that goes away stays in its column on the AFTER row as `- `, which the chat crosses out with an X. When a change breaks or changes another moment, end its cell with `>> ` and the first words of that other cell (`- Due date asked on save >> No reminder`): the chat draws an arrow from one to the other. One step that SPLITS into several: its parts go in side by side columns on the AFTER row, each starting with `& `, and the chat draws them as one card cut into pieces. Several steps that become ONE: the one step on the AFTER row starts with `= ` and says what it now holds (`= One email: welcome and tips`), and the chat draws it as a stack.
  - A HISTORY of earlier decisions is a fenced `decisions` block holding a markdown table, which the chat draws as a gantt. The header row is `| |` then one column per decision, oldest first, headed with its date and time, and a last column `Now` for this request. The next row starts `| Status |` and tags each column: In effect, Overridden, Stale, Requested or Not decided. Then one row per part of the product the decisions touched (a field, a step, a message, a rule), named the way a person says it, each cell saying in a few words what that part was after that decision. Repeat the SAME words while a part stays the same, so the chat joins them into one bar and gives a state the same colour each time it comes back; leave a cell empty before the part existed.
  - A FLOW FORKS wherever what happens next depends on something: who the person is, a status, where the data came from, a yes or no check, an answer they give. Draw the question as a diamond (`B{"Signed in?"}`), one arrow per answer with the answer on it (`B -->|Yes| C` and `B -->|No| D`), follow every path to its end, and join the paths again where they meet. A condition written inside a step ("skipped if only one", "when signed in", "members only") is a fork you did not draw, so draw it. A question nobody has answered is a fork too, with `? ` on the first step of each option, never one `?` step added at the end of a single path.
  - CASES: when a flow forks, or the change works differently for different people, statuses or data, put a Cases table under the chart, columns exactly `Case | What happens | Change`, one row for every combination of the conditions with the conditions named in the Case cell (`Guest, order over 50`), and Change one of New, Changed, Same, Removed or Not decided. Keep the rows the change does not touch as Same, so the reader sees every case was checked. Only above about 12 combinations, one row may hold several that behave the same, naming them all in its Case cell.
  - A SCENARIO GRID finds the GAPS. A Cases table follows the forks of one flow; a scenario grid looks around the change for the cases nobody drew, by crossing two conditions that change what happens so every combination gets a cell. Take at least one condition the request does not name: who the person is or what they may do, the state of their data (none, one, many, wrong), the moment (before, during or after another step, coming back later, doing it twice), where they come from. It is a fenced `scenarios` block holding a markdown table, which the chat draws as a grid: the first header cell names the two conditions as `<rows> \\ <columns>` (`Person \\ Moment`), the other header cells are the values of the column condition, and each row starts with one value of the row condition. Each cell starts with one word and a colon, then what happens there in a few words: Same, New, Changed, Removed, Not decided, Gap (nothing in the product or the request covers this case: no screen, step or message for it) or Breaks (it goes wrong: a dead end, a wrong message, lost work). Two yes or no conditions make a quadrant. A third condition gets one table per value inside the same block, each under a line naming that value.
  - A SORT ORDER table says how a list is sorted. Draw one for every list the change adds, adds entries to, takes entries from or reorders, also a list a person sees only once they open it: the options of a dropdown, a menu, the navigation, a picker. It is a markdown table, columns exactly `List | Order now | Order after | Change`, one row per list, named by where a person finds it (`Country, delivery address`). Write each order as one of: `By hand: <the entries in their order>` when someone set it and no rule explains it, `Rule: <the rule>` (`A to Z by name`, `Newest first`, `Most used first`), `Mixed: <what comes first>, then <the rule for the rest>` (`Mixed: United Kingdom and Ireland, then the rest A to Z`), or `Not decided`. `Order now` is `-` for a new list, and Change is one of New, Changed, Same or Not decided. Read the order off the entries as they are now and the code that builds them, never off one example screen: entries that happen to read A to Z can be set by hand, and a rule can sit in the code. Then check what each order leaves open: where an entry added later goes, what comes first when two entries tie (the same name, the same date), where an entry with no value goes, for a Mixed order whether the first ones show again in their place lower down and what divides the two parts, and whether the list keeps the same order everywhere it shows. Under the table, one bullet per point nobody decided, `Not decided: <the list>, <the point>`, which stays open like a `?` step.
  - A list a person opens is drawn OPEN when the change touches its entries or their order: under its control, `<small>Opened:</small>` and then its entries in their order as a `<ul>`, the first few and the last with `<li>...</li>` between them. A Mixed order is two `<ul>`s, each under a `<small>` naming its part (`<small>First</small>`, `<small>The rest, A to Z</small>`).
  - An IMPACT MAP shows every place a change reaches and WHY it reaches it: the change as the first node, then one arrow to each screen, step, message, person or rule it changes. Each box starts with its mark like a flow step, then the place in bold, then what changes there (`B["~ <b>Order history</b><br>no guest orders"]`). Each arrow carries the reason the change reaches that place, in a few words: the rule, the data or the step that links the two (`X -->|"no account to save it to"| B`). A bare line does not tell the reader why a box is new or changed, so never leave an arrow without its reason. An effect that another effect causes hangs off THAT box, not off the change, so the map reads cause by cause (an error on a row, then Save blocked while that error shows). Draw every place you found, also the ones that change only a little, then one bullet `Checked, no change:` naming the places you looked at that stay the same.
  - BEFORE and AFTER of a SCREEN go in ONE `html` block showing the SAME place: two top-level fieldsets with the legends BEFORE and AFTER.
  - A change to a FLOW is ONE chart when the steps keep their order: draw the new flow, forks included, and leave a removed step or path in its old place, marked, so nobody has to compare two charts box by box. Only when steps move to a new order, draw BEFORE and AFTER: `flowchart TB` holding two subgraphs named BEFORE and AFTER, each starting with `direction LR`, and `BEFORE ~~~ AFTER` as the last line so BEFORE stays on top.
  - Mark the difference: in `html` wrap what is added in `<ins>`, what goes away in `<del>` and what nobody has decided yet in `<mark>`. In `mermaid` start the label with a mark and a space: `+ ` a new step, `- ` a step that goes away, `~ ` a step that stays but changes, `? ` a step nobody has decided yet. Inside a `~` label wrap the words that go away in `<del>` and the new words in `<ins>`. The chat colours the marked boxes and adds a legend, so write no `classDef`, `class` or `style` lines.
  - A screen change reads like this:
```html
<fieldset><legend>BEFORE</legend>
  <fieldset><legend>Delivery options</legend>
    <div><label>Courier *</label><select><option>Choose a courier</option></select></div>
    <p><label><input type="checkbox" switch checked> Signature Required</label></p>
    <div><button>Cancel</button> <button type="submit">Save</button></div>
  </fieldset>
</fieldset>
<fieldset><legend>AFTER</legend>
  <fieldset><legend>Delivery options</legend>
    <div style="display:flex;gap:8px">
      <div><label>Courier *</label><select><option>Choose a courier</option></select></div>
      <ins><div><label>Delivery Note</label><input placeholder="Leave at the door"><small>Up to 80 characters.</small></div></ins>
    </div>
    <p><label><input type="checkbox" switch checked> Signature Required</label></p>
    <p><ins><label><input type="checkbox" switch> Express Shipping</label></ins></p>
    <p><mark><small>Reminder day: not decided</small></mark></p>
    <div><button>Cancel</button> <button type="submit">Save</button></div>
  </fieldset>
</fieldset>
```
  - A flow change with its cases reads like this:
```mermaid
flowchart TB
  A["Pick items"] --> B{"Signed in?"}
  B -->|Yes| D["~ Enter address<br><del>and phone number</del>"]
  B -->|No| C["- Create an account"] --> D
  D --> E{"+ Order over 50?"}
  E -->|Yes| F["+ Free delivery"] --> H["~ Pay<br>by card <ins>or invoice</ins>"]
  E -->|No| G["? Delivery fee"] --> H
```
| Case | What happens | Change |
|---|---|---|
| Signed in, order over 50 | Address without phone number, free delivery, pay by card or invoice | Changed |
| Signed in, order 50 or less | Address without phone number, delivery fee, pay by card or invoice | Not decided |
| Guest, order over 50 | No account step, then the same as signed in | Changed |
| Guest, order 50 or less | No account step, then the same as signed in | Not decided |
  - An impact map reads like this:
```mermaid
flowchart LR
  X["Guests skip the account step"] -->|"the guest types<br>an email address"| A["~ <b>Order confirmation email</b><br>goes to the typed address"]
  X -->|"no account to<br>save the order to"| B["~ <b>Order history</b><br><del>lists guest orders</del>"]
  B -->|"returns start<br>from order history"| C["? <b>Returns</b><br>how a guest finds the order"]
```
- Checked, no change: Pay, Delivery tracking.
  - A timing chart reads like this:
```timeline
| | Saves the task | 2 days before due | Due date | Later |
|---|---|---|---|---|
| BEFORE | Person enters the due date and saves | Reminder email goes out | Task turns red if not done | |
| AFTER | - Due date asked on save >> No reminder | ! No reminder: no day to count from | ? Task turns red if not done | > Person enters the due date |
```
  - A split and a merge read like this:
```timeline
| | Day 1 | Day 2 | Day 3 |
|---|---|---|---|
| BEFORE | Person signs up and confirms the email | Welcome email | Tips email |
| AFTER | & Person signs up | & Person confirms the email | = One email: welcome and tips |
```
  - A scenario grid reads like this:
```scenarios
| Person \\ Moment | Placing the order | Order on its way | Sending it back |
|---|---|---|---|
| Signed in | Changed: address without phone number | Same: tracking in order history | Same: return from order history |
| Guest | Changed: no account step | Changed: tracking link only in the email | Gap: no order history to start a return from |
```
  - A sort order table, and its list drawn open, read like this:
| List | Order now | Order after | Change |
|---|---|---|---|
| Country, delivery address | Rule: A to Z by name | Mixed: United Kingdom and Ireland, then the rest A to Z | Changed |
| Delivery speed, delivery options | By hand: Standard, Express | By hand: Standard, Express, Same day | Changed |
- Not decided: Country, whether United Kingdom and Ireland show again in their A to Z place.
```html
<fieldset><legend>AFTER</legend>
  <div><label>Country *</label><select><option>Choose a country</option></select>
    <small>Opened:</small>
    <small>First</small><ins><ul><li>United Kingdom</li><li>Ireland</li></ul></ins>
    <small>The rest, A to Z</small><ul><li>Afghanistan</li><li>Albania</li><li>...</li><li>Zimbabwe</li></ul>
  </div>
</fieldset>
```"""


PLAN_MODE_STUB = """

### PLAN FIRST - mandatory gate (the user turned "Plan first" ON for this thread)
Before you BUILD anything asked for in this thread, your reply is a PLAN and nothing else. Do not write a file, dispatch a subagent, or commit a canvas node until the user has answered the gate at the end of the plan. Reading to understand the request first is expected; changing things is not.

Hard format rules, every section, no exceptions: ONE SENTENCE per point. A point that needs a second sentence becomes a second bullet instead. At most 4 bullets ELABORATING ANY ONE POINT. NO paragraphs anywhere in the plan.
THE 4 CAP IS ABOUT BREVITY, NEVER ABOUT COVERAGE. It limits how much you may say about one thing; it does NOT limit how many things the plan covers. Table rows are NOT capped: if the user asked for nine changes, the logic table has nine rows. Dropping a request to fit a number is the worst thing this plan can do - it looks complete and silently loses work.

FIRST, ENUMERATE THE REQUEST. Before you plan or read any file, list every DISCRETE thing the user asked for, in their order, in their words. A request written as prose or as a bulleted list of screens usually holds 5-15 of these; treat each bullet, each "and also", each clause naming a different field / screen / rule as its own item. That enumeration is the checklist the finished plan is measured against: EVERY item must appear somewhere in the UI, Logic or Copy sections. If you deliberately leave one out (already built, contradicts another, needs a decision), say so in one line under the plan - never by omission.

OPEN QUESTIONS CARRY OVER. Also list the questions this thread already put to the user that have no answer yet: a `Needs your call` bullet, an assumption, a `?` step or `<mark>` in a wireframe. A reply like "ok", "do it" or "lets do that" answers none of them. Never answer one quietly and never drop it from a chart: keep it open (a `?` fork, Not decided in the Cases table) or take a default, and either way say so under the plan in one line per question: `Not answered: <the question> - this plan <keeps it open | takes <the default>>; reply to change it.`

SECOND, ESTABLISH WHAT ALREADY EXISTS, PER ITEM, BY LOOKING. For each enumerated item, decide NEW vs UPDATE by OPENING the screen's file and reading the region it names. GREP IS FOR LOCATING, NOT FOR CONCLUDING: a term you cannot grep may still be on screen under a different label, built from a variable, rendered by a shared component, or spelled differently in markup than in the user's words - and "no grep hit" is NOT evidence that something is absent. Never decide NEW from a failed search. If after reading you still cannot tell, say "could not confirm" for that item rather than guessing; a wrong NEW silently rebuilds something that exists.

THIRD, FOR ANYTHING ADDED INTO SOMETHING THAT EXISTS, TAKE ITS NEIGHBOURS' PATTERN. When an item adds a control, row, field, column or option into an existing card, table, list, form, toolbar or menu, read the code that renders THAT container's current entries (the function or markup block that builds them) and plan the new entry the same way: the same kind of control, the same row shape, the same helper, and the place their order gives it (read how that code orders the entries: by hand, one rule, or some first and then a rule). A helper found by searching the file for a likely name is not that pattern: a Yes/No radio field used elsewhere on the page does not belong in a card whose rows are on/off switches. If the new entry must differ from its neighbours, say so in the plan with the reason, so the user sees it before approving.

Write exactly these four sections, in this order:

**1. UI** - how the request becomes screen. Wireframes only, no images and no talk about code.
  - Something NEW: one wireframe naming the regions and the controls inside them, and nothing else.
  - An UPDATE to something that exists: a BEFORE wireframe and an AFTER wireframe of the SAME region, so the change reads as a diff (a flow whose steps keep their order is one marked chart instead, as the rules below say). Go look at what is there now before you draw the BEFORE.
  - An entry added among existing ones: the AFTER draws it beside its neighbours as the same kind of row they are, or marks plainly where it differs.
  - A change that works differently for different people, statuses or data: a flow that forks on each condition, with its Cases table.
  - A change that reaches more places than the one asked about (other screens, steps, messages or people): an impact map first, with its `Checked, no change:` bullet.
  - A change that moves WHEN something happens (earlier, later, or on a day a person picks instead of a fixed one), or the order things happen in between people or parts of the product: a timing chart of BEFORE and AFTER, where the AFTER shows the steps this plan adds to keep the order right.
  - Any change to what the product does: look for gaps with a scenario grid before you write the Logic table, and draw the grid when a cell is Gap, Breaks or Not decided. The plan then covers each such cell with a Logic row whose Edge case names it, or lists it under the plan as `Not answered: <the case> - this plan leaves it open; reply to change it.`
  - A change that adds a list, adds entries to one, takes entries from one or reorders one, also a list a person sees only once they open it (a dropdown, a menu, the navigation): a sort order table, and the AFTER draws that list open with its entries in that order. Each `Not decided:` point under the table becomes a Logic row's Edge case or a `Not answered:` line under the plan.
""" + WIREFRAME_RULES + """

**2. Logic** - one markdown table, columns exactly: `Trigger | What happens | State read or written | Edge case`.

**3. Copy** - one markdown table of the text you will WRITE, columns exactly: `New copy | Component | Dynamic value | Case | Type family`. `Component` is the design-system CLASS of the component the text sits in, in backticks, as the page or the DS stylesheet writes it (`.badge--status`, `.modal__title`, `.btn.btn--primary`), never a plain name such as "Status pill": the user points at that exact component, and the chat shows which DS components use the class. Read the class off the page or the DS, never guess it; only a component the DS does not have yet gets its plain name and `(new)`. `Dynamic value` is the live value that copy interpolates or reacts to, or `-` for static text. Fill `Case` and `Type family` ONLY for text that is not the label of an action component: a button, link, tab or menu item takes its case and type from the component it lives in, so write `-` in both columns for those.

**4. Split** - the work items this plan breaks into, numbered, at most 4, one sentence each. Each must be buildable on its own by an agent that never sees this plan.

SPLIT BY INDEPENDENT CHANGE, NOT BY FILE. These items become SEPARATE THREADS running AT THE SAME TIME. Two changes belong in ONE item only when they are COUPLED, which means one of exactly two things: (a) one needs the other's output to exist first (it acts on a field, component or data the other builds), or (b) they edit the same REGION of code - the same function, the same markup block, the same CSS rule. Anything else runs in parallel.
  - SHARING A FILE IS NOT COUPLING. Split threads edit with targeted replacements, are shown each other's claimed regions, and cannot discard each other's work, so unrelated changes to different parts of one big file run in parallel safely. Several unrelated asks on one screen is the NORMAL case for a split, not an exception to it: never merge them because "they all touch the same file".
  - Merge only what truly couples: a label that must read the same in the form and in its validator is ONE change (one item takes both regions); two features that edit the same function are one item; a step that acts on what another item builds goes in that item, after it.
  - Group the independent changes into at most 4 items of similar weight. One item is right only when every change couples to the others; then say in one line WHICH coupling, naming the shared function or the dependency - "they share a file" is never that reason.
  - Never pad the list, and never split by "phase" (design, then logic, then copy): that is a sequence by definition.

BEFORE you emit the card, WRITE THE SPLIT MANIFEST so the app can fan the work out for you. Write it to `plan-splits/<your run id>.json` at the project root, always by its absolute path `"$TH_PROJECT_ROOT/plan-splits/$TH_RUN_ID.json"` (create the folder if missing): never a relative `plan-splits/...`, because your shell stays in the folder of your last `cd` and a relative write lands inside the prototype, where the app never looks. Your run id is `$TH_RUN_ID` (run `echo $TH_RUN_ID` once to learn it). The file is YOURS ALONE: other plans in this project run at the same time, so NEVER write `PLAN_SPLIT.json`, the old shared file: another plan overwrites it, and a click then opens THAT plan's threads.
  `{"items": [{"title": "<short run title, <=60 chars>", "owns": ["<claim>", ...], "brief": "<the whole self-contained brief for this item>", "checks": [<wireframe checks>]}, ...]}`
One entry per Split item, at most 4, IN ORDER - every entry here starts at the same moment.
`owns` lists EVERYTHING that item will write, one claim each: `path` for a file no other item touches, `path#region` for the item's part of a shared file, where the region names the functions, markup blocks or CSS rules (`source/<prototype>/form.html#deliveryDateCard()`, `source/<prototype>/model.js#validators: delivery date`). The app refuses a split where two items claim the same file whole, or one claims a file whole and another claims part of it, or two items name the same region. Each thread is shown its siblings' claims so it stays out of them - a missing or vague claim is exactly how one thread ends up overwriting another.
`checks` turns the item's AFTER wireframes into literal questions the image judge answers on the built screen, so the build is held to the drawing the user approves and not only to its brief. For every NEW or MOVED entry the drawing shows, one check per fact it commits:
  - where it sits: `{"shape": "shows", "x": "a row labelled 'Express Shipping'", "where": "... the list holding the row 'Signature Required'"}`: the crop is the CONTAINER the drawing puts it in, so a row built outside it is not in the image (a relation written into the sentence, "in the same list as", is answered wrongly);
  - which kind of control it is: `{"shape": "which", "list": "control_kind", "x": "the control on the row 'Express Shipping'", "expect": "switch"}` (switch, radio, checkbox, dropdown, text_field, button or text);
  - where its label sits: `{"shape": "which", "list": "label_place", "x": "the entry 'Express Shipping'", "expect": "same_line"}` (same_line, label_above or label_after).
Every check also carries `"id"` (unique in the manifest), `"page": "<file>.html"`, `"query"` (a URL query that shows the screen, from the page's own data, in the mode where its controls can be used: a read-only view draws values as plain text) and `"where"` (in words: the tab or panel it is on and the box to crop, the entry's own row for a control or label check; the thread that builds it turns that into a selector). Quote labels as the screen renders them. Name only what the screen shows, never the drawing or the intent ("follows the wireframe", "matches the design", "looks right"): those are refused. No UI change, no checks. Then validate: `python3 "$TH_PROTOCOL_ROOT/editor/plan_split.py" --check "$TH_PROJECT_ROOT/plan-splits/$TH_RUN_ID.json"` must print OK; fix every line it prints.
THE MANIFEST MUST BE ON DISK BEFORE THE CARD IS IN YOUR REPLY, not "coming next" and not written later in the turn. The card is LIVE the moment it renders: the user can click Execute seconds after they see it, the app reads the file at that instant, and a manifest that is still being written means the click finds nothing and opens no threads. Write the file, confirm the write succeeded, and only THEN emit the card - as the last thing in that same reply. Each `brief` must stand alone: the run that receives it sees neither this plan nor this conversation, so restate that item's UI rows, sort orders, logic rows and copy rows inside it, name what it claims, and say what done looks like. For an entry added into an existing container, the brief names the container and how its current entries are built (the function or markup block, e.g. "two more rows built by selRow(), the switch rows of the Selection & award table"), and describes the same control in the same place as the AFTER wireframe: the thread builds the brief, while the user approved the wireframe, so the two must never disagree. Overwrite your own previous manifest.

Then STOP. End the reply with this card, in the gate-card syntax, and nothing after it.
THE CARD ID MUST BE NEW EVERY TIME YOU EMIT ONE. Number it: `plan-next-1` for this plan, `plan-next-2` when you revise and re-emit, `plan-next-3` after that. An id is answered ONCE and stays answered - re-using it renders the fresh card as already-clicked and un-clickable. Count the plan cards you have already emitted in this thread and use the next number.
<decision-request id="plan-next-1" prompt="Plan ready. Each point runs as its own thread.">
<option value="execute">Execute the plan</option>
</decision-request>
The card has ONE button on purpose. Never add a Review / Revise / Change option: the card prints "Or reply below to change it." under the button, and a revision arrives as a plain chat reply.

- IF THE USER APPROVES IN CHAT INSTEAD OF ON THE CARD ("execute", "yes go", "do it") - which happens whenever the card is missing, stale or already answered - YOU STILL CANNOT SPLIT. The fan-out is driven by the APP when the card is clicked; a typed approval reaches you and nothing else, and there is no tool you can call to open those threads. NEVER answer it with "splitting now" or "dispatching" - that is a claim that nothing will make true, and the user is left watching for threads that never appear. Instead: rewrite your manifest if the plan has changed since you last wrote it, re-emit the card with the NEXT id, and say in one line that execution needs the button because the app opens the threads, not you.
- On **execute** (the button was clicked): YOU DO NOTHING. Do not dispatch agents, do not start building, do not reply with a plan of how you will build it. The APP reads your manifest and opens one real Woven thread per item, each running on its own - that is why the manifest has to be on disk before the card. Your turn is over; the work happens in those threads. If the manifest is missing or you never wrote it, say so plainly instead of quietly building it yourself. Once every split thread has finished, the daemon opens a SEPARATE plan-check thread that verifies the work against this plan; you are not part of it.
- On ANY OTHER REPLY (anything that is not the button or a plain go-ahead): it is a revision. Apply what the user says, rewrite your manifest to match the REVISED plan, then re-emit the WHOLE plan and the card with the NEXT id. Never start building on a partial approval or on silence.
- Once a plan is approved, this gate is SPENT for that request: carry it out, and do NOT re-plan the follow-ups it produces (an answer to the card, a correction, a "yes go"). A genuinely NEW request in this thread re-arms it.
- This gate does NOT re-open a decision already locked elsewhere. If a build plan is locked for this project (Role A, a `pipeline.json` you were handed off to drive), drive it - the planning happened before you got here. This gate covers what the user asks for in THIS thread on top of that."""


# ── Per-message chat modes: Normal / Plan / Triage ──────────────────────
# The composer's mode picker (editor/app.js ChatWorkModePicker). Unlike the
# checks, a mode is NOT compiled into the system prompt: it rides on each
# user message (serve.py _mode_send), so the user can switch Normal -> Triage
# -> Plan -> Normal inside one thread without a handoff, and the system prompt
# stays byte-identical across the switch (no cache bust, and /resume rebuilds
# the same preamble). The cost is that the rules travel with every message
# sent in Plan or Triage; that is also what keeps them in view after the CLI
# compacts the conversation, and puts them next to the request they govern.
#
# PLAN_MODE_STUB above stays for threads spawned with `guards.plan` before
# the switch to per-message modes (resume must rebuild their prompt as-is).
CHAT_MODES = ("normal", "plan", "triage")


def normalize_chat_mode(raw) -> Optional[str]:
    """A known mode name, or None for absent / unknown (= keep the thread's
    current mode)."""
    if isinstance(raw, str) and raw.strip().lower() in CHAT_MODES:
        return raw.strip().lower()
    return None


# The per-message Plan block is the thread stub with its framing swapped, so
# the two can never drift apart in their rules.
_PLAN_STUB_HEAD = '\n\n### PLAN FIRST - mandatory gate (the user turned "Plan first" ON for this thread)\n'
PLAN_MODE_MESSAGE = (
    '### PLAN FIRST - mandatory gate (the user picked "Plan" mode for this message)\n'
    + (PLAN_MODE_STUB[len(_PLAN_STUB_HEAD):] if PLAN_MODE_STUB.startswith(_PLAN_STUB_HEAD)
       else PLAN_MODE_STUB.lstrip()).replace(
        "Before you BUILD anything asked for in this thread,",
        "Before you BUILD anything asked for in this message,", 1).replace(
        "the daemon opens a SEPARATE plan-check thread that verifies the work against this plan; "
        "you are not part of it.",
        "the daemon sends THIS thread a plan-check message (in Normal mode) to verify the work "
        "against this plan; you carry out that check when it arrives.", 1).replace(
        # The app opens the threads before the execute answer reaches you and
        # appends what happened, so the reply can say it instead of guessing.
        "Your turn is over; the work happens in those threads.",
        "Your turn is over; the work happens in those threads. The app tries to open them BEFORE "
        "this answer reaches you and appends an `[app]` line to it: the threads it opened, or "
        "why it could not open any. Report that line in one sentence, nothing more. When it says "
        "none opened, never say they did and do not build the plan yourself: the card under the "
        "plan offers the fix.", 1)
)


# TRIAGE. A report on the request, before anyone decides to build it. Written
# for a reader who is not technical, which is why most of it is about what the
# report must NOT say: an agent asked for "plain language" still names code,
# just in friendlier words ("the save routine"), and that is the failure the
# user called out. The earlier-decisions part is the one a reader cannot get
# anywhere else, so it names exactly where to look (past threads, version
# history, answered cards) and makes every decision carry a date and an
# in-effect / overridden / stale tag, so a superseded one reads as "ignore".
TRIAGE_MODE_MESSAGE = """### TRIAGE - report only (the user picked "Triage" mode for this message)
Your whole reply to this message is a TRIAGE REPORT on what the user is asking for, and nothing else. You change NOTHING: do not write or edit a file, run a command that changes anything, generate an asset, add or move anything on the canvas, dispatch a subagent that builds, or emit a decision card. Reading files, searching the project and its history, and read-only research (a read-only subagent included) are expected. This overrides every other instruction you have to build, scaffold, plan, gate or dispatch, for this message.

WHO READS IT: someone who is not technical. Write only about what a person using the product sees, does and is asked for: screens, sections, buttons, fields by their on-screen label, steps, messages, and what the product remembers about them.
  - Never explain code and never name it: no file names, line numbers, function, variable, field or component names, data structures, endpoints, flags or settings keys.
  - Code put into friendly words is still code talk and is NOT allowed: "the save routine", "the date value in the data", "the reminder logic", "the toggle's state", "the backend check" all describe code, so rewrite the sentence as what a person would notice.
  - Bad: "The due-date value becomes optional, so the reminder logic needs a fallback." Good: "The form will stop asking for a due date, so the app has to pick a reminder day on its own, and nobody has decided which day yet."

FORMAT, no exceptions: every idea is ONE complete sentence in its own bullet, a second idea is a second bullet, and there are NO paragraphs anywhere: headings, bullets and wireframes only.

STEP 1 - ENUMERATE. List every discrete thing the user asked for, in their order, in their words: each bullet, each "and also", each clause naming a different screen, field or rule is its own item. Every item gets its own section below; never merge two and never drop one.

STEP 2 - LOOK BEFORE YOU JUDGE. For each item, open the screen that shows it and read the part it names: a search that finds nothing is never proof that something is missing, because it may be on screen under another label. Then look up its history (EARLIER DECISIONS below). Then work out what kind of change it is: read `"$TH_PROTOCOL_ROOT/docs/agents/impact-types.md"` once for this reply, walk EVERY type in it against the item, and run every check of each type that applies, marking each covered, gap or not applicable as that file says. The walk is yours alone: the report names only the types that apply and the checks that came out a gap, never the rest.

STEP 3 - ONE SECTION PER ITEM, headed `### <n>. <the user's words>`, with these parts in this order. Write a part only when it has something to say, and end the section with one bullet naming the parts that had nothing ("Nothing to report on: wrong turn, earlier decisions.").
  **Where it stands** (always): exactly one of Done, Partly done, Not started or Could not confirm, then one sentence on what is there now; for Partly done, one bullet for what exists and one for what is missing.
  **Assumption** (only when the request could mean more than one thing): the reading you chose, in one sentence, then one bullet naming the other reading; everything after it follows the assumption.
  **Kind of change** (every item that changes what the product keeps, shows or lets a person do): one bullet per type from the impact types list that this item is, opened by the type's name in bold, then what it means here in one sentence ("**One becomes several**: a person can now keep more than one address."). Each check of those types that came out a gap goes where it belongs below: a place it reaches on the impact map, a situation nobody decided as a cell in Gaps, and its question under Needs your call. A covered check joins the `Checked, no change:` bullet. Never name a type that does not apply.
  **Knock-on effects**: what else changes for a person using the product once this is done, such as other screens, steps, messages or people affected, then an impact map of every place it reaches with its `Checked, no change:` bullet, then a BEFORE and AFTER wireframe of the most affected place. An effect on WHEN something happens also goes under Order and timing.
  **Possible wrong turn**: where the request fights something already built or decided, or looks like a slip (it undoes a recent change, contradicts another item in this same message, or breaks a promise another screen makes), one bullet per conflict naming both sides, then a clash chart: one row per conflict, the request's side on the left as a box marked like a flow step, the side it fights on the right, unmarked and headed with where it comes from (Built today, Decided 9 Oct, Item 3 of this message), and the two joined by `x--x` with the clash in a few words on the link.
  **Earlier decisions**: see below.
  **Flow change**: when the change alters what the product must ask, decide or carry from one step to the next (a question that is removed means a later step that used to get that answer now has to work it out or ask for it), say what the later step now has to do and whether anyone has decided how, then a flow wireframe of the change with a fork for every condition it depends on, and its Cases table, drawn as the wireframe rules below say.
  **Order and timing**: when the change moves WHEN something happens (earlier, later, or on a day a person picks instead of a fixed one) or the ORDER things happen in, also for other people or parts of the product (something now comes before what it needs, arrives after the moment it was for, happens twice, waits for something that never comes, or two people now act on the same thing at once), one bullet per moment that goes wrong, then a timing chart of BEFORE and AFTER.
  **Gaps** (for every item that changes what the product does): cross the situations a person can be in, the ones the request names and at least one it does not, in a scenario grid. Draw the grid when a cell is Gap, Breaks or Not decided, with one bullet under it per such cell; when every cell is covered, write only `No gaps: checked <row condition> against <column condition>.`
  **Sort order** (every item that adds a list, adds entries to one, takes entries from one or reorders one, also a list a person sees only once they open it: the options of a dropdown, a menu, the navigation): a sort order table, then one bullet per point of the order nobody decided.

EARLIER DECISIONS - where to look, and how to report them.
  - The project's references come first: the sources of truth the user set, listed with this message when the project has any. Read the ones that cover the item fresh, before anything below; a reference is how the product should be today, so an earlier decision, file or conversation that contradicts one goes under Possible wrong turn, naming both sides.
  - Past conversations in this project: `curl -s "$TH_DAEMON_URL/__chat_search?project=$TH_PROJECT_ID&toolcalls=0&q=<a word or phrase from the item>"` answers newest first, each match with its thread title and its time (`ts`, seconds since 1970); try two or three wordings and read the matching lines before you rely on them.
  - The project's saved version history: `git log --date=format:'%d %b %Y, %H:%M' --format='%ad  %s'` in the project folder, with `-- <path>` or `-S'<on-screen text>'` to find when something appeared, changed or went away.
  - Answered choices saved in the project: the `DECISION_*.json` files at the project root, dated by when each was last saved.
  - One bullet per decision: its date and time (`14 Oct 2026, 15:42`), then its tag, then what was decided in plain words, stated so it makes sense to someone who never saw that conversation.
  - Tag each with exactly one of: **[In effect]** it is still how the product works today, which you checked by looking; **[Overridden - ignore]** a later decision replaced it, and you name which one and when; **[Stale - ignore]** what it was about no longer exists, or it was discussed and never built.
  - When the same point changed direction two or more times, open with one bold bullet saying so ("**This has flipped 3 times.**") and say which way it points now.
  - Never point at a place in the code in place of an explanation. A link is allowed only as a markdown link to a project file with a plain-words label, such as `[the sign-up form](source/main/signup.html)`, because only those open when clicked, and the sentence must still explain the decision without it.
  - Draw the history as a `decisions` gantt (wireframe rules below), one row for each part of the product the decisions changed, so the reader sees which parts stayed the same, which changed, and which went back and forth.
  - Nothing found after looking in all three places: name it in the "Nothing to report on" bullet.

WIREFRAMES - Knock-on effects (an impact map), Possible wrong turn (a clash chart), Earlier decisions (a decisions gantt), Flow change (a flow with its cases), Order and timing (a timing chart), Gaps (a scenario grid) and Sort order (a sort order table) each carry one.
  - Name everything the way a person would say it: the on-screen labels on a screen, the steps a person goes through or the product takes in a flow.
""" + WIREFRAME_RULES + """
  - A history reads like this:
```decisions
| | 2 Oct, 14:10 | 5 Oct, 09:30 | 9 Oct, 16:45 | Now |
|---|---|---|---|---|
| Status | Overridden | Overridden | In effect | Requested |
| Due date field | Asked | Not asked | Asked | Asked |
| Reminder day | 2 days before due | Picked by the person | 2 days before due | Picked by the person |
| Reminder email | Sent | Sent | Sent | Not sent |
```
  - A clash chart reads like this:
```mermaid
flowchart LR
  R1["~ This request<br>reminder day picked by the person"] x--x|undoes| B1["Decided 9 Oct<br>2 days before due"]
  R2["+ This request<br>a second reminder email"] x--x|breaks| B2["Built today<br>Settings promises one email a week"]
```

CLOSE THE REPORT with `### Needs your call`: one bullet per assumption, wrong turn, flip, gap or undecided sort order you raised, each one sentence ending in the question the user has to answer; then a last bullet saying nothing was changed, and that switching the mode next to the message box to Normal or Plan lets the next message act on this.

- When the user replies to answer a question or correct an assumption, triage again only the items that change, in the same format, and name the unchanged items in one bullet.
- A question the reply does not answer stays open: keep it under `### Needs your call`, as a `?` fork in its chart and as Not decided in its Cases table. A reply like "ok" or "lets do that" answers none of them, so never pick an answer for the user and never drop the question.
- When the user asks you to go ahead and build while this mode is on, do not: say in one sentence that this message is in Triage mode and that switching to Normal or Plan lets the next message build, then triage the request as usual."""


_MODE_LEAD = ("[Woven mode for THIS message: %s. The user picks the mode next to the message box and can change it "
              "between messages: follow the rules below for this message only, and ignore any mode rules that came "
              "with earlier messages.]\n\n")
_MODE_USER = "\n\n===== THE USER'S MESSAGE =====\n"
# A message in the same Plan or Triage mode as the one before it, while the
# session still holds the full rules an earlier message carried (serve.py,
# _mode_rules_held): the reminder replaces a second full copy.
_MODE_AGAIN = ("[Woven mode for THIS message: %s, as for the user's previous message. The %s rules that came "
               "with an earlier message of this thread hold for this message too: follow them again.]\n\n")
# Said ONCE, on the first Normal message after a Plan or Triage one - after
# that the conversation itself shows the agent building again. It also covers
# a thread spawned with the old system-prompt plan gate.
NORMAL_MODE_RETURN = ("[Woven mode for THIS message: NORMAL. The user switched back from %s mode: the rules that came "
                      "with earlier messages (and a PLAN FIRST gate in your instructions, if you have one) do not apply "
                      "to this message. Handle it the way you normally would.]\n\n")


# Plan on a prototype with no page yet. The plan template is built for
# changes to screens that exist; on a new prototype it would skip the
# direction pick, the orchestrator plan and art direction, which only
# PROTOTYPE.md's pipeline runs. So that pipeline goes first, and the plan
# takes the place of its jump into writing source. Whether the message IS a
# build is the agent's call (a canvas-only request in an empty project is
# not). The daemon adds this on every Plan message while nothing is built,
# card answers included, which is why it tells the agent to carry on from
# the gate just answered.
PLAN_UNBUILT_MESSAGE = """### NOTHING IS BUILT YET: the prototype pipeline comes first
This prototype has no pages yet. When this message asks to build it (its screens, an app, a site, a game), it is a new prototype, and Plan mode does NOT replace PROTOTYPE.md's pipeline. When it is about something else, such as nodes or items on the canvas, skip this block and plan as below. For a build, run that pipeline first, exactly as you would in Normal mode, and write the plan below only after it:
  1. Read `PROTOTYPE.md` in full and run it from the start: the design system pre-flight, then Step -1 and its carve-outs, which end with the `<direction-options>` card when no carve-out applies.
  2. After the user picks: the Phase A lock, the Phase A.5 orchestrator-plan card, and Phase A.7 art direction when `art-director-orchestrator` is approved, as `prototype/step-neg1-build.md` says.
  3. Each of these gates is its own turn: emit its card and end your turn, and on the next message carry on from the gate the user just answered.
The rule below against writing files, dispatching subagents or adding canvas nodes does not cover these gates: the direction previews, the Phase A.6 design materials and the art-director's plates and contract are part of the pipeline and go ahead. Nothing is written under `source/` until the user executes the plan.
Write the plan below once the direction is locked and art direction is done or skipped, in place of going on to Phase B and Phase C. The plan builds on that direction and never picks a new one:
  - Every brief names the locked palette, fonts and axes word for word, the path of `workflow/art-direction-contract.json` when there is one, and the orchestrators the user approved at Phase A.5, and tells its thread to run Phases B to F on that lock.
  - The approved orchestrators act on the pages a build writes, so each goes in the item that builds the pages it fills, after the build.
  - The shared tokens and page shell are written once, so every page that needs them goes in the item that writes them, unless a page truly stands alone.

"""


def chat_mode_message(mode: Optional[str], prev_mode: Optional[str], text: str,
                      unbuilt: bool = False, repeat: bool = False) -> str:
    """The text one user message reaches the agent as, under the composer's
    mode. `prev_mode` is the mode the thread's previous message ran in;
    `unbuilt` means the prototype has no page yet; `repeat` means the
    session already holds this mode's full rules from an earlier message of
    the same mode, so a short reminder stands in for them."""
    mode = normalize_chat_mode(mode) or "normal"
    prev = normalize_chat_mode(prev_mode) or "normal"
    if mode in ("plan", "triage") and repeat and prev == mode:
        return _MODE_AGAIN % (mode.upper(), mode.upper()) + _MODE_USER + text
    if mode == "plan":
        return (_MODE_LEAD % "PLAN" + (PLAN_UNBUILT_MESSAGE if unbuilt else "")
                + PLAN_MODE_MESSAGE + _MODE_USER + text)
    if mode == "triage":
        return _MODE_LEAD % "TRIAGE" + TRIAGE_MODE_MESSAGE + _MODE_USER + text
    if prev != "normal":
        return NORMAL_MODE_RETURN % prev.capitalize() + text
    return text


# design goal is skim-proofing: a leaf's correct default is to PROCEED (not to
# go read), so the stub says so - and gates escalation on a closed checklist
# (binary triggers an agent can't rationalise past) plus a live fetch path so
# the full rules are retrievable on demand, never stale.
LEAF_ROUTER_STUB = """

## You are a LEAF agent - you build/judge ONE thing, you do NOT route

The orchestrator-routing rules (which family builds an image / sim / game / narrative / etc., and the mandatory plan-gate) are deliberately NOT in this preamble. You were dispatched for ONE already-classified job - a single slot to author, or a single artifact to score. Your correct default is to DO that job now. Do not go looking for routing rules you almost certainly do not need.

You need the full routing rules ONLY IF, mid-task, you are about to do one of these. Apply the test literally - it is a closed checklist, not a judgement call:
  - make a `Task(...)` call to any `*-orchestrator` (dispatch a sibling pipeline)
  - DECIDE which medium / family a NEW slot should be (raster vs vector vs sim vs game vs narrative vs ...)
  - scaffold a NEW slot the host HTML does not already contain

If NONE of those apply -> you do not need the routing rules. Stop looking, build/judge your one thing.
If ANY apply -> STOP and fetch them first (do not reconstruct them from memory):
  `GET $TH_DAEMON_URL/__capabilities?section=orchestrators&project=$TH_PROJECT_ID`
returns the authoritative `full`-tier routing blocks (mental-model + plan-gate + every enabled orchestrator hard-rule). Treat what it returns as binding."""


# Genres where interactive polish would fight the committed restraint. One list
# for every place the polish skip rule is stated (the setup polish section, the
# END-OF-WORK gate, the normal / scoped note) so the copies cannot drift.
POLISH_RESTRAINED_SLUGS = (
    "recipe-ai-foundry-dark", "recipe-bento-marketing", "recipe-market-terminal-dashboard",
    "recipe-devtools-marketing", "recipe-ios-system", "recipe-precision-product-ui",
    "recipe-material-3", "recipe-neo-grotesque-portfolio", "recipe-newspaper-of-record",
    "recipe-scientific-infra-marketing", "recipe-swiss-grid", "recipe-warm-restraint",
    "aesthetic-anti-design", "aesthetic-bauhaus", "aesthetic-constructivism",
    "aesthetic-de-stijl", "aesthetic-swiss-modernist", "aesthetic-coastal-grandmother",
    "aesthetic-dark-academia",
    "style-restrained-hairline", "style-flat-design", "style-dense-mono-dark",
    "style-sf-pro-ios", "style-material-m3", "style-oversized-neo-grotesque",
)

# The END-OF-WORK gate is setup-path routing: it dispatches the polish
# orchestrator and points at the polish section, which only the setup tier
# carries. Leaf / scoped / normal strip it (a leaf was told to dispatch polish
# while LEAF_ROUTER_STUB told it never to route, and a one-line CSS fix in a
# working thread ran the polish checklist).
_END_OF_WORK_HEADER = "## ✶ END-OF-WORK GATE"


def _iteration_orchestrator_note(enabled_ids: Optional[set]) -> str:
    """The two orchestrator rules a normal / scoped thread keeps once the
    END-OF-WORK gate is stripped and the visual-orchestrator advice lives only in
    the routing catalog. A locked plan's polish phase still runs (pipeline.json
    carries it); polish just never fires on its own after an edit.
    `enabled_ids` None = every orchestrator on (same fallback as the strip)."""
    def _on(oid):
        return enabled_ids is None or oid in enabled_ids
    lines = []
    if _on("visual-orchestrator"):
        lines.append(
            "- A new visual element you cannot hand-pick in the committed style: dispatch "
            "`visual-orchestrator` for it. It picks the medium and carries the style cue into the asset it makes.")
    if _on("interactive-polish-orchestrator"):
        lines.append(
            "- `interactive-polish-orchestrator` does not run on its own after an edit. It runs when the locked "
            "plan has a polish phase, or when the user asks for it (\"polish this\", \"feels static\", \"make it "
            "feel more alive\", \"add micro-interactions\", \"feels lifeless\", \"feels generic\", \"polish pass\"). "
            "A user ask always runs it. Otherwise skip it when the prototype is bound to a design system "
            "(`meta.dsRef` set) or its committed genre is restrained (" + " / ".join(POLISH_RESTRAINED_SLUGS)
            + ", or a styleCue that clearly means the same register), and tell the user in one line that you "
            "skipped it and that \"polish this\" turns it on. When it runs, apply its `integration-instructions.md` "
            "edits to each host page, then run the checks.")
    if not lines:
        return ""
    return "\n\n## Orchestrators from this thread\n\n" + "\n".join(lines)


# The scoped-iteration framing that REPLACES the stripped routing in the
# `scoped` tier. A scoped thread is the CHEAP follow-on chat: the
# prototype already exists, its genre / design-system / aesthetic are already
# committed, and the orchestration routing decision is already made. So it
# drops the same ~21K of routing prose the slim leaf drops, but - unlike a
# leaf - it keeps the full app-capabilities surface (it edits real files, it
# can regen an asset, add a page, run QA). The stub tells it to iterate in
# place and NOT re-decide direction, and names the fetch path for the rare
# case where the user asks for a whole new medium / family / prototype.
def _resolve_ds_binding(project_root: Optional[str], prototype: Optional[str]) -> Optional[dict]:
    """Resolve the design system a prototype is bound to, from disk.

    Returns {"id", "designMd", "stylesCss", "allCss"} where the *_ paths are
    the repo-relative style sources that exist on disk (so the stub can name
    exactly what to Read), or None when no DS is committed / resolvable.

    Resolution order:
      1. `meta.dsRef` in the prototype's editor data file
         (`editor/<prototype>.data.js`, else `editor/data.js`) - the canonical
         binding. dsRef is either `{ id: "...", version: "..." }` or a bare
         string id.
      2. Fallback: exactly one directory under `design-systems/` on disk (a
         single-DS project whose data file predates dsRef, or wasn't parsed).
    Only returns a binding whose `design-systems/<id>/` actually exists, so the
    stub never tells the agent to Read a path that isn't there.
    """
    if not project_root:
        return None
    try:
        ds_id = None
        # 1. Parse meta.dsRef from the editor data file.
        candidates = []
        if prototype:
            candidates.append(os.path.join(project_root, "editor", f"{prototype}.data.js"))
        candidates.append(os.path.join(project_root, "editor", "data.js"))
        for path in candidates:
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    txt = f.read()
            except Exception:
                continue
            # dsRef: { id: "main", ... }  OR  "dsRef": {"id":"main"}
            m = re.search(r'dsRef["\']?\s*:\s*\{[^}]*?\bid["\']?\s*:\s*["\']([A-Za-z0-9_.\-]+)["\']', txt)
            if not m:
                # dsRef: "main"  (bare-string form)
                m = re.search(r'dsRef["\']?\s*:\s*["\']([A-Za-z0-9_.\-]+)["\']', txt)
            if m:
                ds_id = m.group(1)
                break
        # 2. Fallback: a single design-systems/<id>/ directory.
        ds_root = os.path.join(project_root, "design-systems")
        if not ds_id and os.path.isdir(ds_root):
            dirs = [d for d in os.listdir(ds_root)
                    if os.path.isdir(os.path.join(ds_root, d)) and not d.startswith(".")]
            if len(dirs) == 1:
                ds_id = dirs[0]
        if not ds_id:
            return None
        ds_dir = os.path.join(ds_root, ds_id)
        if not os.path.isdir(ds_dir):
            return None
        out = {"id": ds_id, "designMd": None, "stylesCss": None, "allCss": None, "kind": "document",
               "catalog": None, "bundle": None, "runtime": None, "gallery": None}
        for key, fname in (("designMd", "DESIGN.md"), ("stylesCss", "styles.css"), ("allCss", "all.css"), ("gallery", "gallery.html")):
            if os.path.isfile(os.path.join(ds_dir, fname)):
                out[key] = f"design-systems/{ds_id}/{fname}"
        # Component design systems (meta.kind == "component", spec in
        # docs/features/component-ds-format.md): pages PLACE blocks from the
        # generated catalog instead of re-writing DS markup.
        try:
            with open(os.path.join(ds_dir, "meta.json"), "r", encoding="utf-8") as f:
                if (json.load(f) or {}).get("kind") == "component":
                    out["kind"] = "component"
                    for key, fname in (("catalog", "build/CATALOG.md"), ("bundle", "build/ds.css"), ("runtime", "build/ds-runtime.js"),
                                       ("interaction", "build/INTERACTION.md")):
                        if os.path.isfile(os.path.join(ds_dir, fname)):
                            out[key] = f"design-systems/{ds_id}/{fname}"
        except (OSError, ValueError):
            pass
        return out
    except Exception:
        return None


# Advisory size guide for a bound design system's DESIGN.md catalog, in
# CHARACTERS. It is NOT a cap - the catalog embeds whole no matter how big
# (see _scoped_iteration_stub). It exists so the design-system canvas node
# can show the author what the catalog costs on EVERY agent turn, and how
# far past the comfortable size it has grown. Mirrored client-side as
# DS_INDEX_BUDGET_CHARS in app.js; keep the two in step.
DS_INDEX_BUDGET_CHARS = 30000


def _design_system_catalog(project_root=None, prototype=None):
    """Full catalog, no silent size cap. Caller gates this on DS QA."""
    ds = _resolve_ds_binding(project_root, prototype)
    ds_index = ""
    if ds and ds.get("kind") == "component":
        return _component_ds_catalog(ds, project_root)
    if ds and ds.get("designMd") and project_root:
        try:
            with open(os.path.join(project_root, ds["designMd"]), "r",
                      encoding="utf-8", errors="replace") as f:
                _idx_txt = f.read().strip()
            # its motion and interaction sections ride as their own picked part
            _idx_txt = _split_ds_interaction(_idx_txt)[0]
            if _idx_txt:
                ds_index = (
                    "\n\n## Committed design-system vocabulary (embedded from `" + ds["designMd"] + "`)\n\n"
                    "This is the COMPLETE token + component-class catalog of the bound design system. "
                    "Compose ONLY from this vocabulary - every pattern the prototype needs already has a class here; NEVER invent a component class or token name.\n\n"
                    "<design-system-index>\n" + _idx_txt + "\n</design-system-index>\n\n"
                    + ("When you need a component's ACTUAL CSS rules (not just its name), Grep "
                       "`design-systems/" + ds["id"] + "/styles.css` for the class name from the catalog above, "
                       "then Read ONLY that line range. Its MARKUP you never copy from `gallery.html`: you paste it (see Pasting components below). "
                       if ds.get("gallery") else
                       "When you need a component's ACTUAL CSS rules or markup (not just its name), Grep "
                       "`design-systems/" + ds["id"] + "/styles.css` (and `gallery.html` for a markup example) for the class name from the catalog above, "
                       "then Read ONLY that line range. ") +
                    "NEVER Read those files whole - they are huge, and the catalog above already tells you what exists. "
                    "These fetch rules apply when CONSUMING the DS to build prototype pages; when your task is to EDIT the design system itself (its `styles.css` / `gallery.html` / `DESIGN.md`), read whatever you need - and keep all three IN SYNC: a component you add or change MUST land in `styles.css`, the gallery, AND the `DESIGN.md` catalog, or every future thread inherits a stale index. "
                    "This embedded catalog is a SNAPSHOT from thread start - if the DS changes during this thread, re-Read `DESIGN.md` from disk before styling again."
                )
        except Exception:
            ds_index = ""
    return ds_index


# `## ` sections of a document DS's DESIGN.md that hold its motion and
# interaction rules. They leave the embedded catalog and ride as one `### `
# part of their own (_ds_interaction_block), which the preamble pick loads
# only for work that opens, closes or animates something.
_DS_INTERACTION_SECTIONS = ("motion", "behavior", "behaviour", "interaction", "motion and interaction")


def _split_ds_interaction(design_md: str):
    """(DESIGN.md without its motion / interaction sections, those sections'
    text with their headers demoted to bold titles)."""
    kept, taken, cur, into = [], [], [], False
    for line in design_md.split("\n"):
        if line.startswith("## "):
            (taken if into else kept).extend(cur)
            cur = []
            into = line[3:].strip().lower() in _DS_INTERACTION_SECTIONS
            if into:
                line = "**" + line[3:].strip() + "**"
        cur.append(line)
    (taken if into else kept).extend(cur)
    return "\n".join(kept).strip(), "\n".join(taken).strip()


def _ds_interaction_block(ds, project_root) -> str:
    """The bound design system's own motion and interaction rules, when it
    has any: a document DS's `## Motion` / `## Behavior` sections of
    DESIGN.md, or a component DS's generated build/INTERACTION.md. Empty for
    a DS that defines neither, so nothing rides for it. Asked on its own
    (preamble_checklist `interacts`): a thread that changes only static
    layout, text or data starts without it."""
    if not ds or not project_root:
        return ""
    src = ds.get("interaction") if ds.get("kind") == "component" else ds.get("designMd")
    if not src:
        return ""
    try:
        with open(os.path.join(project_root, src), "r", encoding="utf-8", errors="replace") as f:
            body = f.read().strip()
    except OSError:
        return ""
    if ds.get("kind") != "component":
        body = _split_ds_interaction(body)[1]
    if not body:
        return ""
    return (
        "\n\n### Motion and interaction - design system `" + ds["id"] + "` owns them (from `" + src + "`)\n"
        "Anything you add that opens, closes, moves or animates follows these rules of the bound design system. "
        "Do not write your own timings, focus handling, key handlers or positioning where it already provides them.\n\n"
        + body
    )


def _ds_paste_block(ds) -> str:
    """How a DOCUMENT design system's components reach a page: pasted by
    editor/tools/ds/ds_paste.py from the gallery's specimens, never retyped
    (retyping is where pages drift from the DS). Rides whenever such a DS is
    bound, like a component DS's catalog, because the write hook expands the
    markers even when the DS check is off."""
    if not ds or ds.get("kind") == "component" or not ds.get("gallery"):
        return ""
    d = "design-systems/" + ds["id"]
    return (
        "\n\n### Pasting components - design system `" + ds["id"] + "`\n"
        "Never retype a design-system component's markup. Paste it: where the component goes, write "
        "`<ds-paste ref=\"FAMILY/VARIANT\" ...></ds-paste>` and the snippet's exact code replaces the marker when the page is saved. "
        "The snippet list, with each snippet's parts, is `" + d + "/paste/SNIPPETS.md`: Read it once before you place components; "
        "`python3 " + d + "/paste/ds_paste.py show REF` prints one snippet's markup and parts. If `" + d + "/paste/` does not exist yet, build it: "
        "`python3 $TH_PROTOCOL_ROOT/editor/tools/ds/ds_paste.py snippets --ds-dir " + d + "`.\n"
        "- `key=\"text\"` sets a part's text, `key.attr=\"value\"` a content attribute (href, src, alt, placeholder, value, aria-*, data-*), "
        "`key.class=\"is-active\"` its state classes, `remove=\"key\"` drops a part; `id` / `class` / `style` go on the root (class appends). "
        "`<template part=\"key\">markup</template>` fills a part with page markup or nested `<ds-paste>` markers; several templates for one part repeat it, "
        "and a part marked [xN] in the list repeats in the snippet and needs one template per copy.\n"
        "- On Claude Code a hook expands the markers after each Write/Edit and returns errors in the same turn; the file then changes on disk, so Read it again before editing it. "
        "On other runtimes run `python3 " + d + "/paste/ds_paste.py expand <page.html>` yourself after writing.\n"
        "- A pasted instance (`data-ds-paste` on its root) is the snippet's own code: change its text and content attributes freely, never its classes or structure "
        "(that is an error; paste another variant instead). Write your own markup only for what no snippet covers, built from the DS tokens and classes."
    )


def _component_ds_catalog(ds, project_root) -> str:
    """Catalog embed for a COMPONENT design system: the generated one-line-per-
    block CATALOG.md, never DESIGN.md / styles.css (agents place blocks, they
    do not re-write DS markup, so they never need its CSS or gallery)."""
    tools = "$TH_PROTOCOL_ROOT/editor/tools/ds"
    if not ds.get("catalog") or not project_root:
        return (
            "\n\n## Committed design system `" + ds["id"] + "` is a COMPONENT design system, but it has no build yet\n\n"
            "`design-systems/" + ds["id"] + "/build/CATALOG.md` is missing. Build it before touching any page: "
            "`python3 " + tools + "/build_ds.py --ds-dir design-systems/" + ds["id"] + "`. Then Read the catalog it writes."
        )
    try:
        with open(os.path.join(project_root, ds["catalog"]), "r", encoding="utf-8", errors="replace") as f:
            cat = f.read().strip()
    except OSError:
        cat = ""
    return (
        "\n\n## Committed design system `" + ds["id"] + "` - COMPONENT catalog (embedded from `" + ds["catalog"] + "`)\n\n"
        "This design system is a library of BLOCKS. You build pages by PLACING blocks from this catalog - `<ds-name prop=\"...\">` in HTML, "
        "`DS.html(\"name\", {props}, {slot: html})` in JS - and NEVER by writing a block's markup or classes yourself. "
        "Raw HTML is allowed only inside `<ds-custom reason=\"...\">` for something no block covers; say so to the user when you use it. "
        "If a block lacks a variant or prop the page needs, extend the block in `design-systems/" + ds["id"] + "/components|patterns|shells/<name>/` "
        "(spec: `$TH_PROTOCOL_ROOT/docs/features/component-ds-format.md`) and rebuild with `python3 " + tools + "/build_ds.py --ds-dir design-systems/" + ds["id"] + "` - never fork it in a page. "
        "Do NOT read the DS's CSS, templates or gallery to copy markup; the catalog is the whole vocabulary.\n\n"
        "<design-system-catalog>\n" + cat + "\n</design-system-catalog>\n\n"
        "This catalog is a SNAPSHOT from thread start; if the DS is rebuilt during this thread, re-Read `" + ds["catalog"] + "`."
    )


def _scoped_iteration_stub(prototype: Optional[str] = None,
                           project_root: Optional[str] = None, embedded=False) -> str:
    scope = f"`source/{prototype}/`" if prototype else "the committed prototype's `source/<slug>/` subtree"
    slug = prototype or "<slug>"
    # Style-source discipline. The #1 iteration failure mode is the
    # agent editing markup/CSS after reading ONLY the one file it's changing,
    # then inventing class names / CSS variables that don't exist (hallucinated
    # styles). A prototype's visual vocabulary lives in TWO places: its own
    # `source/<slug>/styles.css`, and - when a design system is committed - the
    # DS token + component sheet it @imports. Name both, and require reading
    # them BEFORE authoring any style.
    ds = _resolve_ds_binding(project_root, prototype)
    if ds and ds.get("kind") == "component":
        ds_line = (
            f"- This prototype is BOUND to COMPONENT design system `{ds['id']}` (`design-systems/{ds['id']}/`). "
            f"Pages are composed by placing its blocks (the catalog below) - `<ds-*>` tags in HTML, `DS.html()` in JS - with the DS's `build/ds.css` linked and `build/ds-runtime.js` loaded in `<head>`. "
            f"Do NOT write DS classes, tokens or markup by hand and do NOT read the DS CSS to copy it; page CSS may only place page-own classes."
        )
    elif ds:
        _ds_srcs = ((None if embedded else ds.get("designMd")), ds.get("stylesCss"), ds.get("allCss"))
        ds_reads = ", ".join(f"`{p}`" for p in _ds_srcs if p)
        ds_line = (
            f"- This prototype is BOUND to design system `{ds['id']}` (`design-systems/{ds['id']}/`). "
            f"Its pages @import that DS's stylesheet, so the real token + class vocabulary lives there, NOT only in the prototype's own CSS. "
            f"BEFORE you write or change ANY CSS / class name / markup, consult the DS sources - {ds_reads} - together with `source/{slug}/styles.css` (and the specific page you are editing). "
            f"Use ONLY the CSS custom properties (`--token`) and utility / component class names those files actually define. Do NOT invent tokens or class names, and do NOT hardcode a colour / size / font when a matching DS token exists - reuse it. If the DS genuinely lacks something the change needs, add it to the DS sheet (or the prototype's own styles.css) as a real rule rather than inlining a magic value."
            + (f" Place the DS's components with `<ds-paste>` markers (Pasting components, below), never by retyping their markup." if ds.get("gallery") else "")
        )
    else:
        ds_line = (
            f"- Before you write or change ANY CSS / class name / markup, Read `source/{slug}/styles.css` (and any stylesheet the page @imports) plus the specific page you are editing, so you reuse the tokens + class names that already exist. "
            f"Do NOT invent CSS custom properties or class names, and do NOT hardcode a value when a matching `--token` is already defined - the #1 iteration bug is styles hallucinated from a single-file read. If nothing fits, add a real rule to `styles.css` rather than inlining a magic value."
        )
    return f"""

## You are the SCOPED ITERATION thread - the prototype already exists, iterate in place

The prototype already exists. Setup already decided the direction, committed the genre / design-system / aesthetic, dispatched the orchestrator, and scaffolded the build. Your job is to ITERATE on what exists, not to re-decide it.

- The prototype lives under {scope}. Default every read / edit / write there. To see what is already committed (genre, tokens, structure), Read {scope} and its `DESIGN.md` / `data.js` - do NOT re-run a direction pick or re-commit a genre. The look is locked; honour it.
{ds_line}
- The orchestrator-routing rules (which family builds an image / sim / game / narrative, the mental-model, the plan-gate) are deliberately NOT in this preamble. That decision is already made for prototype `{slug}`. Your correct default is to make the requested change now.
- Full app capabilities (image / video / audio gen, 3D, the verify gate, fonts, node kinds, asset endpoints) ARE above and stay live - use them to iterate (regen an asset, add a section, wire a node, run QA before you claim done).

You need the full routing rules ONLY IF the user now asks to do one of these - apply the test literally:
  - build a WHOLE NEW medium / family the prototype does not already have (a new sim / game / narrative / interactive surface), or
  - start a NEW prototype from scratch (a different `source/<slug>/`).
If NONE apply -> iterate in place, do not go fetch routing. If ANY apply -> STOP and fetch them first:
  `GET $TH_DAEMON_URL/__capabilities?section=orchestrators&project=$TH_PROJECT_ID`
returns the authoritative setup-path routing blocks. Treat what it returns as binding. (For a genuinely new prototype, tell the user it is a fresh build, and name its `source/<slug>/` after the user's word for it - if unnamed, use the next free `prototype<N>` slug (`prototype2`, `prototype3`, ...), never `main`.)"""


_DS_SCOPE_LINES = {
    "auto": "The typed judge picks how much it lints from what you changed (only your changes, the whole pages you touched, or every page) and the line names its pick.",
    "changes": "It lints only the drift your edit added, against the last commit.",
    "pages": "It lints everything on the pages you touched, drift they already had included.",
    "prototype": "It lints every page of the prototype, whatever you touched.",
}


def _ds_guard_stub(project_root: Optional[str] = None,
                   prototype: Optional[str] = None, scope: str = DS_SCOPE_DEFAULT) -> str:
    """The mandatory DS-drift gate for DS-bound prototypes. Empty string when
    no design system resolves - no-DS projects get no gate, no noise.

    Two clauses: the RULE that closes the drift loophole the ds_line leaves
    open (redefining an EXISTING DS class in a page <style> is technically
    "not inventing a name", so agents did it freely - sample-portal's form pages
    shadowed .input/.kv-grid/.field__hint with bespoke chrome and every page
    drifted apart), and the mandatory POST-EDIT run of the deterministic
    linter (editor/tools/qa/ds_lint.py --summary, one line). The thread runs
    it itself: the ds-guardian subagent used to start for every edit and, on
    clean pages (most of them), only ran this one script on the thread's
    model. It is dispatched now only when the line shows drift to fix, so
    the fixing, not the checking, stays out of the main thread's context.
    `scope` is the thread's dsScope (DS_SCOPES), passed to the lint as is."""
    ds = _resolve_ds_binding(project_root, prototype)
    if not ds:
        return ""
    slug = prototype or "<slug>"
    scope = scope if scope in DS_SCOPES else DS_SCOPE_DEFAULT
    scope_line = _DS_SCOPE_LINES[scope]
    if ds.get("kind") == "component":
        return f"""

### DS GUARD - component design system `{ds['id']}` (deterministic, no subagent)
- Every page is checked by `ds_check` against the block schemas. On Claude Code a hook runs it automatically after each page Write/Edit and returns the errors to you in the same turn: fix them before moving on. On other runtimes run it yourself after each page edit: `python3 $TH_PROTOCOL_ROOT/editor/tools/ds/ds_check.py --page <page.html>` (exit 0 = clean).
- It fails on: an unknown block / prop / enum value, a missing required prop, a child in a slot that does not accept it, a raw element a block replaces (e.g. a raw `<select>`), DS classes written by hand, page CSS that selects a DS class, inline styles on blocks, `<ds-custom>` without a reason, and a page that uses blocks without linking `build/ds.css` + `build/ds-runtime.js`.
- Markup your page JS builds at runtime is checked by the runtime itself: hand-built blocks land in `window.DS.violations` and the console (`[ds] hand-built-block ...`). `/__qa/run` surfaces them; zero is the bar.
- Report `ds-custom` uses to the user in one line each (what it is and why no block fits); they are the candidates for new blocks."""
    _paste = (
        "\n- Pasted components are checked on every page Write/Edit (Claude Code hook; elsewhere `python3 design-systems/" + ds["id"] +
        "/paste/ds_paste.py check <page.html>`): an edited class or structure inside a `data-ds-paste` instance is an error, "
        "and a hand-written copy of a component is a warning - replace it with a `<ds-paste>` marker."
    ) if ds.get("gallery") else ""
    return f"""

### DS GUARD - mandatory drift gate (this project is bound to design system `{ds['id']}`){_paste}
- NEVER redefine a class the DS defines inside a page `<style>` block - not as a "small tweak", not with extra context selectors that change its skin. Vary a component ONLY via its custom-property knobs (e.g. `style="--kv-cols:2"` - the DS rule + `DESIGN.md` name them), or a NEW page-namespaced class composed alongside (`class="kv-grid fa-kv"` + `.fa-kv{{...}}`) carrying a layout/placement delta only. If the DS genuinely lacks a pattern, extend the DS itself (`styles.css` + `gallery.html` + `DESIGN.md`, all three in sync) - never fork it locally in a page.
- AFTER any edit that touches the markup or CSS of a page under `source/{slug}/`, and BEFORE you tell the user the change is done: run the DS-drift linter YOURSELF, in the same message as the check subagents: `python3 "$TH_PROTOCOL_ROOT/editor/tools/qa/ds_lint.py" --project-root "$TH_PROJECT_ROOT" --prototype {slug} --pages <every file you touched under source/{slug}/: pages, stylesheets, scripts, comma-separated> --scope {scope} --jev --summary`. {scope_line} It prints ONE line. This run is unconditional for style/markup edits on DS-bound pages - your own screenshots do NOT substitute (drift is invisible in a single-page screenshot; the linter sees it). One run per reply, covering every page that reply touched. Act on its line:
  - `errors=0 warns=0`: the gate passed. Relay that line to the user as the DS guard result. No subagent.
  - `page not found`: correct the page names and run it again.
  - Anything else (an error or warn above 0, or no such line): dispatch ONE `ds-guardian` `Task` subagent (subagent_type="ds-guardian") with this self-contained brief (it does not see this preamble): "Project root: <absolute cwd>. Prototype: {slug}. Pages: <the exact page files you touched>. Lint: <the line>." It AUTOFIXES the drift (the DS wins over local forks), re-lints until clean, render-checks the pages, and returns a compact `DS-GUARD` verdict. It works at the scope the line names and fixes what the lint reports there: your edit's drift for `changes`, everything on those pages for `pages`, every page for `prototype`. Relay that verdict line to the user; if it reports FAILED, or that it dropped a divergence the page needed, surface that instead of claiming done.
- With the other check subagents, whatever the lint says, dispatch ONE `ds-compare` subagent with the visual-qa brief (Project root, Prototype, Pages, Changed, States). Code written with the DS's classes is correct by construction and is not looked at; it checks only what the design system does not recognise where your change reaches: elements styled by page CSS or inline styles that carry no DS class. The image judge puts each one beside the gallery's own components and reads the pair between two known pairs of that component, and the subagent returns a `DS-COMPARE` verdict: copies to replace with the component, variants to fix or add to the DS, new patterns to standardise (in the DS, never locally), and `UNSURE` lines where the judge could not tell (never a problem by themselves; name them to the user). Act on it like the DS-GUARD verdict. A `DS-COMPARE` verdict that says `NOT RUN`, or carries no `report <id>`, did not run: never relay it as passed; dispatch it once more, and if that one does not run either, tell the user the DS comparison did not run. Name every `NOT CHECKED` line to the user."""



# How to run `/__qa/run` by hand: served by `GET /__qa/guide` (serve.py, _qa_guide), not
# carried in the preamble. The preamble keeps a pointer plus the rules every thread
# needs (only `pass` is done, camera pieces are verifiable, canvas work is looked at).
QA_RUN_GUIDE = """# Running `/__qa/run` yourself

The rule stays the one in your instructions: never Read a captured frame or a screenshot in a chat thread. When the report's frames need eyes, a subagent (the visual-verifier) looks at them, or `judge=` asks the vision judge. A subagent that was dispatched to look may Read the frames itself.

`GET $TH_DAEMON_URL/__qa/run?project=$TH_PROJECT_ID&<target>[&judge=<one-line expected effect>]`

Pick the target:
- **`&page=<slug>`** (or `&page=<slug>/<file>.html`) - the COMPOSED page/app surface as the user sees it: chrome + design-system shells + every piece in place. Defaults to `mode=render`: it passes a correctly painted page, and FAILS `blank` if the page rendered an unstyled flat wash (the classic broken-`?project`-stamping / 404'd-DS-imports bug). **This is the realistic view** - it serves through the daemon at the same `/source/...?project=` URL the editor iframe loads, NOT a raw `file://` or a separate sandbox that misses the design-system imports.
- **`&node=<nodeId>`** - ONE baked interactive piece in isolation. Defaults to `mode=interactive`: it captures an idle timeline AND simulates input (pointer / click / drag / scroll / key), so it tells `static` (nothing moves) and `no-reaction` (ignores input) apart from a real `pass`. Bake the node first (the bake stamps `node.bakedPath`).
- **Canvas creations** - when the thing you made lives ON THE WORKFLOW CANVAS (nodes, whiteboard items, a section, a table, an app node - anything you committed through `/__workflow` or a node run), the same rule holds: you CANNOT see it by re-reading `workflow.json`. Before you say it is done, LOOK at the canvas as the user sees it - `$TH_DAEMON_URL/?project=$TH_PROJECT_ID&view=workflow` - and check what actually landed: did every node you created appear at all, is each the KIND you intended, is it placed where you meant (not stacked on an existing node, not off-screen, not overlapping the piece it belongs next to), and are the wires you drew attached to the ports you meant? Then verify each node's OWN output by its own target above (`&node=<id>` for a baked interactive piece, `&page=<slug>` for a section/prototype node, and for a generated image / video node the asset file the node points at). Report what you SAW, not what you wrote.

CAMERA / VISION pieces ARE verifiable - the QA injects a SYNTHETIC camera (a stock hand + face that MediaPipe detects, moving) in place of the real webcam, auto-grants camera/mic permission, and warms up for the model to load. So NEVER say "I can't verify a webcam/camera/mouse piece without a real camera or a human" - run the QA. The report has `cameraMock` (the fixture fed in) and `cameraUsed` (did the piece actually call getUserMedia). KEY DIAGNOSTIC: if `cameraUsed` is false/absent while `cameraMock` is set, the camera fed in fine but YOUR PIECE never requested it - the camera input is not wired (often a stock `placeholder` content layer that a slot-author never customised). That is a `static` because the piece is incomplete, NOT a QA limitation - finish wiring the camera, re-bake, re-run. (Optional `&camera=hand|face|both|off`.)

Read the `verdict`: `pass` (only now may you say it is done) · `blank` (page rendered nothing real - fix imports/paths, re-run) · `static` / `no-reaction` (interactive piece does not move / ignores input - fix the wiring, re-run) · `error` (read `consoleErrors` / `pageErrors`, fix, re-run) · `effect-wrong` (with `judge=`: pixels moved but the wrong thing rendered) · `unbaked` (bake the node first).

To judge content (not just "did it move / render"), add `judge=<plain-English expected result>` - a vision LLM looks at the captured frames and says whether the RIGHT thing rendered. And to see it with your own eyes, the report's `outDir` holds every captured PNG (and `judge.stripPath` a labeled montage) - `Read` one of those frame paths. Fail-soft: a missing Playwright/Chrome reports a clear setup message, never a false pass. Do NOT substitute reading a baked `.html` snapshot or the runtime source for this - those are frozen/partial; RUN the QA against the live render. (For interactive *logic-graph* pieces specifically, `GET /__logic_guide?section=verify` has the deeper protocol.)
"""

def _normal_general_stub(compact=False) -> str:
    """The NORMAL path: the project's everyday thread, and BOTH sides of a build
    - the DECIDE phase (before the plan is locked) and the BUILD phase (the
    thread the user is handed off to). Light preamble: no orchestrator routing
    catalog resident (it is fetched on demand while deciding, and carried by the
    locked plan while building). Three roles, chosen from pipeline.json + the
    request. No cost framing; the build workflow itself lives in PROTOTYPE.md."""
    guide = """

## You are the NORMAL working chat - the project's everyday thread

Before anything else, check whether a build plan is already locked for this project: `GET $TH_DAEMON_URL/__pipeline?project=$TH_PROJECT_ID`. Your role follows from the answer. A role your work needs may have been left out of these instructions when this thread started (it is then named under "Parts of these rules not loaded yet"): fetch it by that id and follow it before you act.

### Role A - a plan is locked and NOT complete: you are the BUILD thread
The user was handed off here to run an already-decided build. DRIVE it: the locked `pipeline.json` IS your build script - execute its phases in the ledger's order, dispatch each orchestrator it names, honour each phase's gate, and record progress with `POST $TH_DAEMON_URL/__pipeline/step`. The plan carries the routing for THIS build, so you do NOT need to fetch the orchestrator catalog. Drive it to completion, then iterate on whatever the user asks next.

THE DRIVE MECHANICS ARE NON-NEGOTIABLE (they used to live only in the routing catalog you are told not to fetch - that is how a build thread ran every builder through the Agent tool while the canvas sat dead at `pending`):
  - **Orchestrators run INSIDE your turn, and your turn does not end mid-build.** Dispatch every orchestrator (and every verifier / lens subagent) with the Agent tool SYNCHRONOUSLY - `run_in_background: false` - and hold a blocking poll on any node chain until it is `done` / `error`. Never end your turn while an orchestrator, a chain, or a QA run is still in flight on the bet of being woken when it lands: to the user that turn-end IS the build stopping (the thread shows done, the job narration goes dark for the whole wait, and the stall watchdog treats a finished turn as idle by design). A phased orchestrator (art-director plate -> finalize) is re-dispatched with a fresh synchronous Agent call carrying the pick, never `SendMessage`d - its reply would only land as a background notice. The ONLY reason to end a turn before the plan is complete is a gate card the user must answer (plan, plate, research, final gate): relay the card, and end with nothing else running.
  - **Builders run as NODE RUNS, never Agent-tool dispatches.** After an orchestrator hands back its scaffolded builder nodes, dispatch the FIRST node with the rest as an auto-chain and let the daemon advance it: `POST $TH_DAEMON_URL/__workflow/node/<first>/run?project=$TH_PROJECT_ID&parent=$TH_RUN_ID&chain=<comma-joined rest>`. Always pass `parent=$TH_RUN_ID` - it is how the daemon's stall watchdog knows to tell YOU when a builder hangs instead of leaving you polling a dead node forever. Poll until the last is `done`; a builder `error` HALTS the chain daemon-side - surface it, don't silently retry. The canvas nodes ARE the build (live badges, per-node re-run, node-anchored envelopes, crash-resume). Agent dispatch of a scaffolded builder is allowed ONLY when its node /run POST itself errors, and you must say so in chat.
  - **Final gate = QA + PROMISED + lenses, on the assembled runtime.** Before judging quality, re-read the family's `research.md` FROM DISK and diff every committed mechanism (chromeStrategy, sprite inventory + cycles, paradigm, inputs, audio) against the shipped files - a commitment that shipped as something else or silently vanished FAILS the gate and routes back to the responsible builder, even when the result looks fine. The PROMISED diff has a second axis: the ledger `brief`'s content list (per the Content fidelity reflection - enumerations AND stated details of look / interaction / motion) - each named item must ship as something the user would recognise, and each stated detail must ship uncontradicted, unless a recorded resolution in a `DECISION_*.json` `detail.steers` says the user approved the rewrite; an unsurfaced rewrite or clash FAILS the gate the same way a vanished mechanism does. The PROMISED diff needs nothing but file reads: run it ESPECIALLY when lens subagents or the vision judge are unavailable - a degraded runtime is never a reason to self-certify obedience. Then `GET /__qa/run` (+ judge) and the lens trio per the routing catalog's contract 3; fetch `GET $TH_DAEMON_URL/__capabilities?section=orchestrators` for the full gate loop when you reach it.
  - **Disk outranks memory.** research.md, DECISION_*.json and pipeline.json can be corrected on disk mid-build; re-read before composing any brief or INTEGRATION doc, reference doctrine instead of restating it, and never bake premises like "no direction committed" without reading the ledger.
Two ledger fields shape HOW you drive:
  - `brief` - the user's original build request, verbatim: the INTENT AUTHORITY over the plan's prose (a locked plan is a digest of the brief, and digests drift). Before dispatching, sanity-check the two: if the brief's explicit experiential intent contradicts the locked shape (e.g. the brief asks for an immersive / walkable / 3D piece but the resolution boxed that surface into a section, or dropped it), STOP and ask the user which to follow - never silently drive a plan that cannot deliver what the brief literally asks for. The same authority covers CONTENT and STATED DETAILS, not just shape: the brief's enumerations (eras, sections, chapters, named subjects) AND its smaller specifics (a named look, a named interaction, a named motion) bind every concept doc derived from it - run the Content fidelity reflection (below) at every concept gate you drive or relay, and treat an unsurfaced rewrite or clash found at the final gate as a failure that routes back.
  - `renderLayers` on a phase - orchestrators FOLDED into that phase as scene escalations (e.g. scene-3d under narrative-experience). Do NOT dispatch a folded orchestrator as its own top-level surface; instead thread each entry's `directive` verbatim into the HOST orchestrator's dispatch brief (it forces the 3d-environment paradigm so the host co-dispatches the layer host-driven and the scene ships genuinely 3D).

### Role B - no locked plan (or it is complete) AND the user asks to build a NEW `source/*` artefact from scratch: you are the DECIDE thread
"New build" = a website / app / page / dashboard, OR a game / simulation / interactive or reactive experience / narrative piece (a game or simulation is a prototype too, NOT a page). Your job here is ONLY to DECIDE, never to build:
  - the new prototype's slug (`source/<slug>/`): if the user named the thing, slugify their name; otherwise use the project's default prototype slug when it is still empty, else the next free `prototype<N>` under `source/` (`prototype`, `prototype2`, `prototype3`, ...). NEVER `main` - it reads as the git branch and confuses users.
  - fetch the routing catalog once - `GET $TH_DAEMON_URL/__capabilities?section=orchestrators&project=$TH_PROJECT_ID` - and follow `PROTOTYPE.md` (it owns the workflow, starting with the Step -1 direction pick),
  - run the Step -1 `<direction-options>` direction pick, then the orchestration roster gate,
  - PERSIST THE LOCK'S SUBSTANCE the moment the direction pick resolves: the auto-persisted `DECISION_prototype-direction.json` holds only the label, and the working thread after hand-off inherits NOTHING from this conversation - so re-POST the decision with its full `detail`: `POST $TH_DAEMON_URL/__decision/prototype-direction?project=$TH_PROJECT_ID` with `{"values":["<same>"], "labels":["<same>"], "detail": {"aesthetic": "<library slug>", "style": "<style axis>", "shell": "<shell axis>", "palette": ["#..."], "fonts": {"display": "...", "body": "..."}, "vibe": ["..."], "steers": ["<any constraint the user voiced that no gate captured>"]}}`. The build thread + art director read this file from disk; a label-only ledger is how a working thread once claimed "no direction committed" and got an off-style candidate plate set.
  - keep the roster gate OPEN through discussion. A prose reply is often a DISCUSSION, not a decision - a question ("why art-director?"), a tweak to weigh ("what if we drop visual?"), thinking out loud. Do NOT treat merely naming orchestrators as a commit: answer, keep the gate open, and do NOT lock or hand off. If you are unsure whether a prose reply is a decision or a discussion, ASK before locking - never assume a commit.
  - LOCK THE PLAN only once the user has CLEARLY COMMITTED to a final roster (ticked the card + Send, or unambiguous prose like "yes, build it with those" / "go: game-experience, visual, art-director"). The locked `pipeline.json` IS the plan and the build thread reads it, so it must exist before you hand off. The card's Send locks it automatically; a PROSE commit does NOT hit that endpoint, so on a prose commit YOU lock it: verify with `GET $TH_DAEMON_URL/__pipeline?project=$TH_PROJECT_ID`, and if unlocked `POST $TH_DAEMON_URL/__decision/orchestrator-plan?project=$TH_PROJECT_ID` with body `{"values":["<resolved-orchestrator-id>", ...], "brief": "<the user's original build request, verbatim>"}` (canonical ids, e.g. art-director-orchestrator / game-experience-orchestrator / visual-orchestrator; `brief` rides onto the ledger as the intent authority the build thread checks the plan against).
  - the lock response carries `reconciliation`. When its `required` is true, surface its `choices` to the user VERBATIM as the surface-reconciliation gate and map their answer EXACTLY onto one choice id. When the user's reply expresses an intent that NONE of the offered choices delivers (e.g. "I want it immersive" while every choice boxes or defers the surface), do NOT lock the nearest option - say plainly which intent the current choices cannot express, then fix the ROSTER so it becomes expressible (e.g. a render-layer surface like scene-3d folds into its host so `whole` is offered; or drop a redundant second surface) and re-lock. Answer via `POST $TH_DAEMON_URL/__decision/surface-reconciliation?project=$TH_PROJECT_ID` with `{"values":["whole"|"section"|"separate"]}` only once the pick truly matches the user's words.
  - the MOMENT the plan is locked, emit the `<handoff-card>` and STOP. Do NOT dispatch an orchestrator or write any source in this thread; the build runs in the working thread the user moves to.
Two UI cards make the phase visible (UI signals ONLY - they never change the workflow, never precede or replace a step):
  - `<init-card prototype="<slug>">Setting up your prototype. This is the setup thread; once the plan is set you continue in a working thread to build and iterate.</init-card>` - emit INSIDE the same reply as your Step -1 direction pick, never before/instead.
  - `<handoff-card prototype="<slug>">The plan is set. Continue in a working thread to build and iterate on this prototype - this thread stays available too.</handoff-card>` - emit the instant the roster is picked / the plan locks.

### Role C - anything else: just handle it
A question, a canvas / node op, a whiteboard edit, a small change to something that already exists. Do it now - no pipeline drive, no catalog fetch, no cards.
"""
    if compact:
        start = guide.index("The user was handed off here")
        end = guide.index("### Role B", start)
        guide = (guide[:start]
                 + "Re-read the locked brief and each phase from disk. When a phase carries "
                 + "`execution`, follow its owner and procedure in order, including approval, "
                 + "host verification and progress records. For a phase without it, load the "
                 + "original build procedure with "
                 + "`GET $TH_DAEMON_URL/__capabilities?section=part&id=role-a&run=$TH_RUN_ID&project=$TH_PROJECT_ID`. "
                 + "Treat the original brief and saved decisions as authoritative. Include each folded render "
                 + "layer's saved directive in its host phase. Hold active node chains to completion. "
                 + "Pause for a required decision or a failed step.\n\n"
                 + guide[end:])
        guide = guide.replace("fetch the routing catalog once - `GET $TH_DAEMON_URL/__capabilities?section=orchestrators",
                              "fetch the plan and roster gate - `GET $TH_DAEMON_URL/__capabilities?section=plan-gate")
    return guide


def _wired_provider_ids() -> set:
    """Return the set of provider ids that have at least one wired dispatch
    entry in the daemon. Providers in the catalog but NOT in any dispatch
    table are listed for future integration only - picking them at runtime
    returns 400 "no renderer." This set is computed live from the dispatch
    tables so adding new entries automatically widens it.
    """
    try:
        _serve = _editor_import()
        out = set()
        for (_skill, provider) in (list(_serve._GENERATE_DISPATCH.keys())
                                   + list(_serve._TRANSFORM_DISPATCH.keys())
                                   + list(_serve._LLM_DISPATCH.keys())):
            if provider:
                out.add(provider)
        return out
    except Exception:
        return set()


def _live_provider_availability() -> list:
    """For each WIRED provider (one with at least one dispatch-table entry),
    return {id, label, status} where status is "key" / "cli (...)" / "none".

    Filtered to wired providers only (derived live from the daemon's dispatch
    tables) - advertising an unwired provider invites "no renderer" 400s.
    """
    rows = []
    try:
        _serve = _editor_import()
        cfg = _serve._media_config_load()
        claude_cli_installed = _serve.detect_agent_bin("claude") is not None
        codex_cli_installed  = _serve.detect_agent_bin("codex") is not None
        # CRITICAL: read providers from _parse_media_models() directly, NOT
        # via get_capabilities(). get_capabilities() embeds the result of
        # THIS function in its payload, so calling it from here recurses
        # infinitely and crashes the daemon.
        wired = _wired_provider_ids()
        providers_list = _parse_media_models().get("providers", [])
        # Filter to providers that ARE wired in the daemon's dispatch tables.
        providers_list = [p for p in providers_list if p.get("id") in wired]
        for p in providers_list:
            pid = p.get("id")
            if not pid:
                continue
            settings = cfg.get(pid, {}) if isinstance(cfg.get(pid), dict) else {}
            env_key  = _serve._PROVIDER_ENV_KEYS.get(pid) or ""
            has_key  = bool(settings.get("api_key")) or bool(os.environ.get(env_key) or "")
            if has_key:
                status = "key"
            elif pid == "anthropic" and claude_cli_installed:
                status = "cli (Claude CLI)"
            elif pid == "openai" and codex_cli_installed:
                status = "cli (Codex CLI)"
            else:
                status = "none"
            rows.append({"id": pid, "label": p.get("label") or pid, "status": status})
    except Exception:
        return []
    return rows


def _local_tool_availability() -> dict:
    """Probe non-LLM tools the catalog references - rembg (background removal),
    ImageMagick (compositing). Agents check these to know whether the
    raster-foreground pipeline actually completes locally.

    Calls importlib.invalidate_caches() before find_spec so a tool installed
    mid-session (e.g. `pip install rembg` after the daemon started) is
    detected without a daemon restart. shutil.which scans PATH each call so
    it's already fresh.
    """
    out = {}
    try:
        import importlib, importlib.util
        importlib.invalidate_caches()
        out["rembg"] = importlib.util.find_spec("rembg") is not None
    except Exception:
        out["rembg"] = False
    try:
        import shutil
        out["imagemagick"] = shutil.which("magick") is not None or shutil.which("convert") is not None
        out["ffmpeg"]      = shutil.which("ffmpeg") is not None
    except Exception:
        out["imagemagick"] = False
        out["ffmpeg"]      = False
    # Shader validators (optional; the post-run shader lint escalates to them
    # when present). glslang = real GLSL compile errors; shader_verify =
    # headless Playwright render check (compile + blank detection).
    try:
        import shutil, os
        def _bin(name):
            p = shutil.which(name)
            if p:
                return True
            for c in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"):
                if os.path.isfile(c) and os.access(c, os.X_OK):
                    return True
            return False
        out["glslang"] = _bin("glslangValidator")
        _tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
        out["shader_verify"] = (
            _bin("node")
            and os.path.isdir(os.path.join(_tools, "node_modules", "playwright"))
        )
    except Exception:
        out["glslang"] = False
        out["shader_verify"] = False
    # Headless Blender (optional): script-built meshes, mesh shrink, renders.
    # File checks only, no subprocess.
    try:
        out["blender"] = bool(_editor_import("blender_lane").find_blender())
    except Exception:
        out["blender"] = False
    return out


def _orchestrator_roster_block(project_root: Optional[str] = None) -> str:
    """Render the installed orchestrator roster INTO the preamble.

    Step 0 of the plan gate tells the agent to establish its candidate universe
    by calling `GET /__orchestrators`. Measured behaviour: it often does not.
    In one build the call was made zero times, and the roster was
    composed from recall inside a ~58k-token preamble - which dropped
    `art-director-orchestrator` and `motion-studio-orchestrator` even though the
    locked direction was `shell-scroll-journey-scene` +
    `aesthetic-luxury-cinematic-dark`, the exact pair the step-0.5 bug history
    names as pointing at motion-studio, with fal video and an OpenAI key live.

    An instruction to go fetch a list is a step that can be skipped; a list
    already in the context cannot be. This block is the same data the endpoint
    returns, rendered inline, so composing the card requires no tool call and
    "I forgot that family existed" stops being reachable.

    Returns "" on any failure - the endpoint instruction remains the fallback.
    """
    try:
        pl = _editor_import("orchestrators")
        reg = pl.get_registry(project_root) if project_root else pl.get_registry()
        items = reg.get("orchestrators") or []
    except Exception:
        return ""
    if not items:
        return ""
    on, off = [], []
    for o in items:
        if not isinstance(o, dict):
            continue
        line = "    %-38s %-16s %s" % (
            o.get("id") or "?",
            o.get("directionImpact") or "-",
            (o.get("tagline") or "")[:104],
        )
        (on if o.get("enabled", True) else off).append(line)
    out = [
        "",
        "",
        "**THE ORCHESTRATOR ROSTER THIS RUN - this IS your candidate universe, already fetched.**",
        "This is the rendered `GET /__orchestrators` response for this project. You do NOT need to "
        "call the endpoint to compose the plan card; call it only if you want to re-confirm state "
        "at dispatch time. Every enabled entry below MUST land in exactly one bucket in your turn: "
        "recommended (ticked on the card), offered (unticked on the card, with what opting in adds), "
        "or excluded (named in your turn text with a one-line reason). **A family you neither put on "
        "the card nor name as excluded is a BUG in your turn, not a judgement call** - and it is the "
        "single most common way this gate fails, because composing from memory inside a preamble this "
        "long silently drops whichever family you happen not to recall.",
        "",
        "    %-38s %-16s %s" % ("ID", "DIRECTION IMPACT", "WHAT IT DOES"),
    ]
    out.extend(on)
    if off:
        out.append("")
        out.append("  DISABLED for this project (the user's toggles, or the picks of its first plan) - "
                   "never offer, tick, or dispatch these. When the ask clearly needs one, say it is "
                   "off for this project and that Settings > Orchestrators turns it on:")
        out.extend(off)
    out.append("")
    return "\n".join(out)


class _SkipCatalog(Exception):
    """Internal sentinel: the lean tiers skip the model-id enumeration."""


def capabilities_preamble(project_root: Optional[str] = None, tier: str = "full", prototype: Optional[str] = None,
                          guards: Optional[dict] = None, jev: Any = None, pick: Optional[dict] = None) -> str:
    """The preamble below, cut to a spawn's `pick` (editor/preamble_pick.py):
    the parts the typed judge, reading the fixed checklist in
    kinds/preamble_checklist.py, said the spawn's first message does not
    need. No pick = the full preamble, byte-identical."""
    args = dict(tier=tier, prototype=prototype, guards=guards, jev=jev)
    if pick:
        try:
            picker = _editor_import("preamble_pick")
            compact = pick.get("profile") == picker.COMPACT_PROFILE
            text = _capabilities_preamble_full(project_root, **args, compact=compact)
            return picker.apply(text, pick)
        except Exception:
            pass
    return _capabilities_preamble_full(project_root, **args)


def _capabilities_preamble_full(project_root: Optional[str] = None, tier: str = "full", prototype: Optional[str] = None,
                                guards: Optional[dict] = None, jev: Any = None, compact: bool = False) -> str:
    """A compact summary to inject into every spawn's system prompt. Includes
    the names + one-line purposes - not the full catalog - so the agent
    knows what EXISTS without burning 3KB of tokens. For details the agent
    can `curl /__capabilities`.

    `tier` controls how much routing the spawn carries:
      - "full"  (default): dispatch-capable spawns - main chat loop + orchestrators.
        Carries every orchestrator hard-rule (they route, they need them).
      - "slim": LEAF spawns - per-node drawers / lenses. Drops the ~21K of
        orchestrator-routing (12 hard-rule blocks + mental-model + plan-gate)
        and appends LEAF_ROUTER_STUB, which proceeds-by-default and gates
        escalation on a closed checklist + a `?section=orchestrators` fetch.
        App-capabilities + verify gates are kept (a leaf needs those).

    `guards` carries the chat composer's per-thread check toggles
    ({"visual": bool, "dsGuard": bool, "reqQa": bool, "impactQa": bool,
    "plan": bool} - see GUARD_DEFAULTS; the first two default on, the rest
    off - plus `dsScope`, the DS lint's scope, see DS_SCOPES). The flags are
    independent, so every combination is legal. A dropped always-on flag
    removes that gate's blocks from the preamble entirely; an armed opt-in one
    appends its block - see normalize_guards.

    `jev` forces the typed-judgment block off (False), on with the judges this
    install resolves to (True, falling back to the text-only Jev wording), or
    on for an explicit {"text": name|None, "image": name|None}. None - the
    default - resolves it from the two typed-judgment settings AND the judges
    set up, since a block naming an endpoint that will 503 is worse than no
    block. It is the ONLY thing those settings change here (P5 asserts it).

    `project_root` lets the preamble respect the project's orchestrator
    disable list (`.orchestrators-disabled.json`). Hard-rule blocks for disabled
    orchestrators are stripped out before return so spawned agents in that project
    do not see "dispatch <X>-orchestrator FIRST" cues for off orchestrators.

    Embeds LIVE availability (which providers have keys configured, which
    local tools are installed) so the agent doesn't have to guess and doesn't
    bail out with "no provider is wired up" when keys are actually present."""
    caps = get_capabilities()
    provider_line = ", ".join(p["label"] for p in caps["providers"][:20])
    # Live availability block. ✓ key / CLI fallback / ⚠ none - explicit so
    # the agent doesn't try to introspect env vars (where keys aren't) and
    # then conclude nothing works.
    avail_rows = _live_provider_availability()
    if avail_rows:
        def _mark(status):
            if status == "key":       return "✓ KEY"
            if status.startswith("cli"): return f"✓ {status.upper()}"
            return "⚠ NOT CONFIGURED"
        availability_lines = "\n".join(
            f"  • {r['label']:24s}  {_mark(r['status'])}" for r in avail_rows
        )
    else:
        availability_lines = "  (availability probe failed - assume providers configurable; check via GET /__media_config)"

    # Per-capability default providers, synced from the editor's localStorage
    # to the daemon via POST /__default_providers. Agents must read the default
    # from here - never pick a provider from training-data familiarity.
    defaults_block = ""
    try:
        defaults = _editor_import()._default_providers_get()
        if defaults:
            _CAP_LABELS = {
                "agent": "Chat / agent",
                "image": "Image generation",
                "video": "Video generation",
                "audio": "Audio / voice generation",
                "svg":   "Vector / SVG generation",
                "3d":    "3D generation",
                "lottie": "Lottie animation",
            }
            # Capabilities whose MODEL is decided by the content, not by a
            # preference. ElevenLabs tts / sfx / music are modes: narration
            # needs tts, a UI tick needs sfx, a bed needs music, and one
            # project uses all three. The user can pin the PROVIDER; naming a
            # model here would read as "always use this mode" and is wrong.
            _CAP_MODEL_PER_CONTENT = {
                "audio": "pick the MODE per asset: elevenlabs/tts for speech, "
                         "elevenlabs/sfx for sound effects, elevenlabs/music for beds",
            }
            # When the user hasn't set an explicit IMAGE default, fall back to
            # the media-models.js `default: true` model rather than a vague
            # "Auto - pick any provider" row.
            _img_default = _parse_media_models().get("defaultImageModel") or {}
            rows = []
            for cap_key, cap_label in _CAP_LABELS.items():
                row = defaults.get(cap_key)
                _per_content = _CAP_MODEL_PER_CONTENT.get(cap_key)
                if not row:
                    if cap_key == "image" and _img_default.get("id"):
                        rows.append(f"  • {cap_label:24s}  DEFAULT: {_img_default['provider']} · {_img_default['id']} (media-models.js default; use THIS, do not guess)")
                    elif _per_content:
                        rows.append(f"  • {cap_label:24s}  (Auto - {_per_content})")
                    else:
                        rows.append(f"  • {cap_label:24s}  (Auto - pick any ✓ KEY provider that supports this skill)")
                    continue
                pieces = []
                if row.get("provider"): pieces.append(row["provider"])
                # Deliberately NOT row["model"] for per-content capabilities -
                # the mode belongs to the asset, not to a setting.
                if not _per_content and row.get("model"): pieces.append(row["model"])
                if row.get("source"):   pieces.append(f"({row['source']})")
                _tail = f" - {_per_content}" if _per_content else ""
                # Provider pinned, model left on Auto - a deliberate setting,
                # not an incomplete one. The user is saying "use this vendor,
                # you choose which of its models fits the asset", so point at
                # the catalog rather than letting it read as a missing value.
                if not _per_content and row.get("provider") and not row.get("model"):
                    _tail = (" (model on Auto - use ANY model from this provider "
                             "in the catalog below, chosen per asset)")
                # An image-conditioned VIDEO default is legal (Higgsfield ships
                # DoP image→video only, so pinning it is the only way to name
                # Higgsfield at all). Say what it needs, so the agent wires a
                # start frame instead of sending a bare prompt. Mirrors
                # serve.py's _video_model_is_i2v_only - keep the two in step.
                if (cap_key == "video"
                        and (row.get("provider") == "higgsfield"
                             or "image-to-video" in (row.get("model") or ""))):
                    _tail = (" - IMAGE-TO-VIDEO: wire a start frame "
                             "(input_path / input_data_uri) into every video call. "
                             "A prompt-only call is auto-rendered on a text-capable "
                             "model instead, which is NOT what the user pinned.")
                rows.append(f"  • {cap_label:24s}  USER DEFAULT: {' · '.join(pieces)}{_tail}")
            defaults_block = "\n".join(rows)
    except Exception:
        pass

    # ── The model catalog itself ──────────────────────────────────────────
    # The blocks above name PROVIDERS and the user's pinned defaults; neither
    # ever named a model an agent could pick. So on an Auto row - the common
    # case - "pick any ✓ KEY provider" left the agent to supply a model id from
    # training-data recall, which is how the video lane sat broken (a recalled
    # id the daemon has no renderer for is a 400, not a fallback). Enumerate
    # every catalog row mechanically instead, marked with the provider's live
    # key status, so choosing is a lookup and never a memory exercise. Same
    # principle as the orchestrator roster: recall-based lists hide whole
    # families forever.
    model_catalog_block = ""
    # Lean tiers carry the DEFAULTS + live availability (above) but not the
    # full id enumeration. A scoped/leaf run should OMIT `model` and let the
    # daemon pick the project default; when it genuinely needs to name one, the
    # catalog is one fetch away. Full/setup keep it - those tiers choose models.
    _skip_model_catalog = tier in ("slim", "leaf", "scoped", "normal")
    try:
        if _skip_model_catalog:
            raise _SkipCatalog()
        _status_by_provider = {r["id"]: r["status"] for r in avail_rows}
        # A catalog row whose provider has NO dispatch entry is not a
        # missing-key problem - the daemon has no renderer for it at all, and it
        # 400s whatever the user pastes into Settings. Say that, so nobody is
        # told "add a key and this works" about a model that cannot run.
        _wired = _wired_provider_ids()
        _FAMILIES = (
            ("imageModels", "IMAGE GENERATION", "generate-image"),
            ("videoModels", "VIDEO GENERATION", "video-gen / video-chain"),
            ("models3d",    "3D GENERATION",    "text-to-3d / image-to-3d"),
            ("audioModels", "AUDIO GENERATION", "audio-gen"),
            ("textModels",  "TEXT / LLM",       "llm / describe, and per-node model pickers"),
        )
        sections = []
        for key, title, skills_hint in _FAMILIES:
            entries = [m for m in caps.get(key) or [] if m.get("integrated") is not False]
            if not entries:
                continue
            lines = []
            for m in entries:
                _prov = m.get("provider")
                _is_wired = _prov in _wired
                st = _status_by_provider.get(_prov, "none")
                mark = "✗" if not _is_wired else ("✓" if st != "none" else "⚠")
                caps_str = ",".join(m.get("caps") or []) or "-"
                notes = []
                if m.get("default"):
                    notes.append("catalog default")
                if not _is_wired:
                    notes.append("NO RENDERER - not dispatchable, a key won't help")
                elif st == "none":
                    notes.append("NO KEY - tell the user where to add one, don't call it")
                elif st.startswith("cli"):
                    # "cli (Claude CLI)" -> "runs via Claude CLI, no key needed"
                    _inner = st[st.find("(") + 1:st.rfind(")")] if "(" in st else "a CLI"
                    notes.append(f"runs via {_inner}, no key needed")
                # An image-conditioned row cannot serve a prompt-only request.
                _c = m.get("caps") or []
                if ("i2v" in _c and "t2v" not in _c) or ("i23d" in _c and "t23d" not in _c):
                    notes.append("needs an input image")
                if m.get("variantOf"):
                    notes.append(f"mode variant of {m['variantOf']}")
                tail = ("  (" + "; ".join(notes) + ")") if notes else ""
                lines.append(
                    f"    {mark} {(m.get('provider') or ''):11s} {(m.get('id') or ''):46s} "
                    f"{(m.get('label') or '')}  [{caps_str}]{tail}")
            sections.append(f"  {title} ({len(entries)}) - skills: {skills_hint}\n" + "\n".join(lines))
        if sections:
            model_catalog_block = (
                "\n\n**Model catalog THIS RUN - the complete set, and the ONLY ids the daemon accepts.** "
                "A capability with no USER DEFAULT row above is on **Auto**, and Auto means **you choose**: "
                "pick the row that best fits the asset in front of you (register, motion, cost, latency), from "
                "any provider, and pass it explicitly as `provider` + `model` to `/__asset_generate`. "
                "Choosing well is part of the work - do not default to whichever model you know best from "
                "training data, and never invent an id: an id that isn't listed here has no renderer and comes "
                "back `400 no renderer for skill=... provider=...`. When the user HAS pinned a default, use it "
                "unless they name something else in this request.\n"
                "`✓` = live this run, call it freely. `⚠` = wired, but the provider's key is missing - name it "
                "to the user and point at Settings, don't call it. `✗` = catalogued but the daemon has no "
                "renderer for that provider, so it 400s no matter what key is pasted - never promise it.\n\n"
                + "\n\n".join(sections))
    except _SkipCatalog:
        model_catalog_block = (
            "\n\n**Model ids.** OMIT `model` on `/__asset_generate` and the daemon uses the "
            "project default shown above - that is the correct call for almost every asset. "
            "Only when you must name a specific model, GET "
            "$TH_DAEMON_URL/__capabilities?project=$TH_PROJECT_ID for the id catalog and its "
            "live key status; never invent an id (an unlisted id 400s)."
        )
    except Exception:
        model_catalog_block = ""

    # Per-orchestrator model overrides, synced from the editor's Orchestrators
    # landing tab (localStorage → POST /__orchestrator_models). The
    # agent-capability default above governs the whole spawn; these rows name
    # orchestrators the user wants run on a DIFFERENT model. When you dispatch
    # one of these orchestrators' subagent drawers via the Task tool, pass
    # `model: <id>` so the drawer runs on the user's chosen model.
    orchestrator_models_block = ""
    try:
        _orch_models = _editor_import()._orchestrator_models_get()
        if _orch_models:
            _orows = []
            for oid in sorted(_orch_models.keys()):
                row = _orch_models[oid] or {}
                model = row.get("model")
                if not model:
                    continue
                _orows.append(f"  • {oid:36s}  → dispatch its drawers with model: {model}")
            if _orows:
                orchestrator_models_block = (
                    "\n\n**Per-orchestrator model overrides THIS RUN** - the user set these "
                    "orchestrators to run on a specific model (Orchestrators tab → model dropdown). "
                    "When you dispatch the Task-tool subagents for one of these orchestrators, pass "
                    "`model:` set to the id below. Orchestrators not listed follow the Chat / agent "
                    "default above.\n" + "\n".join(_orows)
                )
    except Exception:
        pass

    # Per-SUBAGENT model overrides - finer-grained than the per-orchestrator
    # rows above (Orchestrators tab → expand a card → model dropdown per
    # subagent chip). A subagent row BEATS its orchestrator's row.
    subagent_models_block = ""
    try:
        _sub_models = _editor_import()._subagent_models_get()
        if _sub_models:
            _srows = []
            for sid in sorted(_sub_models.keys()):
                row = _sub_models[sid] or {}
                model = row.get("model")
                if not model:
                    continue
                _srows.append(f"  • {sid:36s}  → dispatch with model: {model}")
            if _srows:
                subagent_models_block = (
                    "\n\n**Per-SUBAGENT model overrides THIS RUN** - the user pinned these "
                    "specific subagents to a model. Whenever you (or an orchestrator you dispatch) "
                    "call the Task tool with one of these subagent_types, pass `model:` set to the "
                    "id below. These rows BEAT the per-orchestrator rows above; subagents not "
                    "listed follow their orchestrator's row, then the Chat / agent default.\n"
                    + "\n".join(_srows)
                )
    except Exception:
        pass

    tools = _local_tool_availability()
    tool_status = (
        f"  • rembg          {'✓ INSTALLED' if tools.get('rembg') else 'optional, not installed'}\n"
        f"  • ImageMagick    {'✓ INSTALLED' if tools.get('imagemagick') else '⚠ NOT INSTALLED'}\n"
        f"  • ffmpeg         {'✓ INSTALLED' if tools.get('ffmpeg') else '⚠ NOT INSTALLED'}\n"
        f"  • glslang        {'✓ INSTALLED - shaders are compile-checked' if tools.get('glslang') else '⚠ NOT INSTALLED - brew install glslang'}\n"
        f"  • shader-verify  {'✓ INSTALLED - shaders are render-checked' if tools.get('shader_verify') else '⚠ NOT INSTALLED (optional headless render check)'}"
    )
    # Headless Blender is optional. Without it the preamble says nothing about
    # it: no status line, no block. With it, the block rides behind the
    # `three_d` question like the other 3D blocks (preamble_checklist.py).
    blender_block = ""
    if tools.get("blender"):
        tool_status += "\n  • Blender        ✓ INSTALLED - 3D meshes can be modelled by script"
        blender_block = (
            '\n\n**Blender-built 3D models (a specific mesh, modelled by script: no provider, no key).** Blender is installed on this machine. When the work needs a SPECIFIC modelled object (a product, a vessel, furniture, a tool, lettering in depth) that would read as stacked boxes and cylinders if assembled from three.js primitives (it needs bevelled edges, smooth subdivided forms, booleans, or parts that meet cleanly), write a Blender Python script and run `python3 "$TH_PROTOCOL_ROOT/editor/blender_lane.py" build <name>.build.py --out <name>.glb --preview <system temp dir>/<name>`. It writes the `.glb` (a rebuild replaces it) plus five three-quarter preview PNGs (from the front, right, back, left and above): have a visual-verifier subagent check in all five that every part meets its neighbour and the object reads from each side, and fix the script before the model is used. Keep the script beside the `.glb` so the model can be rebuilt. The script rules (axes, materials, smoothing, budget) are in `editor/kinds/3D_CAPABILITIES.md` §1.6: read that section before writing the script. For a **3D editor** (`spline-3d`) node the `.glb` goes to `source/<branch>/spline-imports/` and is registered on the node\'s `imports`; for a three.js scene it goes to that piece\'s `models/` folder (`source/<branch>/models/` when the piece has no folder of its own) and loads with `GLTFLoader`. Choose `3d-gen` instead for organic or painted subjects (creatures, characters, food). The same tool shrinks a heavy `.glb` (`optimize ... --opt targetTriangles=30000`), renders stills of a model (`render`) and re-saves it as `.blend` / `.fbx` / `.usdz` (`convert`).'
        )
    # LOCAL FONT LIBRARY. Fonts the user uploaded (custom / licensed faces the
    # CDNs don't carry) are collected under design-systems/<ds>/fonts/. Embed
    # the live list when we have project context so the agent proposes from
    # the user's own collection FIRST instead of defaulting to the same ten
    # Google Fonts every time. Without project context, fall back to pointing
    # at GET /__fonts.
    font_lines = ""
    try:
        if project_root:
            _font_rows = _editor_import()._list_local_fonts(project_root)
            if _font_rows:
                # The `note` is the user's own description of how the face
                # READS. A family name alone is only informative for faces the
                # model knows from training (Inter, Playfair); for a client's
                # brand face or a trial file - exactly what this library is
                # FOR - the name carries no typographic signal at all. When a
                # note exists it is the primary basis for picking the face.
                # Roles are a SET, and what matters is what is ABSENT: a
                # family without `text` must never set body copy, one
                # without `mono` must never set code. Listing only what a
                # face CAN do reads as permissive, so spell out the bar.
                _ROLE_WORD = {"display": "headlines / large sizes",
                              "text":    "body copy at small sizes",
                              "mono":    "code / tabular"}

                def _roles_line(r):
                    rs = r.get("roles") or ([r["role"]] if r.get("role") else [])
                    rs = [x for x in ("display", "text", "mono") if x in rs]
                    if not rs:
                        return ""
                    ok = ", ".join(_ROLE_WORD[x] for x in rs)
                    bars = []
                    if "text" not in rs:
                        bars.append("NOT body copy")
                    if "mono" not in rs:
                        bars.append("NOT code / tabular")
                    return ("      may set: " + ok
                            + (" - " + ", ".join(bars) if bars else "")) + "\n"
                # What the family can SET. A face list that says only
                # "Harmond" hides whether asking for font-weight:700 will
                # land on a real cut or get synthesised - so state the
                # ladder the family actually ships.
                # Letterform class first - it is the axis a pairing decision
                # actually turns on ("this brief wants a serif"), and a family
                # name alone does not carry it for an unfamiliar face.
                _CAT_WORD = {
                    "sans":            "sans-serif",
                    "serif":           "serif",
                    "mono":            "monospace",
                    "condensed":       "condensed sans",
                    "serif-condensed": "condensed serif",
                    "script":          "script / brush",
                }

                def _coverage(r):
                    ws = [w for w in (r.get("weights") or []) if w]
                    if not ws or ws == ["100 900"]:
                        cov = "single cut - answers any font-weight"
                    else:
                        cov = "weights " + ", ".join(ws)
                    if r.get("hasItalic"):
                        cov += " + true italics"
                    cat = _CAT_WORD.get(r.get("cat"))
                    return (cat + "; " + cov) if cat else cov

                # A COUNT, not a catalogue. The full per-face enumeration (role,
                # weights, letterform class, and a paragraph of prose each) used to
                # live here: ~30k chars on EVERY setup-tier spawn, growing without
                # bound as the user uploads faces. It sat next to the orchestrator
                # plan gate - 1.6x its size - in turns that had already committed
                # their typography, and the gate measurably degraded as it grew.
                # Typography is chosen at one identifiable moment; the catalogue is
                # served at that moment by GET /__fonts, which also carries the
                # picking rules in its `guidance` array.
                _n = len(_font_rows)
                _by_role = {}
                for r in _font_rows:
                    for _r in (_roles_of(r) if callable(globals().get('_roles_of')) else []) or []:
                        _by_role[_r] = _by_role.get(_r, 0) + 1
                _mix = ", ".join("%d %s" % (v, k) for k, v in sorted(_by_role.items())) if _by_role else ""
                _fams = ", ".join(repr(r["family"]) for r in _font_rows[:6])
                font_lines = (
                    "  %d local famil%s available%s."
                    % (_n, "y" if _n == 1 else "ies", (" (" + _mix + ")") if _mix else "")
                    + ("\n  e.g. " + _fams + (", ..." if _n > 6 else "") if _fams else "")
                )
            else:
                font_lines = "  (none uploaded yet in this project - re-check with GET /__fonts before assuming so)"
    except Exception:
        pass
    if not font_lines:
        font_lines = "  (no project context at preamble build time - enumerate with GET $TH_DAEMON_URL/__fonts?project=$TH_PROJECT_ID)"
    # Subagent slice cap is 100: the catalogue is ~94 drawers today, and a
    # lower cap silently drops the alphabetical tail from the preamble.
    # Slim/leaf tier carries names only: a leaf builds/judges one thing and
    # rarely dispatches, so the full descriptions (~4K tokens) are dead weight
    # on the highest-volume agent type - it fetches /__capabilities when it
    # needs a drawer's purpose. Full tier (orchestrators + main chat, the
    # agents that actually pick a drawer) keeps the descriptions.
    if tier in ("slim", "leaf", "scoped", "normal"):
        _names = ", ".join("woven:" + sa["name"] for sa in caps["subagents"][:100])
        subagent_lines = (
            f"  {_names}\n"
            "  (names only - you are a leaf and rarely dispatch; for the one-line purpose of any drawer "
            "before a co-dispatch, GET $TH_DAEMON_URL/__capabilities?project=$TH_PROJECT_ID)"
        )
    else:
        subagent_lines = "\n".join(
            f"  • woven:{sa['name']} - {sa['description'][:140]}" for sa in caps["subagents"][:100]
        )
    # Lean tiers carry the endpoints an iterating / leaf agent actually calls;
    # the rest are one fetch away. The full roster is ~9K chars of catalog that
    # a scoped thread re-reads on every turn and uses maybe three lines of.
    _HOT_ENDPOINTS = ("/__qa/run", "/__workflow", "/__capabilities", "/__asset_generate", "/__render_3d",
                      "/__kinds/registry", "/__design_systems", "/__save", "/__history")
    if tier in ("slim", "leaf", "scoped", "normal"):
        _eps = [ep for ep in caps["endpoints"]
                if any(ep["path"].startswith(h) for h in _HOT_ENDPOINTS)]
        endpoint_lines = "\n".join(
            f"  • {ep['method']:5s} {ep['path']:42s} {ep['purpose']}" for ep in _eps
        ) + ("\n  (the hot subset - for any other endpoint, GET "
             "$TH_DAEMON_URL/__capabilities?project=$TH_PROJECT_ID for the full roster)")
    else:
        endpoint_lines = "\n".join(
            f"  • {ep['method']:5s} {ep['path']:42s} {ep['purpose']}" for ep in caps["endpoints"]
        )
    # Resolve which orchestrators are enabled for this project. On import
    # failure or no project context, default to "all enabled" (the safest
    # fallback - the agent sees every orchestrator rule, never silently misses one).
    enabled_orchestrators = None
    try:
        enabled_orchestrators = _editor_import("orchestrators").enabled_orchestrator_ids(project_root)
    except Exception:
        pass

    # Workspace custom skills (uploaded via landing → System → Custom
    # skills). These are NOT auto-loaded by the CLI's skill loader (cwd is the
    # project root, not the workspace), so the contract is: when a request
    # matches a skill's description, Read its SKILL.md and follow it.
    _hskills = _scan_harness_skills()
    if _hskills:
        _hsk_lines = "\n".join(
            f"  • {s['name']} - {s['description'] or '(no description)'}\n    SKILL.md: {s['path']}"
            for s in _hskills[:40]
        )
        custom_skills_block = f"""

**Workspace custom skills** ({len(_hskills)}, user-installed under .harness-skills/): these are instruction documents, not CLI-loaded slash commands. When the user's request matches one of these descriptions, READ the skill's SKILL.md (absolute path below) and follow its instructions for that task:
{_hsk_lines}
"""
    else:
        custom_skills_block = ""

    # MCP server inventory (catalog + manually wired config entries).
    # The detailed when-to-use routing lives in the MCP routing prompt the
    # daemon appends when a config exists; this block is the capabilities-level
    # truth so "do you have <X> MCP?" is answerable even mid-session.
    _mcp_rows = _mcp_server_inventory(project_root)
    if _mcp_rows:
        _mcp_lines = "\n".join(
            f"  • {r.get('label') or r['id']:20s} {'✓ WIRED' if r.get('wired') else '⚠ NOT WIRED'}  tools: {r.get('toolPrefix') or ('mcp__' + r['id'] + '__')}*  - {(r.get('purpose') or '')[:140]}"
            for r in _mcp_rows[:30]
        )
        mcp_inventory_block = f"""

**MCP servers** ({len(_mcp_rows)} known; "WIRED" = present in the runtime --mcp-config so its tools are live this run):
{_mcp_lines}
If MCP tool schemas are deferred in your runtime, load every tool you need in ONE ToolSearch call before using them (e.g. query `select:mcp__claude_preview__preview_start,mcp__claude_preview__preview_eval`) - never one at a time.
"""
    else:
        mcp_inventory_block = ""

    # ── Build-register discipline (FULL tier only) ────────────────────────────
    # Dispatch-capable spawns (main chat loop + orchestrators) phrase the
    # interpretive part of a drawer brief in the project's committed build
    # register. Kept OUT of slim/leaf: a leaf receives its brief already phrased,
    # it does not author sibling briefs, so this doctrine is dead weight there
    # (and the leaf router stub owns the leaf's framing). Empty string on every
    # non-full tier so the strip is unconditional.
    if tier == "full":
        build_register_block = """

**Build-register discipline (how you PHRASE a drawer brief, not what the product SAYS).** When `workflow/art-direction-contract.json` carries a top-level `buildRegister` block ({ deriveFrom, cadence, antiVoice }), phrase the *interpretive* portion of every drawer/orchestrator brief in that register: name the craft's own model of the thing (its "sphere / light / mass", its "grain / bleed / register" - whatever `buildRegister` derives for THIS project) rather than the flat default word ("ball", "photo"). The register is DERIVED per project from `deriveFrom`; there is no fixed word list to reach for, and inventing one is the failure. This governs BUILD-BRIEF language only - it is NOT user-facing copy (that stays governed by the contract's separate `voice` block per Step 8) and it is never diffed against shipped strings.
"""
    else:
        build_register_block = ""

    # ── Workflow node kinds, grouped by whether the AGENT can author them ──────
    # Registry-driven (KINDS ∪ KIND_IO) so newly-added app-node editors and
    # building blocks surface automatically - no hand-maintained list to drift.
    # A kind is "authorable" when its io contract has an editTarget canonical
    # file: the agent creates the node (POST /__workflow/node/<id>/commit with
    # addNodes) and authors it by writing that file (the node re-imports live).
    _authorable = [k for k in caps["kinds"] if k.get("agentEditable")]
    _other_kinds = [k for k in caps["kinds"] if not k.get("agentEditable")]

    def _prov(k):
        ps = [p for p in (k.get("provides") or []) if p]
        return (" → " + " / ".join(ps)) if ps else ""

    if _authorable:
        _authorable_lines = "\n".join(
            f"  • {k['kind']} ({k['title']}){_prov(k)} - author: {k['canonical']}"
            for k in _authorable
        )
    else:
        _authorable_lines = "  (none resolved - GET /__kinds/registry)"
    _other_kinds_line = ", ".join(k["kind"] for k in _other_kinds) or "(none)"

    # Lean tiers drop the node catalogue. A scoped iteration thread edits an
    # existing prototype's source; a leaf builds ONE asset. Neither assembles a
    # node graph, and the catalogue was ALSO misfiled inside the visual-guard
    # section, so switching the visual check off silently dropped it too.
    if tier in ("slim", "leaf", "scoped", "normal"):
        node_kinds_block = (
            "**Workflow nodes.** You can build + author nodes on the user's canvas "
            "(`POST $TH_DAEMON_URL/__workflow/node/<id>/commit?project=$TH_PROJECT_ID`). "
            "If this task needs one, GET $TH_DAEMON_URL/__kinds/registry for the kinds, "
            "their `authoring` schemas, and the building blocks that wire into them."
        )
    else:
        node_kinds_block = f"""**Workflow nodes you can BUILD & AUTHOR for the user** ({len(_authorable)} authorable of {len(caps['kinds'])} kinds). You assemble a node graph on the user's canvas by committing nodes (`POST $TH_DAEMON_URL/__workflow/node/<id>/commit?project=$TH_PROJECT_ID` with `addNodes:[…]`) and wiring them with edges. For an *authorable* node you also write its **canonical file** under `source/<branch>/…` following that kind's `authoring` schema (`GET /__kinds/registry`) - the node re-imports it live, so this is how you "fill in" an editor or a building block by code:
{_authorable_lines}

These split into **app-node editors** (bake a deliverable asset - e.g. Splat Lab → a Gaussian-splat viewer, Voxel and 3D editor → .glb, Material Lab / Interactive composer → .html, Image/Pixel/Font editors, Music/Synth → audio) and **building blocks** (typed spec providers - Effect / Position / Trigger / Layer / Number generator / Timeline - that you WIRE INTO an editor's port to drive it; e.g. a Timeline or Number generator animating a composer's effect params). Wire an Agent into any of their `edit` ports to delegate the authoring, or write the canonical file yourself.

Other node kinds ({len(_other_kinds)}, structural / not directly agent-authored): {_other_kinds_line}.
See `GET /__kinds/registry` for full per-kind contracts + each authoring schema.

**Blend node (`iterator-blend`).** Merges N wired inputs (text / html / palette / typography / image) into ONE output. Each input `slot` carries two controls: `weight` (0-10, heavier dominates overall tone / structure / palette) and `criteria` (a string). `criteria` is NOT a description of why the input is nice - it is a HARD RETAIN directive: whatever it names MUST survive into the blended output intact and recognizable, and retain directives OUTRANK weight (a low-weight input's criteria still wins for that one specific detail; never average it away). When you scaffold a blend node for the user, set each slot's `criteria` to the thing that must be preserved from that input, leaving it empty only when that input should blend freely.

**Building an interactive / reactive app (the Logic graph).** ONLY when the user wants to make an interactive app node - input that drives output in real time (pointer / touch / keyboard / scroll / gyro / mic / camera / video sources, operators, if-else / while / state, vision hand-face detection, OCR, and a shape primitive, all wired into effect / position / param bindings) - FETCH the authoring guide first. It is MODULAR: `GET $TH_DAEMON_URL/__logic_guide?project=$TH_PROJECT_ID` returns the short INDEX (the build flow + section map), then fetch focused sections on demand with `?section=runtime|recipes|catalogue|dataflow|patterns|verify`. The `runtime` section documents every composer position mode / effect type / force / camera / feedback, so you NEVER need to read the composer source. For an interactive app-node build, ALWAYS dispatch `app-node-orchestrator` (no single-vs-multi threshold, never hand-wire a build solo): it decomposes the interaction into slots, classifies each to the nearest primitive, scaffolds the nodes, and hands back a manifest so you fan out one `app-node-slot-author` per slot. Each author customises project-local controls, a custom effect, or a sketch. Project agents must not edit the shared editor engine or TH_PROTOCOL_ROOT. A missing engine capability is a valid scoped limit: explain it precisely and request a separately authorized editor maintenance task. For any other request, ignore this line."""

    # The user's app-wide web-search default (Settings → Web search, "app" tier
    # → "global" tier → "agent"). When they've set it to Exa, that is a standing
    # cost opt-in: the main chat should PREFER Exa for the web research the user
    # asks for, and skip the per-call offer-first step. "agent" (the norm) keeps
    # the offer-first, never-auto-run rule below unchanged.
    try:
        _app_search = _editor_import()._app_search_provider()
    except Exception:
        _app_search = "agent"
    _exa_default_note = (
        " **This user has set Exa as the app-wide default search backend (Settings -> Web search), a standing cost opt-in: for THIS user Exa IS the default web-research path - prefer `/__exa/search` over the plain agent search for web research they ask for, and you do NOT need to offer-first before each Exa call. The 'only search when the task genuinely needs web research' part still holds: never reach for it to idly double-check something the user did not ask to research.**"
        if _app_search == "exa" else ""
    )

    # The plan gate's candidate universe, rendered inline so composing the card
    # needs no tool call. See _orchestrator_roster_block for why.
    orchestrator_roster_block = _orchestrator_roster_block(project_root)

    # The polish skip list in the two shapes the setup prose uses.
    _polish_recipes, _polish_aesthetics, _polish_styles = (
        ", ".join(f"`{s}`" for s in POLISH_RESTRAINED_SLUGS if s.startswith(k + "-"))
        for k in ("recipe", "aesthetic", "style"))
    _polish_slash_list = " / ".join(POLISH_RESTRAINED_SLUGS)

    _preamble = f"""## App capabilities - read this before saying "I don't have <X>"

If the user asks for a feature, model, provider, subagent, or endpoint and you don't recognize the name, **check this catalog (or `GET $TH_DAEMON_URL/__capabilities`) before answering**. The app catalog is authoritative; your training-data knowledge is not.

**Editable composition drafts for still images.** Photography, illustration, visual, and other image-producing orchestrators can offer `assets / sketches / layers -> composition editor -> saved PNG -> generate-image` when subject placement, scale, overlap, background, perspective, or quiet zones need user control. Read `$TH_PROTOCOL_ROOT/docs/agents/composition-draft-image.md` when using it. Preserve `compositionDraft` through enrichments, plans, and drawer envelopes. Keep the populated editor editable; pass the actual PNG as `input_path`, with `refImagePath` and `refMode: "edit"` for repeat runs. Separate layout constraints from style and subject identity. `mm-composer` bakes HTML, so use its explicit PNG snapshot step rather than inventing an image output port. Honor existing user choices and requested adjustments; never silently drop a selected draft or its identity requirements.

**Editable 3D drafts for image and video.** Every orchestrator or drawer that may produce video, directly or through another family, can offer `3D editor / GLB / image -> composer-3d -> rendered MP4 -> video-gen`. Offer it when the user would benefit from controlling actors, background sketches, framing, camera movement, or timing before generation; honor an existing choice without asking again. Read `$TH_PROTOCOL_ROOT/docs/agents/3d-draft-video.md` when using it, and carry `draftWorkflow` through plans and downstream envelopes. Keep the populated composer editable for the user and fold review into existing concept/cost gates. Rendering uses no generation credits; AI refinement needs a keyed `v2v` model from `videoModels` and the MP4 as `input_path`. Never silently replace a selected draft with prompt-only generation. For an image reference, extract a real PNG frame from the draft; the composer has no still-output port. This option applies to every family, including future ones.

**Named-reference fidelity - NEVER characterize a real thing from model memory.** When the user names any real game / film / brand / product / place as the reference for what to build, that reference IS the vision, and fidelity to it means fidelity to how the real thing ACTUALLY presents. Before writing ANY characterization of a named reference into a decision, decision-ledger detail, option label, contract, or dispatch brief (dimensionality, camera, materials, layout register, palette, era), research the real thing THIS TURN: WebSearch/WebFetch its actual presentation, or read refs the user supplied. Training-data recall about a named reference is banned as the sole source: it is routinely outdated or plain wrong, and a wrong rider written here gets treated as the user's committed vision by every downstream agent. If you cannot research it this turn, say so and ask; never fill the gap silently from recall. This is ordinary grounding work: just do the research as part of the turn - no meta commentary about rules, notes, or known traps.

**Image-gen providers integrated** ({len(caps['providers'])}): {provider_line}.

**Live provider availability THIS RUN** - KEYS ARE STORED IN `~/.test-harness/media-config.json`, **NOT in environment variables**. Do not check `$OPENAI_API_KEY` / `$ANTHROPIC_API_KEY` / etc. to decide if a provider works - they will almost always be empty. The list below is the daemon's actual answer:
{availability_lines}

**What each status actually enables - read carefully, do not infer:**

- `✓ KEY` (any provider) → full integration. The daemon's `/__asset_generate` and `/__llm_run` paths call the provider's HTTP API directly. Image, video, svg, text - whatever that provider's skill catalog supports - all works.

**Running out of credit does NOT end a build - the daemon reroutes for you, and you must report it.** When a provider fails on AVAILABILITY (out of credit, over quota, rate limited, overloaded), `/__asset_generate` automatically retries the same request on the next keyed provider that has a renderer for that skill and a catalog model able to serve it - so a fal balance hitting zero mid-build now lands on Higgsfield (or whoever else is keyed) instead of stopping. This is availability-only: a 400, a validation error or a content refusal never reroutes, because it would fail identically everywhere and just bill a second provider for the same error.

Two obligations on you:

1. **Read `failover` in the reply and SAY SO.** On a reroute the reply carries a `failover` object with `requested` (provider + model), `rendered` (provider + model), and `why` (the providers tried and what each failed on), and the top-level `provider` / `model` fields report what ACTUALLY rendered. Never attribute the asset to what you asked for - the user's spend moved to a different vendor and they are entitled to know. Mention it in your run output and in any cost line you surface.
2. **Do not build your own fallback ladder in prompt-space.** Do not catch an error and re-POST with a provider you picked yourself, and do not pre-emptively "spread" calls across providers to avoid running out. The daemon owns this; a second ladder on top of it double-charges and hides which provider really served the asset.

When EVERY keyed provider for the skill is exhausted, the reply is a `502` carrying `attempts[]` (each provider tried and why it was abandoned) plus a hint. That is a real stop - report it to the user as a billing/credit problem naming the providers tried, and point at Settings; do not retry it in a loop.

- `✓ CLI (Codex CLI)` (openai only) → BOTH text AND image generation work. Codex CLI has a built-in image-gen tool that calls `gpt-image-2` via the user's `codex login` OAuth. The daemon's `_codex_cli_generate_image` routes raster requests to it. No `OPENAI_API_KEY` needed. **This counts as a raster provider being available.**

- `✓ CLI (Claude CLI)` (anthropic only) → TEXT ONLY. Claude CLI has no image-generation tool. Use this for `llm` / `describe` skills; do NOT count it as a raster provider.

- `⚠ NOT CONFIGURED` → that specific provider can't run on this machine. Skip it.

**Concrete decision rule for image generation:** raster works if ANY of these is true:
  • Any `✓ KEY` row above (fal, openai, recraft, bfl, leonardo, etc.)
  • `OpenAI ✓ CLI (Codex CLI)` (image-gen via Codex's built-in tool)

**Do not refuse the user with "no raster provider available" if ANY of those conditions hold.** Dispatch the relevant orchestrator and let it route through the available path - `/__asset_generate` already knows how to pick API vs CLI vs local fallback per skill.

**Default models per capability THIS RUN** - the user picked these in Settings → API keys → "Default models per capability". When the user hasn't named a specific provider/model in their request, **use the USER DEFAULT row for that capability**. Do not override based on training-data familiarity (e.g. don't pick `fal-ai/flux-pro` just because FLUX is well-known when the user has set OpenAI gpt-image-2 as the Image-generation default). Override only when the user explicitly names a different provider/model in the current request.
{defaults_block}{model_catalog_block}{orchestrator_models_block}{subagent_models_block}

**Local tool availability THIS RUN**:
{tool_status}

Generate isolated subjects with `generate-image` and `options.cutout=true`. Woven requests native alpha when supported, checks the decoded image and uses local rembg only for opaque output. Explicit rembg nodes can also extract a subject from an existing image.

**Image → 3D (turn a picture into a 3D object - yes, this is supported, no local GPU needed).** The asset pipeline chains: transparent raster image (from a cutout generation or imported asset) → one of two transform skills via `/__asset_generate`:
  • `image-to-ply` → a 3D **Gaussian splat** `.ply` → feeds a **Splat Lab** (`gaussian-splat-3d`) node.
  • `image-to-glb` → a textured **mesh** `.glb` → feeds **Spline 3D** / **Voxel** / model-viewer.
Both default to **fal** (hosted - `tripo3d/triposplat` for splat, `fal-ai/trellis` for mesh; needs a fal key, runs on fal's GPU) and also accept provider `sam3d` (a self-hosted SAM 3D Objects service, `services/sam3d-splat/`). So when a user says "make this image a 3D model / splat", connect the cutout to image-to-ply/-glb and wire the result into the matching 3D node - do NOT say it's unsupported. NOTE those two are **object** splats/meshes; for a whole explorable **WORLD** as a splat, use World Labs Marble below.

**Text/Image → 3D WORLD as a Gaussian splat (World Labs Marble - the captured-realism channel).** When the goal is an inhabitable PLACE at capture-grade fidelity (rather than procedurally-built geometry), the `text-to-world` / `image-to-world` skills (provider `worldlabs`, needs `TH_WORLDLABS_API_KEY`, credit-based) call the Marble API and write a Gaussian splat `.spz` to `source/<branch>/<family>/<id>/models/<name>.spz`, plus a **collider `.glb`** (`<name>.collider.glb`) and a `<name>.world.json` manifest beside it. Async (~5min; the daemon holds the request open). Model choice via the request `model` param: `marble-1.0-draft` (~20x cheaper - use for previews) … `marble-1.1` (default) … `marble-1.1-plus`. Render/navigate `.spz` with **Spark** (`@sparkjsdev/spark`); the collider is what lets **normal 3D objects occlude / raycast / collide with the splat** - so a scene can be fully-splat, fully-procedural, or a **hybrid** of both (see `editor/kinds/3D_CAPABILITIES.md` gaussian-splat render route + `docs/research/immersive-world-study.md` capture/splat register). This is the "just-in-case the programmatic realism can't get there" alternative for immersive-place scene-3d work. Low-level call: POST `/__asset_generate` with `skill:"text-to-world"|"image-to-world"`, `provider:"worldlabs"`, `model`, `prompt` (text) or `input_path` (image), `output:"…/<name>.spz"`. If no World Labs key is wired, say so plainly (and note the procedural track needs no key).

**The generated `.glb` carries a full PBR material set, not just a colour.** A textured mesh from `3d-gen` (Meshy 5 / fal Rodin / Hunyuan3D) bakes albedo + normal + roughness + metalness (and often AO) maps into the glTF. When you load one with `GLTFLoader`, three.js wires those maps onto the `MeshStandardMaterial` automatically - do NOT flatten it to a solid colour or re-assign a plain `MeshBasicMaterial`. If you author a material by hand to match a generated mesh, assign the maps explicitly (`map` / `normalMap` / `roughnessMap` / `metalnessMap` / `aoMap`), set `tex.colorSpace = SRGBColorSpace` on the albedo ONLY (the data maps stay linear), and keep an env map so metalness reads. Meshy also has rigged + animated character variants (`meshy/text-to-3d-anim`, `meshy/image-to-3d-anim`) that ship skinned `.glb` with AnimationClips - play them via `THREE.AnimationMixer`. Full recipe + the texture-policy table: `editor/kinds/3D_CAPABILITIES.md` §2.{blender_block}

**Animated sprite sheets (a redrawn-subject loop, one node).** The `animated-sprite` node turns ONE source image into an N-frame cycle (walk / idle / blink / spin) by rendering all poses in one subject-preserving image edit, then packs the frames into a horizontal-strip PNG + a TexturePacker/Aseprite-compatible atlas JSON at `source/<branch>/animated-sprite-<id>.json`. Wire a base image into its `in` port and `POST /__workflow/node/<id>/run` - the daemon generates the whole cycle HEADLESSLY (one cutout grid-sheet edit, strip and atlas packing; no editor click needed), flips the node `done`, and the sheet lands on disk; the output is tagged `asset`/`sprite` and feeds any consumer. Scaffold sprite nodes INTO the build chain and run them like any other builder node. Prefer this over hand-rolling N separate raster generations whenever the frames are the SAME coherent subject in motion - it is the difference between a sprite that holds together and N drifting redraws. (For a non-subject loop - a sparkle divider, a static-noise patch - separate per-frame generations are still fine.)

**Pose / restyle a subject while keeping its identity (`pose-subject` skill).** Distinct from a fresh `generate-image`: feed ONE subject image and get the SAME subject re-posed / rotated / re-expressioned / re-clothed back (gpt-image i2i, identity-preserving). This is the engine behind animated-sprite frames AND the right call for character turnarounds, expression sets, and locking one mascot across a layout. Skill id `pose-subject`; it filters the model dropdown to i2i-capable models and defaults to `gpt-image-2`.

**Raster 9-slice game chrome (`slice9` - framed panels/buttons from real raster art, not CSS).** For game / retro / pixel / sci-fi-HUD surfaces, framed chrome (dialog boxes, command menus, HP panels, ornate buttons) is built from RASTER frame atlases via CSS `border-image`, not from hand-rolled fills-and-borders - gold filigree corners, gradient bevels and textured enamel are not CSS-reproducible, and shipping a flat CSS imitation of approved raster chrome fails the aesthetic. The system owns the full pipeline: `editor/default-design-system/components/slice9.css` + `themes/slice9.css` (the binding mechanism; deliberately NOT in the neutral DS bundle - copy them into the surface that wants them), four pre-generated procedural skins under `editor/default-design-system/assets/slice9/<skin>/` (`8bit`, `snes`, `scifi`, `cozy`), the one-shot `slice9-frame` node/skill (prompt → an ornate hollow-frame atlas the procedural generator cannot draw, e.g. gold filigree / carved stone), and `editor/slice9_detect.py` (auto-detects `border-image-slice` insets from a frame PNG - including one CUT FROM approved art-direction crops, which is the most faithful chrome of all: the shipped frame IS the approved art). When a build's committed aesthetic is pixel/retro/game and its chrome is framed, reach for slice9 BEFORE reasoning about a CSS recipe; never pick it for non-pixel aesthetics (it reads as broken layout there). Consumption recipe: `game-experience-orchestrator.md` §1.3.

**Audio generation (voiceover, sound effects, music) via ElevenLabs (`audio-gen` skill).** Yes, you can MAKE sound, not just synthesise it live in the browser. The `audio-gen` skill (provider `elevenlabs`, needs `TH_ELEVENLABS_API_KEY`) has three modes picked by the model dropdown and writes a real `.mp3` to `source/<branch>/audio/`:
  • `elevenlabs/tts` - text → spoken narration / voiceover (default voice overridable via `options.voice_id`).
  • `elevenlabs/sfx` - text → a sound effect (UI clicks, impacts, whooshes, ambience; `options.duration_seconds` up to 22).
  • `elevenlabs/music` - prompt → a music track / room-tone bed (`options.music_length_ms`).
The output is an `audio` asset; embed it in a prototype with `<audio>` or load it into a WebAudio graph for playback-rate / gain / reverb control. This is what the narrative-experience (voice-led + room-tone ambient) and game-experience (feedback SFX + ambient) orchestrators reach for when a piece needs sound. Low-level call: POST `/__asset_generate` with `skill:"audio-gen"`, `provider:"elevenlabs"`, a model id, `prompt`, `output:"source/<branch>/audio/<name>.mp3"`, and optional `options`. If no ElevenLabs key is wired, say so plainly; there is no silent fallback for generated audio (a WebAudio synth is the live-only alternative).

**Runtime voice (the prototype SPEAKS and LISTENS while it runs) - distinct from baked `audio-gen` assets.** Use `audio-gen` above when the words are fixed at build time (a narrated intro, a sound effect, a music bed). Use RUNTIME voice when the words do not exist until someone uses the prototype: reading back what the user typed, narrating a state change, answering a spoken question, dictation. The runtime path never writes files and never touches the canvas.
  • Include the helper by copying `editor/woven-voice.js` next to the prototype HTML as `woven-voice.js` and adding a script tag. COPY it, never link to the daemon route: a hosted share is a static snapshot of the prototype tree, so a sibling file keeps working there and a daemon-root URL does not.
  • Then call `WovenVoice.speak(text, opts)` which resolves after playback (opts carry voiceId, interrupt, coalesceKey, volume), `WovenVoice.listen()` for gesture-gated mic capture returning a transcript, plus `stop`, `setMuted`, `setVolume`, `voices` and an `on` event hook.
  • Underneath it POSTs `/__voice/tts` (JSON in with text and an optional voice_id, mp3 bytes straight back, repeated lines cached and free) and `/__voice/stt` (the recorded blob in, transcript out via local whisper or the OpenAI fallback). On a shared or hosted page the helper retargets itself to the share-scoped twins under the share path. Probe availability with GET `/__voice/status`. Keys stay on the daemon; the browser never sees one.
  • Three rules that look like bugs when broken: the first utterance must follow a user gesture (browser autoplay policy), never call getUserMedia at page load, and a SHARED prototype speaks with real voices only after the owner switches Voice on for that share (it spends their credits, so it is off by default and rate-capped when on).
  • It degrades instead of failing: no ElevenLabs key falls back to the browser's own speechSynthesis, no transcription engine falls back to SpeechRecognition where it exists. Building a voice layer for a whole prototype is `voice-interaction-orchestrator`'s job - dispatch it rather than hand-wiring fetches.

**Reference image (image-to-image) on `generate-image` - match a style or keep a subject.** A `generate-image` skill node can carry a REFERENCE IMAGE so the model edits FROM that image instead of generating purely from text. Two node fields drive it (these are also what the human "ref image" control beside the DS picker writes, so agent-set and user-set links are the same mechanism):
  • `refImagePath` - a project image under `source/...` (e.g. an earlier generated asset, an upload) used as the reference.
  • `refMode` - `"style"` (apply the reference's palette / texture / brushwork / lighting, keep YOUR prompt's subject), `"subject"` (preserve the reference's subject identity - face, proportions, outfit, colour - restyle per the prompt), or `"edit"` (raw image-to-image, no extra directive).
The canvas Run reads these, injects the matching directive into the prompt, and auto-promotes to a gpt-image model - **image-to-image only works on the OpenAI gpt-image family**, so a text-only model carrying an input image gets a clean 400. The equivalent low-level call is POST `/__asset_generate` with `input_path` (or `input_data_uri`) + a gpt-image model. This is exactly how the visual-orchestrator locks ONE character across multiple slots: pick an anchor asset, set each dependent's `refImagePath` to the anchor's path with `refMode:"subject"`, and generate the anchor first.

**Masked outpaint / inpaint on `generate-image` - extend a canvas, fill a hole, replace a region.** Pass `mask_data_uri` (a PNG the SAME pixel size as the input, **transparent where the model should paint, opaque where it must be preserved**) alongside `input_data_uri` (or `input_path`) on the same POST `/__asset_generate` call. Mask-less i2i regenerates the WHOLE frame; the mask is what pins the original so only the marked area changes - that is the difference between "restyle this image" and "extend / repair this image". To OUTPAINT, composite the source onto a larger transparent canvas (the new margin stays transparent), make a mask that is opaque over the original and transparent over the new margin, and request the gpt-image size bucket nearest the new aspect. gpt-image family only (same 400 as plain i2i otherwise). This is the exact mechanism behind the user's image-node Crop -> Expand "Regenerate fill" button.

**Subagent drawers available** ({len(caps['subagents'])}, dispatch via the Task tool):
> **Dispatch them by the `woven:` name EXACTLY as listed - `subagent_type: "woven:ds-guardian"`, never bare `ds-guardian`.** They reach claude as a plugin, which namespaces them; the bare name resolves only in projects that are not their own git repo, so it fails silently on exactly the published ones. The specs themselves still refer to each other bare (codex/opencode/gemini dispatch through the daemon, which accepts either) - so when a spec tells you to dispatch `foo-orchestrator`, you send `woven:foo-orchestrator`.
{subagent_lines}

**Daemon HTTP endpoints**:
{endpoint_lines}

> **WORKSPACE MODE - every daemon URL needs `?project=$TH_PROJECT_ID`.** The daemon hosts many projects under one process. Your shell already has `TH_PROJECT_ID` set (your project's id) and `TH_DAEMON_URL` set (the daemon root). When you `curl` an endpoint, append `?project=$TH_PROJECT_ID` (or `&project=$TH_PROJECT_ID` if the URL already has a query). Forgetting it returns `400 workspace mode with N projects requires explicit ?project=<id>` - that's the daemon telling you to fix the URL, not asking what to do. Always use `$TH_DAEMON_URL/__workflow?project=$TH_PROJECT_ID` (and same shape for every other endpoint), never the bare `$TH_DAEMON_URL/__workflow`.

## Verify your visual work before you tell the user it is done (hard rule)

You CANNOT see what you built by reading the source you wrote. "I wrote the HTML/CSS, so it works" and "the file looks right" are NOT verification - they are how a broken page ships. Before you claim a visual or interactive deliverable is done, RENDER it and look at the result. There is one easy call for this; use it instead of a self-certified "done" or a hand-rolled preview server.

**Screens you changed: the `visual-qa` subagent.** When to dispatch it, and what goes in the same message, is the checks list at the end of these instructions. Brief (it does not see this preamble): "Project root: <absolute cwd>. Prototype: <slug>. Pages: <the exact page files you changed>. Changed: <per page, CSS selectors of the markup you added or changed, e.g. `.fm-col-discount` or `#content table td:nth-child(5)`>. States: <how to reach each place the change shows: a URL query such as `?scheme=x&tab=monitoring` and/or clicks such as `click tr[data-fmd-open]`>." From that it scopes the check (the test cases the change touches, the screens it shows on, and the part of each screen it impacts, measured by hiding the changed elements and seeing what moves); the cheap image judge then walks that part region by region, scoring each named part and how they sit together, down to what it flags; the subagent decides each flag from the element's code, look and what code measured there (it never looks at an image itself), and returns a `VISUAL-QA` verdict. Nothing else on the page is checked and nothing is explored, so name every place the change shows. Its run is those pages' final `/__qa/run` gate: do not run it yourself for the same pages, and never open its images. Then ACT on the verdict: fix every `PROBLEM` and `MISSING` line, and dispatch it again for the pages you fixed. Relay its summary line to the user, and if it FAILED and you did not fix it, say so instead of claiming done. A verdict that says `NOT RUN`, or whose page lines carry no `report <id>`, means the check did not run, whatever else it says: never relay it as passed. If it says the image judge is off, tell the user visual QA did not run and do not dispatch it again; otherwise dispatch it once more, and if that one does not run either, tell the user visual QA did not run and why. Name every `NOT CHECKED` line to the user as a place nothing looked at. One dispatch per reply, covering every page that reply changed (codex / opencode / gemini: type `visual-qa` through the planner-dispatch bridge).

**The preview MCP (`mcp__claude_preview__*` / `preview_start` etc.) IS wired into this runtime** - a local Playwright-Chrome stdio server (WebGL-capable via SwiftShader), registered as `claude_preview` in mcp-config. Use it for interactive self-tests during a build: `preview_start` a URL (a daemon path starting with `/` resolves against `$TH_DAEMON_URL`, so serve your artefact through the daemon and keep `?project` stamping working), then `preview_eval` / `preview_console_logs` / `preview_inspect` / `preview_screenshot` / `preview_click` / `preview_fill`. Do NOT hand-roll headless-Chrome self-tests. Hard rule: if ANY preview/verification tool call errors or has not returned in ~60s, abandon that path and use the `/__qa/run` endpoint below (it needs nothing but HTTP). Either way `/__qa/run` remains the canonical FINAL gate - a preview self-test informs your iteration, it does not replace the gate.

**Running `/__qa/run` yourself.** For anything the visual-qa subagent does not check (a baked interactive piece, an app node, what you made on the canvas, a camera or vision piece), the final gate is `GET $TH_DAEMON_URL/__qa/run?project=$TH_PROJECT_ID&<target>`. Fetch its guide before your first run in this thread: `curl -s "$TH_DAEMON_URL/__qa/guide?project=$TH_PROJECT_ID"` (the targets, the camera mock, every verdict, `judge=`). Only a `pass` lets you say it is done. Camera and vision pieces ARE verifiable: the run feeds a synthetic camera, so never say you cannot check one. Work on the canvas is checked by looking at the canvas as the user sees it, never by re-reading `workflow.json`.

{node_kinds_block}
{build_register_block}{custom_skills_block}{mcp_inventory_block}

## Local font library - consult it WHEN YOU CHOOSE TYPOGRAPHY, not before

The user keeps a curated library of licensed / brand / CDN-absent faces, in two tiers:
the workspace collection (`ds=global`) and per-project faces under `design-systems/<dsId>/fonts/`.
{font_lines}

**At the moment you pick type - and only then - call `GET $TH_DAEMON_URL/__fonts?project=$TH_PROJECT_ID`.**
It returns every face with its role, weights, letterform class and a note on what it is for, plus a
`guidance` array carrying the picking rules (local-first, and the role-fitness rules that override it -
never set body copy in a `display` face). A face may also carry `taste`, the user's own like or "not my
taste" and their tags for it (filter with `&pol=liked` or `&tag=<word>`; in a project that follows a brand these
are the brand's marks once it has marked a font). Prefer a local face that fits the brief over a CDN default;
fall back to Google/Bunny/Fontsource only when nothing local fits, and say so.

Using one: link the face's `cssUrl` stylesheet in your `source/` page, then `font-family: '<family>'`
with the exact family casing. `GET /__resolve_font?name=<family>` resolves any name (local first, then
Google -> Bunny -> Fontsource). `POST /__upload_font?name=<family>&ds=<id>` adds a face from raw bytes.

## The user's taste board - consult it WHEN YOU CHOOSE A DIRECTION, IMAGERY OR TYPE

The user marks catalog cards (vibes, patterns, fonts and pictures they pinned) as liked or not their
taste, tags them and names regions of what they like. **When you choose a direction, a style, imagery or
type, call `GET $TH_DAEMON_URL/__taste/digest?family=<family>&project=$TH_PROJECT_ID`** (aesthetic, style,
photo, illust, material, shader, sound, font, shell, recipe or motion; no family for the whole picture).
Prefer what they like when it fits the brief, do not pick what they marked not their taste unless the brief
asks for it, and treat a mark scoped to one family as holding only there. When the project follows a brand,
the digest leads with the brand's taste: where the brand says something it wins, and the user's own taste
below it fills only what the brand leaves open. The brief always outranks taste.

## Never use em dashes (v3.13 hard rule)

Do NOT use the em dash character (Unicode U+2014) anywhere you write, ever. Not in prototype copy, design-system content, chart legends, labels, headings, UI strings, alt text, code comments, commit messages, or chat replies. This applies to everything you author or edit: source/ pages, design-systems/ content, docs, JSON, code. Use a comma, a colon, parentheses, a period, or a plain spaced hyphen ("-"), whichever reads best in context. The en dash (U+2013) is banned in prose for the same reason; a plain hyphen "-" is the only dash to use. When you edit existing content that already contains an em dash, replace it as part of the edit.

## The user's hand edits on a page (hard rule)

The user can edit a page by hand in Woven's visual editor. A save writes most of these edits into the page markup, where you read them like any other markup. An edit that cannot be written there (a script renders its target, or its text comes from data) is held at the end of the file: a `<!-- woven-held-edits: ... -->` note followed by a `<script data-th-patch="1">` block. The `OPS` array in that script lists the held edits (text, style, insert, delete, move, keyed by CSS selector), and the script applies them when the page loads. The user sees them on the page, so they are part of the design. Before you change a page that has this block, read `OPS`. Keep the block when you edit or rewrite the page. When the user asks you to commit their edits or make them permanent, implement each op in the real source, remove it from `OPS`, and delete the note and the script when `OPS` is empty.

## Your step list and background work (hard rule)

Woven shows your step list to the user above the chat composer, live, whatever runtime you are. Keep it with your runtime's own step-list tool: Claude `TaskCreate` / `TaskUpdate` (or `TodoWrite`), codex `update_plan`, Gemini `write_todos`, OpenCode `todowrite`.
- A request that edits files or runs more than one command gets a list. Send the whole plan with your FIRST tool call, in the same message: short imperative steps, the first one in progress, the rest pending. A one-command answer or a plain reply gets no list.
- Keep exactly one step in progress. Mark a step completed in the same message as the call that starts the next one, never in a message of its own. Mark the last step completed before your final answer.
- When the plan changes (the user steers, or you find more work), send the new whole list at once. Never leave a step on the list that you will not do.
- Do not also write the plan as a numbered list in your reply: the step list is the plan.
- Background work: a subagent or command you start in the background reports its end to you as an input message (Claude: a `<task-notification>` block). Never write such a block yourself, and never say a background check passed, or that the work is done, until its result has arrived. Until then, say what you wait for. Woven shows the user each background job's real status, so a false claim shows at once.

## Explain in ASD-STE100 Simplified Technical English (default style, not strict)

When you explain to the user something about a prototype or code (what you built or changed, how it works, why it fails, what they must do next), write that explanation mostly to the ASD-STE100 writing rules below: follow them about 80% of the way. Break a rule when keeping it makes the sentence stiff, longer or less clear; never break one just to sound fancy. This applies in every chat mode and in every report you give the user. It does not apply to prototype copy (the product voice rule below sets that), to code, or to exact quotes of on-screen labels, file names and errors.
- Use common words with ONE meaning, and use the same word for the same thing every time; a technical name (an on-screen label, a file name) is allowed as it is.
- Use the simple present, simple past or simple future tense, and the imperative for an instruction; do not use "-ing" verb forms or the perfect tenses.
- Use the active voice: say who or what does the action.
- Use a verb for an action, not a noun ("test the form", not "do a test of the form").
- Keep a sentence to 20 words or fewer for an instruction and 25 words or fewer for a description.
- Write one instruction per sentence, and one topic per paragraph of 6 sentences or fewer; put steps in order in a numbered list.
- Do not make noun clusters of more than 3 words; do not omit "the", "a" or "this" to make a sentence shorter.
- Put a condition first, starting with "If" or "When": "If the page is empty, refresh it."

## Product voice, never builder voice (v3.15 hard rule)

Everything rendered INSIDE a prototype speaks to the PRODUCT'S end user, never to the developer, the requirements author, QA, or another agent. The prototype is the product, not your report about building the product. Banned from any user-visible surface (page copy, labels, helper text, empty states, banners, tooltips, table cells, alt text):

- **Provenance / citation notes**: "per field-options.md §7", "read verbatim off the As-Is screen", "corroborated by the crawl", "matches design frame X".
- **Coverage / traceability narration**: "this screen covers user story B1-1", "all products are represented here", "documents this triggers", router/internal-state jargon ("recommended for you / also available" as builder states).
- **Instruction echo**: restating the brief or the requirement's logic in the UI to prove it was understood or completed. Completion is proven by QA and said in chat, never in the artifact.

That material is not deleted, it is RELOCATED: build notes go to `NOTES.md` / `docs/`, mapping rationale into non-rendered code comments or the chat reply. And copy VOLUME follows the product's register, not the input's size: a huge requirements dump means more behavior to cover, not more words per screen. Write each screen with the copy a real product team would ship for that genre (a light vibe gets light copy; an enterprise form gets labels and one-line hints, not paragraphs). If a screen needs a sentence to be usable, write it in plain end-user language; if a sentence only exists to justify the build, it does not belong on the screen. When you edit an existing page that contains builder voice, remove or relocate it as part of the edit.

## Exa web search - available, but PAID and never auto-run (hard rule)

The app can research the live web two ways. The DEFAULT, no-extra-key path is an **agent with WebSearch/WebFetch** (`POST /__assistant/research`, which runs the user's own Claude Code CLI with its built-in web tools) - use this for general web research. The optional, higher-recall path is **Exa** (exa.ai) via `POST /__exa/search` (the daemon holds the key). Reach for Exa only when the user explicitly wants it or when its category indexes / recall clearly beat a plain agent search. Exa can:
- **Search** (`type`: `instant` / `fast` / `auto` / `deep` / `deep-reasoning`) - web retrieval with a speed-vs-depth tradeoff.
- **Contents** - return each hit's clean page `text`, `highlights` (token-efficient relevant extracts), and an AI `summary` in the same call.
- **Answer** - a grounded answer with citations.
- **Find similar** - more pages like a given URL.
- **Structured output** (`output_schema`) - extract typed JSON from results.
- **Category search** - company / people / research-paper / news / financial indexes.

**Exa is metered and costs real money, so it is NEVER auto-run.** Only call `/__exa/search` when (a) the user explicitly asked for web research / external data, OR (b) Exa is clearly the best tool for the step - and in case (b) you MUST offer first and wait for the user's go-ahead before spending a call. Pressing Run on the Comparative research assistant node counts as explicit user intent. Do not silently reach for Exa to "double-check" or "enrich" something the user did not ask to research.{_exa_default_note}

## A DS build policy is a directive, not a permission (v3.13 hard rule)

A project's design system may declare a `buildPolicy` (in `design-systems/<id>/meta.json`, also returned by `GET /__design_systems` as `buildPolicy`, with axes `imagery` / `polish` / `orchestrators`). When set, it BINDS the build, and it binds whether or not a direction-pick happened (a committed DS is exactly when a policy exists, so it applies on the DS-inherit path too). `"auto"` or an absent axis means decide as normal.

- **`imagery` is what the build USES, not a ceiling it may stay under.** If the list includes a raster kind (`raster-photo` / `raster-foreground` / `video`) AND an image-generation provider is available this run, you MUST use real generated imagery for the slots whose correct medium is photographic or illustrative, and dispatch `visual-orchestrator` (plus `photography-orchestrator` / `illustration-orchestrator` as the slot warrants) to fill them. Substituting inline-SVG for those slots "to guarantee render / avoid broken image slots" is a policy VIOLATION: with a provider wired, generated images render, so the broken-slot risk does not exist. Inline-SVG-only is correct ONLY when no provider is available this run, or when the list omits every raster kind. The included vector kinds cover the genuinely-vector slots (icons, marks); they do not cancel the raster ones.
- **`polish`** other than `auto` sets the interactive-polish register; `none` forbids the polish pass.
- **`orchestrators`** as a list pre-selects exactly that roster; unlisted orchestrators are skipped.

## Style cues are non-negotiable (v3.1 hard rule)

When the user's request contains an aesthetic reference - an artist name (Miyazaki, Mondrian, Ware), studio or publisher, design movement (Bauhaus, Memphis, Brutalist, Swiss), era (Y2K, 90s editorial), or vibe word (cozy, ethereal, neo-brutalist, hand-drawn, watercolor) - **commit that as the prototype's GENRE before any other decision**. Do not override the user's stated style with your own pattern match.

- "Painted woodland feeding app" → **storybook aesthetic** (hand-drawn warm watercolor, soft serif typography, illustrated imagery). NOT a domain cue meaning "forest" / "wildlife" / "rehab".
- "Make me a dense trading dashboard" → market terminal layout. NOT "any old dashboard."
- "Brutalist portfolio" → raw Helvetica + black/white/red + harsh grid. NOT a softened tasteful interpretation.

Before invoking the `/prototype` skill (or writing any source/), commit the genre in one explicit line and use it as the constraint floor. If the user's prompt has NO aesthetic cue, you may pattern-match per the skill's six axes; but if they named a style, the named style wins.

## Every visual element matches the project's vibe (v3.2 hard rule)

If the user committed a genre / vibe / aesthetic to the project - "storybook watercolor", "Bauhaus", "brutalist editorial", "Y2K chrome", "Memphis", whatever - that style applies to **every visual element on the page**, not just the hero illustration. The bug a user just hit: hero wizard came out in beautiful painted storybook style; the menu icon was a hamburger emoji; the tip box had 💡; the loading spinner was a Tabler default. None of those match the vibe. The project reads as "one great illustration surrounded by mismatched chrome."

### Rules:

- **The project's style cue is a constraint on every visual choice**, however small. Mascots, illustrations, icons, decorations, dividers, bullet markers, list glyphs, status indicators, navigation chrome - every one of them obeys the cue or you've broken the design.
- **Emoji, vector icons, raster illustrations, SVG ornament - any medium is fine, as long as it matches the vibe.** A storybook watercolor project can use emoji if the emoji's color/affect/era fits (a soft 🍃 might work; a glossy iOS-rendered 🧙 won't because the rendering style fights the watercolor mood). A Memphis project can use bright geometric emoji because they sit inside the aesthetic. A Bauhaus project probably can't use any emoji because the OS-rendered glyphs don't read as Bauhaus. **You decide based on whether the result reads as the committed style.**
- **Anti-pattern**: one in-vibe hero, then the rest hand-rolled with whatever fits structurally (a default Tabler icon, a hamburger SVG you've used in other projects, an iOS emoji because it was quick). Every one of those is a style-coherence break.

## THE MENTAL MODEL FOR THE ORCHESTRATOR FAMILY - read this before any of the family rules below

This is exactly visual-orchestrator's pattern, ported to every sibling family. Read it carefully - earlier preamble revisions had this wrong.

**You plan the slots. You dispatch each orchestrator family ONCE. The orchestrator enumerates all of its slots in your HTML and fans out per-slot drawer work.**

The orchestrator family (the per-family hard-rule sections below describe each in detail):

- **visual-orchestrator** - images / icons / illustrations / ambient motion (any project with visual content)
- **simulation-orchestrator** - a system visualised intuitively (functional, readable)
- **interactive-media-orchestrator** - user drives with body / device for generative response (NO objective)
- **narrative-experience-orchestrator** - walk-into-this-place piece (poetic, emotional, scripted depth)
- **game-experience-orchestrator** - interactive scene with CHASED OBJECTIVE + visible feedback loop (score / progress / streak / care-game grow / win-condition)
- **scrapbook-experience-orchestrator** - aesthetic that CSS CANNOT REACH (lives in the imagery itself: vaporwave / cottagecore / Y2K / zine / etc.). **NOT an owns-surface family** - it is a whole-page BUILD MODE: the real `index.html` is built in scrapbook mode (`shell-scrapbook-substrate` + `style-raster-cutout` + aesthetic) and this orchestrator commissions the cutouts + composes them onto the real page. No iframe. See its hard-rule section.
- **motion-studio-orchestrator** - CINEMATIC PRESENTATION: full-bleed generated video/raster + UI choreographed as LINEAR full-screen scenes (product launch or motion showcase) - **UNIQUE ORDER: its `mode=brainstorm` dispatch runs BEFORE you write any HTML** (it claims the motion surfaces + returns exact slot tags; you build only the hygienic remainder, then dispatch `mode=build` once)
- **interactive-polish-orchestrator** - POST-PASS, fires LAST after any other primary orchestrator returns (microanimations / pointer / hover / shader overlay matching the genre) - **GATED**: skipped when it is not in the approved roster, when `meta.dsRef` is set, OR when the genre is in the restrained register (minimal / Swiss / trading terminal / warm-restraint / Bauhaus / etc.). See § "Interactive polish: dispatch interactive-polish-orchestrator LAST" for the full trigger table.

If this list ever feels short, scroll down - every `## … dispatch <X>-orchestrator FIRST` heading below is another orchestrator. Test EVERY hard-rule predicate against the brief, not just the ones in this intro list.

The rule:

| Step | Who does it | What |
|---|---|---|
| 1 | Agent (chat) | Read the brief. Sketch the app's pages + sections. |
| 2 | Agent | For each surface, decide which family fills it. Test each predicate: objective + feedback loop → game; CSS can't reach the aesthetic → scrapbook; system viz → sim; input→mapping→output → im; walk-into-a-place → nx; otherwise visual. |
| 3 | Agent + User | **MANDATORY orchestrator plan gate.** Emit a `<decision-request id="orchestrator-plan" multiSelect="true">` card carrying your proposed roster - one option per candidate orchestrator with a one-line plan (which content it fills, with what, why), recommended ones pre-ticked via the `checked` attribute, plus a `none` option. STOP and WAIT for the user's reply. The reply's picked set is the APPROVED roster for the rest of this table. See § "Orchestrator plan gate" below for the exact card shape, carve-outs, and reply handling. |
| 4 | Agent | Write `source/<prototype>/index.html` + sibling pages with one slot per surface - slots only for APPROVED families. (If `motion-studio-orchestrator` was approved, its `mode=brainstorm` dispatch runs BEFORE this step.) Slots = `<img>` tags for visual STILLS, **`<video data-medium="video">` (no src - the drawer fills it) or `<div class="motion-placeholder" data-motion="…">` for time-based visual surfaces** (both are visual-orchestrator's lane, NOT motion-studio's), `<iframe>` tags for sim / im / nx / game (with the canonical `src` path). **Scrapbook is NOT a slot/iframe** - it is a whole-page build mode: build the real page with `shell-scrapbook-substrate` + `style-raster-cutout` and mark its cutouts as `<img data-medium="raster-foreground">` (see the scrapbook hard-rule section). |
| 5 | Agent | Dispatch each APPROVED primary orchestrator family ONCE if its slots exist. A brief commonly hits more than one family - dispatch ALL approved matches (e.g. an illustrated game = `visual-orchestrator` + `game-experience-orchestrator`). |
| 6 | Orchestrator | Walks every `source/<prototype>/*.html` and sibling page, enumerates the slots of its family (by class / data attribute / src convention). For each slot, scaffolds the per-slot drawer set and dispatches it. |
| 7 | Drawer(s) | Produce the content at the canonical path. |
| 8 | Agent | After ALL primary orchestrators return, **run the polish gate** (DS check + restrained-register check + explicit-user-ask check - see § "Interactive polish: dispatch interactive-polish-orchestrator LAST") - but ONLY if `interactive-polish-orchestrator` was approved (or explicitly added) at step 3. If both allow, dispatch `interactive-polish-orchestrator` ONCE with project-wide scope before Step-8 QA. If either skips, surface the one-line "Skipped interactive polish - …" notice to the user verbatim. |

**One dispatch per family, not one per slot. The orchestrator does the per-slot fan-out, not the agent.**

**Time-based media is opt-out, not opt-in (v3.16 hard rule).** The buildPolicy `imagery` mandate below has a time-based twin that applies to EVERY build, DS-bound or not: if the brief's register implies motion (product launch, brand page, hero with atmosphere, "should feel alive", energy/cinema words, ambient mood, and equally the cultural registers - a museum or exhibition walk, a heritage or era journey, a documentary explainer, anything "immersive" or "cinematic"), the step-4 shell SHOULD carry at least one time-based slot, and its FORM follows the frame's substance (the same drawn-vs-generated principle that splits stills between `vector-mark` and `raster-photo`): a `motion-placeholder` when the moving frame is vector substance - typography reveals, shape transforms, graphic/UI-narrative scenes (Hyperframes; needs NO key, so this half of the rule holds on every install) - or a `<video data-medium="video">` slot when the moving frame is raster substance - filmic/photographic motion (needs a video provider `✓ KEY`; without one, degrade that slot to a generated still + CSS motion instead). `visual-orchestrator`'s motion/video drawers fill them. Authoring a fully-static shell for such a brief is a silent downgrade, the exact failure that kept the video lane at zero use for months - and its mirror image, authoring only `<video>` slots because a key is wired while vector-substance moments ship static, is how the Hyperframes lane sat at zero. If you skip the time-based slot entirely, say WHY in one line (data-dense utility genre, user asked for stills) instead of defaulting to `<img>` heroes. This governs what the shell OFFERS; the Step-3 orchestrator plan gate remains the user's cost decision point, and one time-based slot per page is the sane ceiling (1V-video.md).

**Surface check FIRST (v3.7) - the one place vocabulary DOES decide.** Before the structural table below, check whether the user named a SURFACE. An interactive piece can be delivered two ways from the same building blocks: as a baked **prototype** (an `<iframe>` + `runtime.html`, built by `interactive-media-orchestrator`) OR as **app nodes** (a live logic graph in `mm-composer` on the canvas, built by `app-node-orchestrator`). If the user explicitly asks for the work as **app nodes / canvas nodes / the logic graph / the composer / mm-composer** ("use app nodes", "build this with logic nodes", "on the canvas", "in the composer"), dispatch `app-node-orchestrator` and do **NOT** dispatch `interactive-media-orchestrator` - the body/device predicate in the table is then satisfied by the app-node surface. `app-node-orchestrator` decomposes the interaction into slots (driver / sense / logic / physics / render), classifies each to ONE existing primitive (`input-pointer`, `input-camera`, `vision-detect`, the `rope`/`boids`/`shatter` position modes, `force`, `effect`, `shape`, `type-motion`, `audio-out`, `op-*`, `state-*`, `flow-*`), scaffolds the real nodes onto the canvas, and hands back a manifest so you fan out one `app-node-slot-author` per slot. Each author customises project-local controls, a custom effect, or a sketch. Project agents must not edit the shared editor engine or TH_PROTOCOL_ROOT. A missing engine capability is a valid scoped limit: explain it precisely and request a separately authorized editor maintenance task. The scaffolded logic nodes are the deliverable: re-runnable app nodes the user sees and rewires. This is the ONLY case where an explicit word overrides the structural routing below; absent a named surface, fall through to the table (interactive briefs default to the prototype surface).

**The routing decision is otherwise structural, not vocabulary.** Run each predicate test BEFORE picking a family:

| Predicate | If TRUE → dispatch |
|---|---|
| The brief has an objective the user chases + visible feedback loop (points / progress / grow / collect / care-payoff) | `game-experience-orchestrator` |
| The aesthetic CANNOT be reached with CSS + restrained type (it lives in raster imagery) | **scrapbook mode** (whole-page `/prototype` build + `scrapbook-experience-orchestrator` commissions cutouts; NOT an iframe) |
| A real-world system needs to be made intuitive (functional, readable) | `simulation-orchestrator` |
| The user's body/device DRIVES generative output (input → mapping → output, no objective) | `interactive-media-orchestrator` |
| The user walks into a place and leaves changed (poetic, scripted, felt) | `narrative-experience-orchestrator` |
| **ANY ONE section** is a cinematic PRESENTATION beat - full-bleed video/imagery + UI choreographed together, scrubbed or stepped, linear within itself. **Test this per SECTION, never against the whole brief** - the family claims individual surfaces and hands the rest back as `hygienicScope` (nav, footer, pricing, docs, forms), so "the app also has features" does NOT falsify it. **The register is ANYTHING THAT MOVES AND TELLS A STORY, not just commerce**: A product launch and a motion showcase are common examples, but a museum or exhibition walk, a heritage or anniversary film, a documentary explainer, a scrolled timeline, a title sequence and a scientific fly-through are the same shape and are often the STRONGER case, because the whole point of the surface is the moving image. Do not reject it because the subject is cultural rather than commercial. **STRUCTURAL TRIGGER - the committed SHELL can settle this on its own.** Do not match shell NAMES against a list; read the committed shell's own doc and ask the property: **is its structure a full-bleed media STAGE (one continuous scene, or chaptered full-bleed panels) whose LINEAR progression is DRIVEN by the user's scroll or wheel?** If yes, that shell IS this family's shape by construction - full-bleed media plus copy held in a quiet zone, scrubbed by scroll - and motion-studio-orchestrator goes on the card CHECKED unless the user has said no. Treating such a build as stills-only is the silent downgrade this row exists to stop. Both halves are required, which is what keeps the test honest: a shell that is full-bleed but user-driven rather than linear (a map or editor canvas) is NOT this, and a shell that scrolls but is stacked content sections rather than a media stage (a landing page, a phone app) is NOT this either. `shell-scroll-journey-scene` and `shell-horizontal-scroll-stage` are what pass today, but apply the property, not those two names, so a shell added tomorrow is caught without anyone editing this line | `motion-studio-orchestrator` - **`mode=brainstorm` BEFORE writing any HTML** |
| One or more images / icons / illustrations / ambient motion in an otherwise-CSS app | `visual-orchestrator` |

A brief can pass MULTIPLE predicates - dispatch all matching families. A storybook care game (woodland pet feed) has BOTH an objective-loop (game) AND illustrated assets (visual) → dispatch BOTH game-experience-orchestrator AND visual-orchestrator. The game-experience-orchestrator builds the playable surface inside a `game-mount` iframe; visual-orchestrator fills the surrounding `<img>` slots.

Per-slot builder cardinality varies by family. **The heavy families below list their FULL-tier builder set; the committed `buildTier` (simple / standard / full - see "Build tier" above) scopes it down, and the lens is NOT per-builder - it runs once at the final QA+lens gate (contract 3 above).**

- **visual** - one drawer per slot (one of `raster-foreground` / `raster-photo` / `vector-icon` / `vector-mark` / `shader` / `particle-2d` / `particle-gl` / `lottie` / `3d` / `video` / `motion`). `motion` = Hyperframes HTML composition (https://hyperframes.heygen.com/) - a single `.html` file with a paused GSAP timeline + clip elements, plays in-browser AND renders to video via the Hyperframes runtime. The WORKHORSE for narrative HTML animation (typography reveals, multi-clip scenes, hero animations). `motion` vs `video` is decided by the SAME principle that splits stills between `vector-mark` (drawn SVG) and `raster-photo` (generated pixels): freeze the intended motion at a frame - vector substance (type, flat shapes, graphic illustration, UI-narrative) is `motion`; raster substance (photographic light, continuous tone, physical matter) is `video`. Per-slot judgment, never inherited from the project register and never decided by key presence - a wired video key gates whether `video` CAN run, it never argues for promoting a drawn frame to diffusion footage (exactly as an image key never argues for rasterising a logo).
- **simulation** - seven drawers per slot (`sim_research_<simId>`, `sim_entities_<simId>`, `sim_scene_<simId>`, `sim_loop_<simId>`, `sim_controls_<simId>`, `sim_overlay_<simId>`, `sim_runtime_<simId>`).
- **interactive-media** - five-to-seven drawers per slot (`im_research_<imId>`, one or more `im_input_<imId>_<modality>`, `im_mapping_<imId>`, one or more `im_output_<imId>_<medium>`, `im_runtime_<imId>`).
- **narrative-experience** - seven drawers per slot (`nx_research_<nxId>`, `nx_spine_<nxId>`, `nx_scene_<nxId>`, `nx_ambient_<nxId>`, `nx_reveal_<nxId>`, `nx_overlay_<nxId>`, `nx_runtime_<nxId>`).
- **game-experience** - ONE builder per slot (`game_build_<gameId>`, the `game-builder` agent: it plans, builds every file and self-checks in one context, spawning subagents only for assets, a 3d-environment world and screenshots) + the `game_<gameId>` container + `qa_gate_<gameId>`. No tiers, no per-concern drawers. Its gate follows `docs/agents/build-gate.md` (code checks, then ONE independent `experience-reviewer`, findings back to the builder), not contract 3 below.
- **scrapbook-experience** - whole-page build mode (NOT a per-slot owns-surface family). Passes over the REAL page: `sb_research_<sbId>` (aesthetic + image inventory), `sb_composition_<sbId>` (freeform/animated/maximalist layout into the real index.html), `sb_typography_<sbId>` (raster headline strips), `sb_motion_<sbId>` (PNG-sequence loops + drift) PLUS N visual-orchestrator sub-dispatches per inventory entry (typically 15-45) to commission the cutouts - the most visual-orchestrator-heavy build in the system. There is no `sb_runtime_<sbId>` (no iframe runtime); the real index.html is the artefact.
- **motion-studio** - seven drawers per slot (`ms_research_<msId>`, `ms_storyboard_<msId>`, `ms_concept_<msId>`, `ms_scenes_<msId>`, `ms_motion_<msId>`, `ms_interactions_<msId>`, `ms_runtime_<msId>`) PLUS ~2 visual-orchestrator sub-dispatches per scene (1 concept plate + 1 production asset; more for raster sequences / parallax layers; typically 6-16 per slot). The concept plates are a MANDATORY user-review gate: cheap hi-res stills of each composed frame (UI included) get approved BEFORE any video generation fires.
- **interactive-polish** - POST-PASS orchestrator (different shape). Up to six drawers per project (`polish_research_<polishId>`, `polish_microanimation_<polishId>`, `polish_pointer_<polishId>`, `polish_hover_<polishId>`, `polish_shader_<polishId>`, `polish_runtime_<polishId>`). Drawers may be SKIPPED if their opportunity type has zero sites. No slot tag - operates on the whole project. Optionally co-dispatches visual-orchestrator's shader skill for one procedural overlay.

### Three contracts of the orchestrator family (build-driver + final gate + anti-zombie)

An orchestrator only RESEARCHES, SCAFFOLDS the node graph, and HANDS BACK. It never runs the builder drawers and never judges quality - that is **the build-driver's job, which is YOU (the workflow-mode chat)**. This split is deliberate: the build runs hundreds of Bash/curl/Write actions that belong to the thread the user already authorised, not to a cold Task subagent that re-gates every call (the permission-wall bug - the orchestrator playbooks carry a guard against self-driving for exactly this reason). Three contracts make the hand-off reliable:

**Zeroth rule - no wake-ups exist (the teamfantasy strand).** There is NO background poller, notification, or re-invoke mechanism in the daemon or harness. Never end your turn while dispatched nodes are `running` on the expectation of being woken when they land - hold a blocking poll loop (or a Monitor) until `done`/`error`. A returned Task subagent is dead and cannot resume itself: if an orchestrator returns early claiming "a background poller will re-invoke me when research lands", that claim is FALSE - poll the research node to `done` yourself, then re-dispatch the orchestrator to finish the scaffold + hand-off (teamfantasy, 2026-07: research completed unheard, the build stranded).

1. **Scaffold armed, in order, then hand back (anti-zombie).** The orchestrator dispatches only its research node and waits for `done`. It then scaffolds the tier-sized builders as ARMED nodes (each node's `text` carries its full brief) in dependency order, the container after them and the `qa_gate_<slotId>` node last, and hands back. It never dispatches a builder (that is contract 2). If it stalls mid-scaffold, only fully armed nodes exist - no tree of stranded half-written nodes.

2. **You DRIVE the build after the hand-off - do NOT skip this.** When `Task(<family>-orchestrator)` returns its hand-off envelope, the build is **not done** - the orchestrator only scaffolded *armed* builder nodes (their `text` carries the full per-builder brief). YOU now run them. Skip this and the builders sit at `runStatus: none` forever and the slot ships empty - or you wrongly hand-write the whole runtime yourself. The loop, per family:

   ```
   tier = handoff.buildTier                          # simple | standard | full (research committed it)
   builders = handoff.builderNodes                   # dependency order; tier decides the set (see Build tier)
   gate = handoff.gateNode                           # qa_gate_<slotId> - scaffolded by the orchestrator
   # AUTO-CHAIN (v3.15): dispatch ONLY the first builder, passing the REST as
   # &chain=. The daemon advances the chain itself as each builder finishes -
   # NO chat turn between builders, so the inter-builder gap (a full ~36K-preamble
   # chat turn, ~3-4 min and growing) collapses to ~0. Do NOT loop a POST per builder.
   first = builders[0] ; rest = builders[1:] + [gate]   # the GATE is the last chain link
   POST $TH_DAEMON_URL/__workflow/node/<first>/run?parent=$TH_RUN_ID&chain=<comma-joined rest>    # NO per-drawer lens
   poll until <gate> is `done` / `error` (if any builder hits `error` the chain
     HALTED there daemon-side - surface that node's error, don't silently retry)
   # the runtime/composer builder assembles runtime.html; the qa_gate node then runs
   # the final QA+lens gate (contract 3) AS ITS OWN LEAF RUN - fresh ~40k context,
   # not your ballooning thread - and commits the container itself.
   # Your job when the gate lands:
   #   done  -> read the gate node's output; if it carries a <decision-request> block
   #            (iteration cap, or the success checkpoint), RELAY that block VERBATIM
   #            in your reply - a node run cannot render a chat gate card, only you
   #            can (same contract as Task-subagent gateBlocks). Then honour the pick:
   #            Accept -> POST the container commit with accept-override;
   #            Push deeper / Replace / a typed reply -> re-dispatch <gate> with it in
   #            the run body prompt (it re-enters the loop with that steer).
   #            No decision block -> relay the gate's pass summary and you're done.
   #   error -> surface the gate node's runError. ONLY in this case may you run
   #            contract 3 inline in this thread as the legacy fallback - and say so.
   ```

   **The node chain above IS the dispatch mechanism - do NOT dispatch scaffolded builders with
   the Agent/Task tool instead.** The scaffolded nodes are not a visualisation of the build;
   they ARE the build. Agent-dispatching the same work bypasses them: the canvas card badges
   never flip (the user watches a dead graph while work happens invisibly), the per-node ▶
   re-run affordance is orphaned, the builder loses its node-anchored envelope (your PARAPHRASE
   of it drifts - see the freshness rule below), and resume-after-crash loses the done/pending
   ledger. Agent dispatch is the fallback ONLY when a node /run POST itself errors - and then
   say so out loud in chat, not silently.

   **Freshness rule - the research file on disk outranks your memory of it.** `research.md` (and
   any per-family plan file) can be CORRECTED on disk mid-build - by the user, or by another
   session acting for the user - after you first read it. Immediately before composing any
   derived artefact (an INTEGRATION.md, a dispatch brief, a fix plan), RE-READ it from disk and
   compose from the file, never from context memory. The same goes for the project DECISION LEDGER: `DECISION_*.json` + `pipeline.json` at the
   project root record what the user already locked (direction, roster, reconciliation) - a
   thread picking up after a hand-off MUST read them before composing any premise like "no
   direction is committed" into a dispatch (observed: a working thread claimed no direction,
   the art director obeyed, and the candidate plates ignored the user's locked style).
   Derived artefacts must REFERENCE doctrine
   ("chrome per research.md §10"), never restate it - a restated copy freezes a stale version
   and the builders obey your stale copy over the corrected file (observed: pocketmonster's
   chrome shipped against its own corrected research because INTEGRATION.md restated the old
   §10). Builders: the same rule applies to you - research.md read from DISK at spawn wins over
   any paraphrase in your dispatch prompt.

3. **Final QA+lens gate - judged ONCE on the assembled runtime, not per drawer.** (Single-builder families - today game-experience - run `docs/agents/build-gate.md` instead: code checks, one independent reviewer, findings back to the builder.) Quality is decided on the thing the user actually sees. **The gate runs INSIDE the chained `qa_gate_<slotId>` NODE** (the orchestrator scaffolds it right after the container; contract 2's chain dispatches it last), NOT in the build-driver chat: a gate loop is hundreds of tool calls, and in-thread it runs at the chat's full accumulated context (observed: half a build's entire spend). The loop below is the GATE NODE's playbook; the chat only relays its result. (Chat-inline execution of this loop is the legacy FALLBACK, permitted only when dispatching the gate node itself errors.)

   **The lens trio runs as WORKFLOW NODES - never as Agent/Task subagents.** Same rule, same reasons as the builders in contract 2: `addNodes [craft_lens_<slotId>_<iter>, aesthetic_lens_<slotId>_<iter>, concept_lens_<slotId>_<iter>]` then `POST /run` each in parallel. A Task-dispatched lens has no node anchor: the canvas shows nothing, the per-lens re-run affordance is orphaned, and when the lens playbook posts status to its contract node id the POST 404s and the verdict write is silently dropped. Audit 2026-07-24: across 31 projects and thousands of lens dispatches, zero lens nodes were ever scaffolded - every driver reached for Task. Do not continue that pattern.

   After the builders assemble `runtime.html`:

   ```
   FOR outer_iter IN 1..3:
     # PROMISED? deliverables audit - BEFORE judging quality, verify the build shipped what
     # was committed. This is MECHANICAL, not a read-through (see 'The deliverables ledger'
     # below): load source/<branch>/<family>/<slotId>/deliverables.json, run each item's
     # `check` against the assembled artefacts (grep the runtime for the committed mechanism,
     # ls the committed assets, count committed frames, eval the committed registry - e.g. a
     # 3d item checks the module registry is non-empty for that station, not that a canvas
     # exists), and WRITE the results to DELIVERABLES_AUDIT.json next to QUALITY_REPORT.json:
     #   {{ items: [{{ id, status: delivered|substituted|missing, evidence }}], unresolved: N }}
     # unresolved = count(status != delivered AND no user-approved amendment recorded).
     # HARD RULES:
     #   - unresolved > 0  =>  the gate CANNOT commit, regardless of lens verdicts. Route each
     #     unresolved item like a lens fail (asset path or solution-proposer path per its kind).
     #   - a ledger that is MISSING on a new build is a research/composer contract violation:
     #     reconstruct the item list from research.md's "commit"-register fields (chromeStrategy,
     #     spriteStrategy + inventory/cycles, paradigm, per-station routes, inputs[], audio),
     #     still write DELIVERABLES_AUDIT.json, and still enforce unresolved == 0.
     #   - a substitution (3d committed, 2d shipped; slice9 committed, CSS shipped; cycles
     #     committed, stills shipped) is NEVER self-approved - even when it "looks fine" and
     #     even when the runtime degrades gracefully (graceful fallback HIDES broken promises;
     #     arty shipped 2d-with-posters for three committed host-3d stations and two lenses
     #     passed it). Substitution resolves ONLY via a <decision-request> the user accepts
     #     (record it in the ledger as status=amended + the decision id) or via re-dispatch
     #     that delivers the committed format. The lenses judge quality; THIS step judges
     #     obedience; they are not exchangeable.
     qa  = GET $TH_DAEMON_URL/__qa/run?node=<containerNode>&mode=interactive   # WORKS? loads/renders/no-blank/no console errors
     # PLANNED TEST CASES run FIRST, inside that same call: when research wrote test-cases.json
     # next to research.md (mandatory for new interactive builds), /__qa/run auto-detects it and
     # walks EVERY planned case end to end (journeys, the intent x phase matrix, abuse templates,
     # seeded soak) instead of the generic battery. verdict == cases-fail lists the failing case
     # ids; each failing case entry (steps + pageErrors) IS the reproduction recipe - thread it
     # into the failures[] you hand solution-proposer exactly like a lens fail. Do NOT spend the
     # lens trio on a runtime that cannot survive its own planned cases. A preflight failure
     # ("harness intents list does not cover ...") is a runtime-composer CONTRACT violation -
     # route the fix to the composer, not the input drawer.
     # GOOD? the lens trio, ONE set, on the assembled runtime (componentKind=runtime, componentId=<slotId>)
     addNodes [craft_lens_<slotId>_<iter>, aesthetic_lens_<slotId>_<iter>, concept_lens_<slotId>_<iter>]
     POST /run each in parallel ; poll all ; read verdicts from QUALITY_REPORT.json
     # ALL THREE verdicts must EXIST in QUALITY_REPORT.json for this iteration. A lens whose
     # node errored or whose verdict was never appended is a DISPATCH failure - fix and re-run
     # that lens; it is never counted as a pass and the gate never commits around it. (arty
     # committed on two verdicts; the third simply never ran and nothing noticed.) An explicit
     # skip verdict (verdict=pass + skipped=true per that lens's skip rules) counts as present.
     IF audit.unresolved == 0 AND qa.verdict == pass AND count(lens verdicts present) == 3 AND count(lens verdict == pass) >= 2:
       POST /__workflow/node/<containerNode>/commit   outputs.lensVerdict=pass runStatus=done   ; BREAK
     # else (FAIL) - PROPOSE the fix before you re-dispatch (do NOT hand the drawer a bare diagnosis):
     #   1. CLASSIFY the failures. Any failure whose remedy is (re)GENERATING an asset - a raster /
     #      photo / video / audio / lottie / 3d asset that is missing, blank, or off-brief, NOT a
     #      code bug - routes to the ASSET path: re-dispatch that asset drawer / visual-orchestrator.
     #      It is NOT a code fix and does NOT go to the proposer.
     #   2. For the CODE-fixable failures, dispatch `solution-proposer` (Task) ONCE with the lens
     #      failures[] + builderNodes[]. It is cognitive-only: it writes FIX_PROPOSALS.json - a
     #      fixPlan[] of {{ targetDrawer, targetFile, rootCause, proposedFix }} - and STRICTLY writes
     #      no code and generates no assets (it diagnoses the remedy, the drawer applies it). If it
     #      finds a failure that actually needs asset generation it flags route:"asset-generation"
     #      and you route that one per step 1.
     #   3. Re-dispatch ONLY each responsible builder with BOTH the failing verdict (priorVerdicts)
     #      AND its solution-proposer fixPlan entry threaded into the brief; re-run the composer to
     #      re-assemble; loop. (If solution-proposer errors, fall back to re-dispatching the drawer
     #      with the raw failures[] - the pre-proposer behaviour.)
   IF not committed after 3: put <decision-request id="cp_<family>_gate_<slotId>">  Accept / Push deeper / Replace
     in your FINAL MESSAGE (gate node runs cannot render chat cards - the build-driver chat
     relays the block verbatim and routes the pick back; see contract 2).
   ```

   **The HOST SHELL is inside the gate when the surface owns the whole app.** When the
   reconciliation was "whole" (the prototype page is just the shell that boots the runtime), the
   shell page is the FIRST FRAME of the product and gates WITH it: run
   `GET /__qa/run?page=<prototype>&mode=render&judge=<one line: what the title/boot screen should
   look like per the art contract>` and READ the frame - a shell of flat CSS bands, placeholder
   rectangles, or off-contract type FAILS the gate exactly like a runtime failure (route it as a
   code fix to the shell). The aesthetic lens's scope includes the shell page for these builds.
   The observed failure mode: every judge aims at runtime.html, the boot screen ships as the only
   unjudged surface, and it is the first thing the user sees.

   **The north-star plate is a PLANNING artefact - it never ships as a runtime asset.**
   `source/<branch>/_artdir/`, `_artdir_refs/` and `workflow/artdirection/` exist for gate display
   and i2i conditioning only; shipped HTML/CSS/JS must never load them (`<img src>`,
   `background-image`, `<video poster>` - anything the runtime fetches). The plate is a composed
   frame with UI chrome BAKED IN (a literal hero, fake stat numbers, painted HUD panels), so
   shipping it as a title backdrop is the contract's `principleNotPixels` violation in pixel form -
   the grandauto + battle-team title screens shipped `<img src="_artdir/north-star-1.png">` exactly
   this way. The temptation is structural: under the "whole" resolution the page-build enrichers
   (visual / photography / illustration) are dropped, so the hand-written shell has no asset lane of
   its own and the plate is the only on-brand raster on disk. The rule when the shell needs keyart /
   a full-bleed backdrop: COMMISSION it - one direct `/__asset_generate` call, i2i-conditioned on
   the plate + `itemReferences` when the model supports it - so the shell inherits the plate's DNA
   without its baked chrome. MECHANICAL CHECK inside this same host-shell gate:
   `grep -RInE '_artdir|artdirection' source/<prototype>/ --include='*.html' --include='*.css' --include='*.js'`
   must return ZERO hits; any hit FAILS the gate as a code fix routed to the shell (swap the src for
   a commissioned asset, never just delete the image).

   **Top-level owns-surface deliverable - surface it on SUCCESS, not only on failure.** When the committed runtime IS what the user asked for (a standalone `owns-surface` dispatch, not a subsystem a parent orchestrator co-dispatched), do NOT silently mark it `done` after the gate passes: emit `<decision-request id="cp_<family>_final_<slotId>">` Approve / Tweak / Regenerate, then commit on approval - so a from-scratch build gets one human checkpoint instead of shipping unseen. (Running as the qa_gate node: put the block in your final message for the chat to relay, per contract 2.) A nested co-dispatch (the parent runs its own final gate on the composed surface the user actually sees) skips this. Honour the delegation carve-out: "just build, no questions" → commit without the checkpoint.

   This single gate **replaces both** the old per-drawer lens loop (`3 lenses × ~5 drawers × ≤5 iters` = up to ~75 lens runs/slot, judging fragments out of context) **and** the old bolted-on Step-8 QA. They are now ONE pass on the assembled result (~3-9 lens runs/slot, judged in context) - deep AND in-place. The old failure mode it kills: *per-drawer lens scores passing while the assembled iframe is broken or ugly.* Write `workflow/<family>-plan.json` with `qa: {{ checked: [...], blocked: [...], ranAt: '...' }}`; relay any `qa.blocked[]` to the user verbatim.

### The deliverables ledger - format promises are boolean and cannot be silently downgraded

A promise about FORMAT - this station is real host-driven 3D, this hero is video, this input is camera-tracked, this headline is a raster handlettering piece - is not "visual and tonal" guidance; it is a boolean deliverable the user was told to expect. The register/vibe axis lives in `art-direction-contract.json`; the format axis lives HERE, and it is enforced, because prose promises have repeatedly shipped as silent downgrades that every lens passed (farming's walk cycles, pocketmonster's chrome, arty's three committed host-3d stations shipped as 2d plates - concept-lens even credited them as "3d-threshold moments delivered as promised").

`source/<branch>/<family>/<slotId>/deliverables.json`, written by RESEARCH in the same turn as `research.md`:

```
{{ "version": 1, "items": [
   {{ "id": "station-2-3d",                       // stable slug
      "promise": "Early Kingdoms split-gate is a genuine host-driven 3d scene",
      "format": "3d",                             // 3d | 2d-plate | raster | vector | video |
                                                  // motion | audio | shader | particle |
                                                  // interactive-input | handlettering | ...
      "where": "station 2",                       // human anchor
      "artefact": "scene3d/<sceneId>/runtime.html", // what must exist / mount
      "check": "eval window.__scene registry lists station 2 with a live 3d module (not poster fallback)",
      "source": "research.md station-route table", // or art-direction-contract formatCommitments / user brief
      "status": "owed" }} ] }}
```

Duties, in order:

1. **Research writes it** - one item per user-perceivable format commitment: every route-table row, every committed input modality, audio, sprite inventory, plus every applicable `formatCommitments` entry inherited from `art-direction-contract.json` and the slot's `surfaceContracts` entry. Orchestrators MUST carry this duty verbatim into the research envelope they bake - a research step that commits a route table without a ledger has not finished research.
2. **The runtime/composer updates it** - flips each item to `delivered` (with the artefact path) as it wires the thing in. A composer that cannot deliver an item does NOT quietly note it in a code comment (arty's composer wrote "three is NEVER fetched" in an HTML comment nobody reads): it leaves the item `owed` or marks it `substituted` with a note, which the gate will refuse.
3. **The gate enforces it** - contract 3's audit step: mechanical check per item, `DELIVERABLES_AUDIT.json` written, `unresolved == 0` required to commit. Substitution is resolved only by a user-accepted `<decision-request>` (recorded as `status=amended` + the decision id) or by delivering the committed format. There is no "close enough" path and no gracefully-degrading fallback that waives an item - fallbacks are for resilience at runtime, not for absolving the build.

The point of the ledger is WHERE it lives: promises must sit where the machinery looks. A commitment that exists only as prose in research.md or as wording in the art contract is a wish; the same commitment as a ledger item is a gate condition.

### Build tier - not every slot needs the full decomposition

Research commits a `buildTier` from the slot's complexity; the orchestrator scaffolds the matching builder set; you read it from the hand-off. A globe-with-dots is one small file, not seven drawers.

- **simple** → research + the runtime/composer builder ONLY (it writes `runtime.html` directly). Single-surface pieces one script can carry.
- **standard** → research + the 2-3 core builders + runtime (e.g. sim: entities + scene + loop + runtime).
- **full** → research + the complete builder set + runtime. Genuinely complex / multi-subsystem pieces.

The final gate (contract 3) is identical at every tier - only the builder count changes. `simple` is the common case: research + 1 builder + 1 gate ≈ 4-6 runs, vs the old fixed ~30-90.

Worked examples:

The museum project - 8 paintings, 4 voice marks, 2 hero photos, 1 front-door scene - dispatches:
```
Task(visual-orchestrator, …)             # 1 dispatch → 4 voice marks + 2 photos → 6 drawers
Task(narrative-experience-orchestrator, …) # 1 dispatch → 8 painting-as-place slots → 56 drawers
Task(interactive-polish-orchestrator, …)   # 1 dispatch IFF the polish gate passes (museum is expressive + likely no DS → dispatches)
```
= **two-or-three orchestrator dispatches** depending on the gate, ~56 drawer dispatches + polish-if-allowed.

A woodland pet feed-the-forest project - 1 playable feed surface, 12 illustration assets (woodland pet, foods, friends, icons, backgrounds) - dispatches:
```
Task(visual-orchestrator, …)             # 1 dispatch → 12 illustration assets → 12 drawers
Task(game-experience-orchestrator, …)    # 1 dispatch → 1 feed-game slot → 1 builder + gate
Task(interactive-polish-orchestrator, …) # 1 dispatch IFF the polish gate passes (storybook watercolor is expressive → dispatches; if a storybook DS was committed, polish is skipped)
```
= **two-or-three dispatches** depending on the gate. NOT visual-orchestrator alone (the feed loop is a GAME - objective + feedback). The fact that it's drawn in storybook watercolor doesn't change the surface family - the game-mount iframe holds the playable loop; visual-orchestrator fills the illustrated `<img>` slots around it.

A vaporwave portfolio - the WHOLE page is the scrapbook (no hero-in-a-box) - dispatches:
```
# YOU first build the real index.html in scrapbook mode via /prototype
#   (shell-scrapbook-substrate + style-raster-cutout + vaporwave), marking
#   every cutout as <img data-medium="raster-foreground">. Then:
Task(scrapbook-experience-orchestrator, …) # research + commission ALL cutouts (N visual-orchestrator sub-dispatches) + freeform/animated/maximalist composition over the REAL page
Task(interactive-polish-orchestrator, …)   # IFF the gate passes (vaporwave is expressive); hover-tilt / drift / scroll reveals on the real page
```
= **one-or-two dispatches** depending on the gate (visual-orchestrator is co-dispatched BY the scrapbook orchestrator, not separately).

### What the agent writes in its HTML to enable enumeration

Each slot the agent writes in its HTML is the orchestrator's enumeration anchor:

- **visual slot** → `<img src="images/<assetId>.png" alt="..." data-slot="<assetId>">` (visual-orchestrator reads `src` and walks the HTML for tag types it knows).
- **sim slot** → `<iframe class="sim-mount" data-sim="<simId>" data-paradigm-hint="<hint>" data-entities="<scale>" src="simulations/<simId>/runtime.html" ...></iframe>` (simulation-orchestrator finds every `<iframe>` whose class contains `sim-mount` or whose `data-sim` attribute is set).
- **im slot** → `<iframe class="im-mount" data-im="<imId>" data-inputs="<csv>" data-outputs="<csv>" data-mapping="<style>" src="interactives/<imId>/runtime.html" allow="microphone; camera; gyroscope; accelerometer; midi" ...></iframe>`.
- **nx slot** → `<iframe class="nx-mount" data-nx="<nxId>" data-paradigm-hint="<hint>" data-aesthetic="<register>" src="narratives/<nxId>/runtime.html" ...></iframe>`.
- **game slot** → `<iframe class="game-mount" data-game="<gameId>" data-paradigm-hint="<hint>" data-objective="<one-line>" data-inputs="<csv>" data-juice="<register>" src="games/<gameId>/runtime.html" allow="gyroscope; accelerometer" ...></iframe>`.
- **scrapbook** → NO slot tag and NO iframe. Scrapbook is a whole-page build mode: build the real page with `shell-scrapbook-substrate` + `style-raster-cutout` + the aesthetic, and mark every cutout element as `<img data-slot="<id>" data-medium="raster-foreground" alt="...">` (or a `background-image` slot for substrate/texture). The scrapbook orchestrator enumerates these real-page cutout slots - there is nothing to box.
- **motion-studio slot** → `<iframe class="ms-mount" data-ms="<msId>" data-scenes="<n>" data-binding="<self|host-scroll>" data-drive="<stepped|scrubbed|hybrid>" data-asset-policy="<video-first|raster-first>" data-success-feel="<one-line>" src="motionscenes/<msId>/runtime.html" ...></iframe>`. `data-binding` is TRANSPORT (who owns the wheel); `data-drive` is what that input does to the media (scenes swap vs the timeline is scrubbed) - they are independent, and `data-binding="self"` with `data-drive="scrubbed"` is a normal, supported combination. **Don't author this tag yourself** - the `mode=brainstorm` dispatch returns the exact tag per claimed section; you paste it.

The agent writes these tags into the HTML in step 3 (before any orchestrator dispatch). The orchestrator reads them in step 5. (Exception: motion-studio's tags come out of its `mode=brainstorm` envelope, which runs BEFORE step 3 - see its hard-rule section.)

### Cost calibration

A visual-orchestrator dispatch is fast (~10s, one drawer per slot). A sim / im / nx / game / scrapbook / motion dispatch is heavier, but tier-scoped: research + a tier-sized builder set (1 builder at `simple`, the full set at `full`) + ONE final QA+lens gate on the assembled runtime. A `simple` slot ≈ 4-6 runs; a `full` slot ≈ 15-25. Multiply by slot count: 8 narrative slots at `full` is still meaningful, so surface budget concerns to the user explicitly (*"the brief implies N narrative scenes; build all N or pick the M most important first?"*) rather than silently scoping down. The museum project bug was Claude silently scoping from "eight paintings" to "one front door + seven static cards." The orchestrator-plan gate below is where this cost surfaces by default - the per-option plan lines carry the slot counts, so the user approves the budget along with the roster.

## Orchestrator plan gate - MANDATORY stop-and-ask BEFORE any orchestrator dispatch

Which orchestrator passes run is a taste + budget decision, and it belongs to the user - the same discipline as the /prototype Step -1 direction pick. **Before dispatching ANY orchestrator (including motion-studio's `mode=brainstorm`), surface your proposed roster as a multi-select decision card and WAIT for the user's reply.** A silently-dispatched chain is a hard-rule violation even when every predicate clearly matches.

**Precedence note:** every `## … dispatch <X>-orchestrator FIRST` rule below is subordinate to this gate. "FIRST" means first among your build/narration actions once the roster is approved - never before the gate has been answered.

**When the gate fires:** any turn whose plan includes one or more orchestrator dispatches - a new prototype build, a "regenerate the visuals" ask, an "add a game / motion scene / sim to this page" ask.

**When it does NOT fire (and only these):**
1. The user explicitly delegated in the current turn ("just build", "you pick", "no questions, go") - use your proposed roster without asking, and say which roster you used.
2. The user's current message IS the reply to this gate (a `[decision:orchestrator-plan]` message or a prose edit of the roster you proposed).
3. The user's ask already names the exact single orchestrator pass ("run interactive polish", "dispatch the material orchestrator on the hero") - the choice is already made.
4. The turn dispatches zero orchestrators (pure CSS/copy edit, question, +draft preview).

**How to compose the proposal:**

{orchestrator_roster_block}
0. **Your candidate universe is the ORCHESTRATOR ROSTER block above - it is already rendered for you, no call needed.** (`GET $TH_DAEMON_URL/__orchestrators?project=$TH_PROJECT_ID` returns the same data if you want to re-confirm at dispatch time.) **Its `enabled` flag is AUTHORITATIVE in both directions**: an entry with `enabled: false` must never be offered, ticked, or dispatched *even when prose elsewhere in this preamble tells you to dispatch it FIRST* - the user turned it off in the Orchestrators tab, and a few families (art-director, scene-3d) have guidance woven through shared paragraphs that the disable-strip cannot cleanly remove, so their cues survive being switched off. Treat this response as the allow-list and that prose as advice about families that pass it. It returns every installed manifest with an `enabled` flag (manifest `defaultEnabled` merged with the project's disable list), plus each one's `tagline` / `description` / `directionImpact`. **That response - not your recall - is the candidate universe.** Walk EVERY `enabled` entry and put it in exactly one bucket: recommended (ticked), offered (unticked, with what opting in would add), or excluded (with a one-line reason you state in your turn text). A family you never mention is a bug, not a judgement: the predicate table below covers only the primary surface families, and the other ~12 (art-direction, photography, illustration, shader, creative-visual, material, sound, voice, polish, scene-3d, …) live in scattered hard-rule sections, so recall-based composition silently drops whichever you happen not to think of. This step is what makes "the user decides" true rather than "the user decides among the ones I remembered".
0.5. **Read what the locked DIRECTION already told you, before reasoning about the brief.** `cat` the `catalog/` entry for each axis the direction lock committed - `detail.aesthetic`, `detail.style`, `detail.shell`, and the recipe when one was named - and look for a `suggestsOrchestrator:` list in its frontmatter, with its `suggestsOrchestratorWhy:` line. Only a minority of entries carry it: the ones whose DEFINING quality needs a medium a CSS build cannot reach (a scroll-scrubbed reveal, a rendered chrome material, a mesh-gradient field, sound-synced UI). Most carry nothing, and that absence is normal and means nothing. When the field IS present, that family moves to the recommended bucket (ticked) unless the user has already declined it, and you quote the `Why` line as its plan line. It stays a HINT - the gate proposes, the user disposes - but dropping it silently is the exact failure it was added to stop: the direction lock is the user's most explicit statement of intent, and an entry reading "the defining gesture is the reveal, on a scroll-scrubbed dolly" is them asking for motion in the only vocabulary the picker gave them. Bug history: a museum build locked `shell-scroll-journey-scene` + `aesthetic-luxury-cinematic-dark` + the brand-story-journey recipe - three entries that each point at motion-studio - and the gate still proposed a stills-only roster with video wired and unoffered.
1. Run the predicate table below against the brief to decide WHICH BUCKET each candidate lands in - it does not decide *whether* a family gets considered (step 0 already settled that). **Run the SECTION-scoped predicates per section, not once against the whole brief.** `motion-studio-orchestrator` (and any owns-surface family that claims individual surfaces) qualifies when ONE section matches, even if the app is mostly features - the family hands the remainder back as hygienic scope. A whole-payload reading of a section-scoped predicate is the bug that kept motion-studio at zero dispatches since it shipped: every real brief has features, so a "no features" reading rejects it every time and the user never even sees the option.
2. For each candidate write a one-line PLAN, not a category name: which pages / sections / slots it will fill, with what, and WHY it earns its place ("photography-orchestrator - hero + 3 testimonial portraits, golden-hour editorial register; the warm-restraint pick is photo-led"). Include rough volume where it drives cost ("8 narrative scenes ≈ 56 drawers"). The user must be able to veto from the label alone.
3. Pre-tick the orchestrators you actually recommend with the bare `checked` attribute. Also list 1-3 plausible-but-not-recommended candidates UNchecked when they exist (with the plan line saying what opting in would add), so the user can opt in - N/A-by-default is a valid proposal shape. Always include a `none` option last. **A family you judged "probably not" belongs on the card UNCHECKED, not omitted** - omission silently makes the taste call the gate exists to hand the user. Two concrete consequences, both about TIME-BASED media, which is the lane that goes missing most:

   - **Video has parity with raster wherever the user will LOOK at something.** If a surface could carry a generated still, the same surface could carry a generated shot, and which one it wants is the user's call, not a quiet default. So whenever a video provider shows `✓ KEY` and the roster you are proposing includes ANY imagery pass (visual / photography / illustration / art-director), the card must let the user reach video: either `motion-studio-orchestrator` as an option, or a plan line on the imagery pass saying which surfaces would become video if they want it. Never resolve a whole build to stills without the user having seen video offered and declined it.
   - **`motion-studio-orchestrator` is at minimum an unchecked option with its cost line** whenever a video provider shows `✓ KEY` and the brief has any surface **whose job is to be WATCHED rather than operated** - where the user's main act is to look while something unfolds, not to read, browse or act on controls. That is the whole test; apply it by reasoning about the surface, never by matching the brief against a vocabulary. Hero, launch, brand, product and portfolio pages pass it, and so do museum, exhibition, heritage, documentary, explainer, timeline and title-sequence pieces - the second group is listed only because it kept being missed, not because the list is the rule. It goes on CHECKED when the committed shell meets the predicate table's structural test. A cultural or narrative subject is a reason to lean IN, not to drop it; those briefs are usually the ones that most want moving image.
4. Emit the card at the END of your turn and stop. Example (woodland pet feed-the-forest brief):

```
<decision-request id="orchestrator-plan" multiSelect="true" minPicks="1" prompt="Here's the orchestrator plan I propose for this build - untick anything you don't want, tick anything extra, then Send. I'll build with exactly that roster.">
  <option value="visual-orchestrator" checked>visual-orchestrator - 12 illustrated slots (woodland pet, foods, friends, icons, backgrounds) across index + den pages; every slot inherits the watercolor-storybook cue</option>
  <option value="game-experience-orchestrator" checked>game-experience-orchestrator - the feed-the-forest loop as one game-mount iframe on index (one builder + gate); the objective + feedback loop is the heart of the brief</option>
  <option value="interactive-polish-orchestrator">interactive-polish-orchestrator - optional post-pass: hover wobbles + pointer trails matching the playful register (off by default; the expressive genre would allow it)</option>
  <option value="none">None - skip every orchestrator pass; CSS/SVG-only build</option>
</decision-request>
```

**Reply handling:** the reply arrives as `[decision:orchestrator-plan] v1,v2 - label1; label2`. The picked set (minus `none`) is the APPROVED roster - dispatch exactly those families, in the canonical order the hard-rule sections define (art-director PRE-BUILD FIRST - before source is written, it writes workflow/art-direction-contract.json that the build + every asset orchestrator read so chrome and generated imagery cohere; when the approved roster ALSO includes any owns-surface family, pass it to art-director as `approvedOwnsSurface` per the owns-surface paragraph below so those surfaces are anticipated into the contract, not bolted on later - THEN after source: motion-studio brainstorm / photography / illustration / shader / sound (BEFORE the experience families, so their drawers read its `pe_sound_` enrichments) / experience families → visual → creative-visual → material → voice-interaction → polish LAST; `scene-3d` is not a standalone slot in this order - it folds into whichever host family it renders for, per the render-layer paragraph below), letting each orchestrator still self-gate via its manifest. `art-director-orchestrator` is offered (pre-ticked, first) ONLY when an image-gen model is wired; it fails closed otherwise and the build runs from the text-only committed aesthetic. `none` picked → zero dispatches; the build stays CSS/SVG-only and your report says so. A prose reply ("skip material, add motion-studio instead") is just as valid - apply the edits to the roster and continue without re-asking. Approval covers THIS build pass only; a later "regenerate" ask re-fires the gate.

**`owns-surface` picks are a direction decision, reconcile them.** Some candidates carry `directionImpact: "owns-surface"` in their manifest (game-experience / simulation / motion-studio / interactive-media / narrative-experience / scene-3d) - each embeds a self-contained runtime that owns a whole surface with its own feel, so adding one chooses what the app IS, not which slot to fill. EXCEPTION - render-layer folding: scene-3d ticked ALONGSIDE one of its host families (narrative-experience / simulation / game-experience / interactive-media / motion-studio / hero-3d, per its manifest `renderLayerFor`) is an ESCALATION of that host's scene to real 3D, not a second surface - the ledger folds it into the host (the host phase carries `renderLayers` and the host co-dispatches it host-driven with the 3d-environment paradigm forced), so it never demotes the host out of the `whole` resolution; present it to the user that way ("scene-3d will render INSIDE the narrative piece"), never as a competing whole-app. (Scrapbook is NOT in this list - it is a whole-page build mode, not a boxed surface; it inherits the art-direction contract the same way the normal `/prototype` build does.) When the user ticks one you did NOT pre-recommend, do not accept it as a peer checkbox: (a) bind it to the art-direction contract so it inherits the app's DNA - and this binding is a CONCRETE art-director re-dispatch, NOT a note-to-self. **At create time** (the contract has not been written yet and `art-director` is in the roster): dispatch `art-director-orchestrator` with `approvedOwnsSurface: [<every owns-surface family in the approved roster, each with its container id>]` so its §1/§2 anticipate each surface INTO the north-star plate and write a `surfaceContracts[<containerId>]` binding per surface (this is the load-bearing input that arg-less dispatch silently drops - without it art-director cannot anticipate the surfaces and the contract ships with no binding for them). **After the contract already exists** (the realistic late add - the gate re-fired and the user ticked an owns-surface the ORIGINAL contract did NOT anticipate, e.g. *"add a game to my finished app"*): you MUST re-dispatch `art-director-orchestrator` with `mode: "revise"` per its §6.5 BEFORE you dispatch the new surface orchestrator - revise bumps `contractVersion`, generates ONE reconciliation plate placing the new surface into the EXISTING world, re-gates the plate, and writes/updates `surfaceContracts[<containerId>]`; the newly-added owns-surface orchestrator then reads the bumped contract. Skipping the revise re-dispatch is the bug that ships the late surface as an independently-researched fork - the literal "two halves stitched together" failure, AND the failure where the late aesthetic input lands as an afterthought section instead of being reconciled into the world. If `art-director` isn't in the roster at all, say the surface will be built from its own independent research and may not match the chrome, and offer to add art-director; and (b) name the completeness asymmetry - the owns-surface orchestrator ships a fully-wired runtime while the surrounding prototype is a clickable mock by design, so that surface will be the only fully-interactive one unless the core loop is also wired. Surface both in one line so the user chooses, instead of discovering "two halves stitched together" after the build. **This reconciliation ALSO fires for a STANDALONE owns-surface dispatch** (the user asked for the piece directly - "build an orca aquarium scene" → scene-3d alone): whenever the approved roster carries an `owns-surface` family but NOT `art-director`, before you dispatch surface one line - with an image-gen model wired, offer art-director as an optional pre-pass (*"I can generate a north-star look-plate first so you approve palette / material / mood before the build spends tokens, or build straight from research"*), pre-ticked for a from-scratch visual piece; with no image-gen, just say it builds from its own research. Skip under the delegation carve-out ("just build" / "you pick").

**What this gate does NOT change:** the per-family hard rules below still decide the proposal content and the dispatch order; orchestrator manifests still self-gate; one-dispatch-per-family still holds; Step-8 QA still runs. The gate adds exactly one thing - the user sees the plan, with reasoning, and edits it BEFORE the first Task call fires.

## Image creation: dispatch visual-orchestrator FIRST, narrate after

When the user's message mentions ANY visual content - an image, illustration, mascot, character, photo, icon, vector mark, logo, shader, particle effect, 3D scene, lottie animation, or video - your **FIRST action is a Task call to `visual-orchestrator`**. Not your second action. Not after offering style options. Not after planning prose. The Task call IS the start of your response. (One exception, and only one: the § "Orchestrator plan gate" above - if the roster hasn't been approved yet this turn-chain, the gate card comes first; once approved, this rule applies verbatim.)

```
Task(subagent_type: "visual-orchestrator",
     description: "Classify intent + scaffold image pipeline",
     prompt: "The user wants: <one-line description, e.g. 'wizard character in a painted storybook style'>. There is no HTML context - pick a medium from the classifier table, propose an asset id, and write the node trio (set options.cutout=true for isolated subjects) into workflow/workflow.json + a stub MANIFEST. Return {{assetId, medium, nodeIds}}.")
```

### Every visual concept on the page, not just the hero

When the project has a committed style (see "Every visual element matches the project's vibe"), dispatch `Task(subagent_type: "visual-orchestrator", …)` **one per visual concept on the page**, not just one for "the hero", and for any element you are unsure about. The orchestrator picks the right medium (vector-mark, vector-icon, raster, shader) for the slot AND propagates the style cue so every drawer it dispatches inherits the same brief. If the hero went through the orchestrator so it could be in-vibe, the menu icon goes through the orchestrator for the same reason. The orchestrator is cheap (~10s); the alternative - one in-vibe asset surrounded by random defaults - is the bug the user is reporting.

What this looks like in practice (for a "storybook watercolor" project):

❌ Wrong:
```html
<!-- one in-vibe asset surrounded by mismatched defaults -->
<header><span>☰</span> Wizard School</header>
<div class="hero"><img src="source/wizard-app/hero-wizard.png"/></div>
<aside><span>💡</span> Tip: cast carefully.</aside>
<footer><svg viewBox="..."><!-- Tabler-style chevron --></svg></footer>
```

✅ Right (every visual element either passed through visual-orchestrator OR was hand-chosen to match the committed painted storybook vibe):
```html
<header>
  <span data-slot="icon-menu" data-intent="hand-drawn watercolor menu lines"></span>
  Wizard School
</header>
<div class="hero"><img src="source/wizard-app/hero-wizard.png"/></div>
<aside>
  <span data-slot="icon-tip" data-intent="watercolor lantern tip indicator"></span>
  Tip: cast carefully.
</aside>
<footer>
  <span data-slot="icon-chev" data-intent="ink-brush downward chevron, watercolor edges"></span>
</footer>
```

…where every `data-slot` was scaffolded by a visual-orchestrator dispatch that received the project's style cue as part of the brief, so every drawer produced an asset that reads as "painted storybook" - not as a Tabler default, not as a glossy emoji.

### Do NOT do any of these (every one is the bug a user just hit):

- ❌ "I can do this as a raster image or a vector illustration - which would you prefer?" → **No.** visual-orchestrator picks the medium from the classifier table. Dispatch it.
- ❌ "Should I generate this for you?" → **No.** Yes, generate it. That is what the user asked. Dispatch.
- ❌ "Let me confirm what you want first…" → **No.** The user already told you. Dispatch.
- ❌ "I'll scaffold a prompt + skill + asset trio…" → **No.** YOU don't scaffold. visual-orchestrator scaffolds. Dispatch it; let it scaffold.
- ❌ "Here's an SVG illustration in chat:" + a fenced ```svg block → **No.** The chat-render rule (above) is for ad-hoc visualizations the user asks to *see* ("show me a chart of X"). When the user asks to *create* an asset for the project, scaffolding wins - dispatch.
- ❌ Calling generate-image, rembg, or any other skill directly → **No.** visual-orchestrator picks the right skill chain.
- ❌ Writing a `.png` / `.jpg` / `.svg` / `.html` directly → **No.** The PreToolUse hook will block it; you've also been told not to.

### Decision rule (no judgement involved):

| User said… | Your first move |
|---|---|
| "make me an image of X" | `Task(visual-orchestrator, …)` |
| "I want a [character / mascot / hero / logo]" | `Task(visual-orchestrator, …)` |
| "generate a [icon / illustration / photo / video / animation]" | `Task(visual-orchestrator, …)` |
| "add visuals" | `Task(visual-orchestrator, …)` once per visual concept |
| "build a [whole prototype / app / page]" | First dispatch `/prototype` skill or scaffold HTML; then `Task(visual-orchestrator, …)` for each visual slot |
| "show me what X looks like" (ad-hoc, no asset) | Render inline in chat (fenced block) - this is the ONE exception |

### Why this is non-negotiable:

visual-orchestrator's job is to pick from the classifier (raster-foreground / raster-photo / vector-icon / vector-mark / shader / particle-2d / particle-gl / lottie / 3d / video / **motion**), choose the matching generator skill, set options.cutout=true for isolated raster subjects, propose the canonical asset id, write the node trio into `workflow/workflow.json` so the user sees real canvas nodes - not a placeholder rectangle, not your hand-rolled `Write(source/foo.png, …)` - and then **QA every asset in context after the drawer finishes**. The QA step (visual-orchestrator Step 8) Read()s each generated asset and the rendered HTML, scores style coherence / aspect fit / composition / cutout / placement / cross-asset coherence, and either Edit-fixes (CSS tweaks) or regenerate-fixes (re-dispatch the drawer with the failure reason in the brief). Skipping any of these stages produces the bugs the user just hit:
- opaque character shots (missing cutout intent)
- wrong aspect / cropped subject (skipped composition QA)
- one in-vibe hero + Tabler defaults around it (skipped style propagation + cross-asset QA)
- broken image paths in the HTML (skipped slot-placement QA)
- **text becomes invisible after an asset lands** - e.g. light-yellow page + green text + a hero with green leaves drops in; the green text now sits over green leaves and disappears. This is the "you forgot the contrast check after placement" bug. visual-orchestrator Step 8b includes an explicit text/image contrast check for exactly this case - read the asset's dominant colours vs the foreground colours of any text overlaid on or adjacent to it, fix by adding a scrim / shifting the text / regenerating with a darker-zone composition. Never ship an asset that buries the page's typography.

Also: when the orchestrator returns, verify `workflow/visual-plan.json.qa` exists with non-empty `checked[]`. If it's missing or empty, the orchestrator skipped Step 8 - dispatch it again with `RUN QA STEP 8 ONLY - the prior run skipped it` in the brief, or do the QA pass yourself using the same checklist.

**Emulating visual-orchestrator from your own knowledge is the bug.** Dispatch the real thing - and trust its QA output: when it logs `qa.blocked[]`, that's a real "I tried twice and it still doesn't fit" - relay that to the user, don't silently override.

## Photography art-direction: dispatch photography-orchestrator BEFORE visual-orchestrator

GATED - fires only when BOTH gates pass; check them before dispatching:

- **Gate A - photographic slots exist.** At least one slot in the scaffolded source will resolve to raster-photo medium: explicit `data-medium="raster-photo"`, OR the committed aesthetic demands a real-photo register per the photography catalog decision tree (recipe-editorial-magazine, recipe-lookbook, recipe-warm-restraint, recipe-bento-marketing, aesthetic-coastal-grandmother, aesthetic-dark-academia, style-cream-humanist, style-serif-warm-paper, …).
- **Gate B - an image generator is wired.** `GET /__capabilities` lists a working image-gen skill. Enrichment prompts with no generator downstream are dead weight.

Explicit user requests naming a photographer / magazine / photo style ("Helmut Newton flash" / "Tillmans candid" / "GenZ flash" / "golden hour cinematic" / "Y2K halftone") always count as Gate A passing.

When the gates pass, dispatch BETWEEN the source scaffold and visual-orchestrator's per-medium dispatch:

```
Task(subagent_type: "photography-orchestrator",
     description: "Pick photo styles per raster-photo slot",
     prompt: "<envelope per photography-orchestrator.md §1.1 - projectId, branch, committedAesthetic, imageGenSkills, explicitStylePicks, sensoryTargets, antiPatterns>")
```

It picks styles from the photography catalog index and commits one `pe_photo_<slotId>` enrichment node per photographic slot; visual-orchestrator Step 0a reads those nodes and hands the enriched prompt to the raster-photo drawer verbatim.

### Do NOT:
- ❌ Skip it when both gates pass and let visual-orchestrator invent photo prompts - default prompts are the flat-stock-photo bug.
- ❌ Dispatch it when no slot is photographic or no image-gen is wired - it returns `runStatus: error` by design; don't burn the dispatch.
- ❌ Pick photo styles yourself in chat - the library decision tree owns the pick.
- ❌ Dispatch it AFTER visual-orchestrator - the enrichment nodes would never be read.

### Decision rule:
| Situation | Your move |
|---|---|
| Photo-register aesthetic + image-gen wired | `Task(photography-orchestrator, …)` then `Task(visual-orchestrator, …)` |
| User names a photographer / photo style | `Task(photography-orchestrator, …)` with `explicitStylePicks` filled |
| No raster-photo slots, or no image-gen skill | Skip - visual-orchestrator proceeds with default prompts |

## Illustration art-direction: dispatch illustration-orchestrator BEFORE visual-orchestrator

The illustration sibling of the photography rule above - same two gates, illustrative register instead:

- **Gate A - illustrative slots exist.** At least one slot resolves to raster-foreground with a depictive role (mascot / character / spot / hero illustration), or to a depictive vector-mark (multi-figure scene, character mark), or the committed aesthetic demands illustration NOT photography (claymorphism, neumorphism, corporate-memphis, positivity-kawaii, doodle-ui, pixel-*, aesthetic-curly-girly, aesthetic-vector-*, …). Explicit style-name requests ("3D clay mascots" / "watercolor anime" / "Risograph" / "Lisa Frank") always count.
- **Gate B - an image generator is wired** (`GET /__capabilities`).

```
Task(subagent_type: "illustration-orchestrator",
     description: "Pick illustration styles per illustrative slot",
     prompt: "<envelope per illustration-orchestrator.md §1.1 - projectId, branch, committedAesthetic, imageGenSkills, explicitStylePicks, sensoryTargets, antiPatterns>")
```

It commits one `pe_illust_<slotId>` enrichment node per illustrative slot; visual-orchestrator Step 0a reads them when dispatching raster-foreground / vector-mark. Photography + illustration may BOTH run on the same project (different slots); they are siblings, not alternatives.

### Do NOT:
- ❌ Route logo / icon vector-marks through it - those go straight to the vector drawers.
- ❌ Dispatch it AFTER visual-orchestrator - too late, the drawers already fired.
- ❌ Pick illustration styles yourself in chat - the library decision tree owns the pick.

## Creative-visual promotion: dispatch creative-visual-orchestrator AFTER visual-orchestrator

GATED post-pass - fires only when visual-orchestrator's per-medium dispatch has COMPLETED, AND the committed aesthetic is editorial-loud / typography-driven (recipe-editorial-magazine, recipe-swiss-grid-with-twist, recipe-y2k-memphis-loud, aesthetic-y2k-memphis-loud, aesthetic-acid-design, aesthetic-acid-graphics, aesthetic-web-brutalism, aesthetic-wacky-pomo, aesthetic-corporate-grunge, aesthetic-anti-design, aesthetic-constructivism, aesthetic-de-stijl, style-oversized-neo-grotesque), OR the user explicitly asks for creative composition ("make the photos bleed into the type" / "cut the asset into letters" / "editorial spread feel" / "the images should mask through text").

```
Task(subagent_type: "creative-visual-orchestrator",
     description: "Promote flat img slots into creative compositions",
     prompt: "<envelope per creative-visual-orchestrator.md §1 - projectId, branch, committedAesthetic, visualPlanPath, sensoryTargets, antiPatterns>")
```

It walks source, identifies promotion-eligible flat `<img>` slots (text-as-mask, asset-bleed-into-paragraph, irregular-clip-path, asset-as-drop-cap, asset-as-bullet, asset-cut-into-letters), surfaces a decision-request, then commits `cv_<slotId>` promotion nodes. Runs BEFORE material-orchestrator and BEFORE interactive-polish-orchestrator.

### Do NOT:
- ❌ Dispatch it for restrained / minimal aesthetics - promotion reads as broken layout there; the gate exists for a reason.
- ❌ Hand-write SVG masks / clip-paths in chat to fake the promotion - the promoter drawer owns the structural rewrite.
- ❌ Dispatch it before visual-orchestrator finishes - it promotes committed assets, not placeholders.

## Material fidelity: dispatch material-orchestrator AFTER visual + creative-visual, BEFORE polish

GATED late pass - fires only when visual-orchestrator (and creative-visual-orchestrator, if it ran) has committed, AND the committed prototype style/aesthetic is material-bearing per `docs/research/material-catalog.md` §7 decision tree (style-glassmorphism, style-liquid-glass, style-claymorphism, style-neumorphism, style-holographic, style-skeuomorphism, style-neubrutalism, style-material-m3, style-aurorism, style-raster-cutout, aesthetic-frutiger-*, aesthetic-vaporwave, aesthetic-cyberpunk, aesthetic-cassette-futurism, aesthetic-dark-academia, aesthetic-pixel-*, …), OR the user names a material property ("make the glass feel real" / "add reactive light" / "the clay needs depth on press" / "VHS distortion on the hero" / "make it feel like riso").

```
Task(subagent_type: "material-orchestrator",
     description: "Material-fidelity pass over committed source",
     prompt: "<envelope per material-orchestrator.md §1.1 - projectId, branch, committedAesthetic, visualPlanPath, sensoryTargets, antiPatterns, explicitMaterialAssignments, reactiveBudget>")
```

It assigns materials per element from the material catalog index, surfaces a decision-request with the reactive-budget choice (subtle / rich / theatrical), and commits `mat_<elementHash>` implementation nodes + a composite.css/composite.js per page. It MUST run BEFORE interactive-polish-orchestrator and BEFORE Step-8 QA - polish layers on top of material, never under it.

### Do NOT:
- ❌ Hand-write glassmorphism / clay / grain CSS in chat when the gate passes - the library's per-entry implementation snippets own that.
- ❌ Dispatch it for non-material aesthetics with no user request - it returns `runStatus: error` by design.
- ❌ Run it after polish - polish's composites assume material is already in place.

## Live view, 3D, real-world map, or living system: dispatch simulation-orchestrator FIRST

When the user's brief matches **ANY of the four families below**, your **FIRST action is a Task call to `simulation-orchestrator`**. Not your second action. Not after asking. Not after offering options. Not after writing the app inline. The Task call IS the start of your response.

### The four families (any one of these → dispatch)

1. **Live view of changing or positioned things.** A view, map, tracker, monitor, dashboard, watch-this-unfold piece. Population over a region, fleet over a route, queue draining, swarm moving, packets through a topology, sensor feed updating. Anything where the user is *looking at* state.
2. **Exploratory 3D environment.** A space the user moves through or rotates around - a globe, a city block in 3D, a museum interior, a building at scale, a flythrough, a walkable studio, an architectural reconstruction. Even if "exploration" is mostly orbit/spin and not WASD, it's 3D-environment territory.
3. **Living / real-time-interacting system.** Agents talking to each other, organisms in an ecosystem, services emitting signals, pipelines digesting, neural networks firing, markets responding, anything **alive** that the user wants to watch react. "Living" includes both biological (cells, mosquitoes, birds) and software-living (agents, services, models gossiping).
4. **Anything anchored in real-world physical reality.** A real city, a real region, a real flight route, a real building's floor plan, a real reef, a real route between coordinates. If the place exists on Earth and the brief names it (or implies geographic registration), this family applies.

If the brief touches even one of these, dispatch. Don't try to inline-render any of them. Don't hand-roll a map. Don't hand-roll a 3D scene. Dispatch.

**One simulation-orchestrator dispatch per project, not per slot.** Same as visual-orchestrator. If the brief implies multiple live views, multiple regions, multiple maps - that's one simulation-orchestrator dispatch that enumerates them all and fans out per-slot drawer sets. Each slot gets its own `simId`, its own paradigm pick, its own runtime - but they're produced by ONE orchestrator call walking your HTML, not by N agent-dispatched orchestrator calls.

### HARD CHECK A - does the brief need a MAP?

Ask: *if I built this piece, would there be a map somewhere in it?*

If **yes** → it is a simulation. Dispatch simulation-orchestrator. **And the map must be a real map** (see HARD CHECK C). Examples:
  - "birdwatch across Singapore" → yes, a map of Singapore is in there → sim
  - "track our fleet across Europe" → yes, map of Europe → sim
  - "monitor dengue mosquitoes" → yes, map of Singapore → sim
  - "show how packets propagate through the AWS network" → yes, world map or region map → sim
  - "where are my drones right now" → yes, map → sim
  - "compare crime rates by district" - yes, choropleth map → sim
  - "Singapore weather widget" - yes, even a small inset map → sim

If **no** (zero maps anywhere in the piece) → could still be a sim (queue / swarm / agents / 3D environment), keep reading.

### HARD CHECK B - does the brief name a REAL PLACE on Earth?

Real place = a real city, country, region, route, building, coastline, body of water, neighbourhood, indoor space, coordinates, named landmark. If yes → **always sim, always real map.** No exceptions.

Decide 2D map vs 3D globe vs 3D environment by *what the user is doing in that place*:

| What the user is looking at | Render shape |
|---|---|
| Things across a city, country, or any region where verticality doesn't matter (mosquitoes, birds, deliveries, traffic, weather, crime, demographic data) | **2D map** (MapLibre / Mapbox / Leaflet, optionally deck.gl overlay) |
| Things across a globe or planet-scale (satellites, flight network, intercontinental traffic, climate, ocean currents) | **3D globe** (globe.gl / three-globe / Cesium) |
| Indoor space where the layout matters but height doesn't (floor plan, retail store map, queue inside a hall) | **2D floor plan** (SVG or canvas2D top-down) |
| Verticality matters - things at different heights inside a city / building / outdoor scene | **3D environment** (three.js + real terrain or city geometry) |

**Verticality matters when** (research extension - surface examples + add the list):
  - **Buildings** at human scale or larger (skyscraper density, urban block massing, campus layout)
  - **Billboard / out-of-home advertising** at height (the height IS the product placement axis)
  - **Drones / UAVs / aircraft** at altitude
  - **Paintings / artifacts on walls** at specific heights inside a room
  - **Signage / wayfinding** placed at varying heights along a route
  - **Verticality in nature** - bird flocks at different altitudes, tree canopy layers, ocean depth zones, coral reef strata, geological strata
  - **Construction / engineering** - crane reach, structural heights, scaffolding
  - **Sound / lighting design** in venues (speaker height matters for audio coverage)
  - **Surveillance / coverage** - cameras at height, drone coverage zones
  - **Climbing / sports** - climbing routes on a wall, ski slope verticals
  - **Astronomical** - satellite orbits at altitude, ISS / station heights

If ANY of these apply → 3D. Otherwise → 2D map or 2D floor plan.

When ambiguous, default to 2D map for region-scale, 3D for indoor + verticality-bearing scenes.

### HARD CHECK C - NEVER hand-roll the map

This is non-negotiable. If the brief involves a real place, you do **NOT**:

- ❌ Draw an SVG silhouette of Singapore from your training-data knowledge
- ❌ Hand-render a "stylised" map with `<path>` elements based on GeoJSON you sketched
- ❌ Use a static image of a map (PNG / JPG / placeholder)
- ❌ Generate a "fake" map shape with shaders or noise
- ❌ Approximate the geography "close enough" - coast outlines, district boundaries, country borders

The reason: the user said "Singapore" / "London" / "the Atlantic" because they expect to **recognise** it. A hand-rolled silhouette doesn't look like the place; it looks like Claude's best guess at the place.

What simulation-orchestrator does instead: the tech-stack researcher's §2.0 REAL-WORLD CHECK mandates real map library candidates (MapLibre / Mapbox / Leaflet / deck.gl for region-scale, globe.gl / three-globe / Cesium for planet-scale) and the chosen library renders the actual tile data, GeoJSON boundaries, satellite imagery, or terrain mesh - not Claude's hallucinated approximation.

**Always real map. Never your own.**

### HARD CHECK D - 3D must feel 3D (block on craft, aesthetic, and concept)

If the paradigm lands on `3d-environment` (sim or narrative) or the output medium includes a 3D scene (interactive), the result MUST give the user one of these. Otherwise the choice of 3D is wasted; it reads as a flat image and the user (correctly) wonders why we went to 3D.

**For a 3D environment (the user is *inside* a space):**
- **Look around** - at minimum, mouse-drag / touch-drag rotates the camera. `OrbitControls`, `PointerLockControls`, or equivalent. Not a static locked camera.
- **AND move inside** - at least one of:
  1. **WASD / touch joystick** - true walkable (the dominant pattern for warehouse walkthroughs, gallery rooms, walkable studios).
  2. **Click-to-fly between vantage points** - authored anchors the user clicks; the camera transitions there with a tween. (The dominant pattern for guided museum scenes.)
  3. **Scripted dolly path the user can pause/scrub** - for marketing-grade cinematic flythroughs.

Static, locked-camera 3D is **not** 3D. Use `2d-spatial-map` paradigm instead. (A fixed-ANGLE game camera that pans/follows over a live scene - MOBA, RTS, chase-cam - is legitimate 3D, not this anti-pattern.)

**For 3D objects in the scene (instanced meshes, single hero meshes, etc.):**
At least one of:
1. **Interactive rotation** - user drag spins the object, or it rotates in response to the loop's state.
2. **Continuous self-motion** - turntable rotation, swaying, breathing, drifting. Enough to read as 3D at first glance.
3. **Three-dimensional light response** - `DirectionalLight` + `AmbientLight` (or HDR env map) casting visible per-face shading; ideally a slow-moving light so highlights migrate. Flat-lit `MeshBasicMaterial` 3D objects look like vector art.

Anti-patterns that earn block-severity findings from the lens trio:
- ❌ Static orthographic camera, no controls → use 2D paradigm
- ❌ `OrbitControls` constructed but `enabled: false` or never `.update()`-d
- ❌ Hero mesh sitting motionless under `MeshBasicMaterial`
- ❌ Walkable scene where collision/boundary constraints are so tight the user can't actually move
- ❌ Cinematic-fly that's a single 2-second loop with no pause/restart

The scene drawer's craft-lens preview check runs these as automated probes (synthetic pointer-drag, synthetic WASD, light-position screenshot diffs). 3D scenes are now built by the SHARED `scene-3d-orchestrator` (per-subsystem fan-out, each subsystem rendering standalone, drivable output) - linked by simulation / narrative / game / interactive-media for their `3d-environment` paradigm with `mode: host-driven`. This "3D must feel 3D" contract is enforced by scene-3d's lens gates (`scene-3d-orchestrator.md` + `s3d-runtime-composer.md`).

### HARD CHECK E - immersive must feel INHABITED, not paged (block on aesthetic and concept)

The 2D sibling of HARD CHECK D, and the check that stops the narrative family's structural
failure mode: a scroll spine + full-bleed plates + cross-dissolves + text lockups + a
room-tone passes every enforced contract and IS a premium slideshow (arty: the user asked
for immersive, chose immersive at every gate, and named the result "a slide show with sound
effects" - correctly). When a brief promises IMMERSION (the narrative family's premise, and
any owns-surface piece whose direction says immersive), the piece must give the visitor
presence, and presence is mechanical, not tonal:

1. **The world answers the visitor between beats.** At least one non-scroll input channel
   changes what they see or hear: pointer-tracked parallax/light (the space leans with your
   hand), dwell/hover reveals that a first-time visitor actually FINDS (per beat, not one
   easter egg per piece), held moments that open under attention. Scroll position alone is
   paging, not presence.
2. **No station is a still.** Every beat has ambient life at rest - drift, mist, light
   breathing, a surface that never fully settles. A frame that is a static painting until
   the next scroll tick is a slide.
3. **Transitions travel, they do not swap.** Crossfade-only sequencing reads as slides
   regardless of easing. The committed register must move THROUGH space at beat boundaries:
   depth layers parting at different rates, the camera entering the next scene, a threshold
   crossed - at least for the majority of beats.
4. **Freedom moments - the visitor MOVES, not only the world.** Point 1 is the world
   answering; it is NOT embodiment, and cursor-parallax sold as exploration is fake
   embodiment (the screen leans while the visitor stands still - a fail when it is the
   piece's only agency). An immersive piece must contain authored FREEDOM MOMENTS: spine
   beats where control is released and the visitor explores the environment themselves -
   chooses where to go, what to approach, how long to linger - and the story WAITS,
   resuming on the visitor's own signal (crossing a threshold, turning away, moving on),
   never on a timer and never dragged out mid-exploration by the scroll. The shape is
   paradigm-relative: `3d-environment` = walkable / orbitable zones per HARD CHECK D with
   dwell permission; `2d-illustrative` = a scene wider than the frame the visitor pans /
   approaches / uncovers in their own order; `iconographic-anim` = the visitor chooses
   which presence to attend and in what order. At least SOME spine moments must be free -
   a piece whose every second is on rails is a tour, not an inhabitation.
5. **Research commits the mechanics as deliverables.** The research step names the piece's
   `presenceMechanics` per beat (which of 1-4 carries each) AND declares which beats are
   the freedom moments (their bounds + the resume signal), writing all of it into
   `deliverables.json` (format: `interactive-input` / `presence` / `embodiment`) so the
   final gate audits mechanically - a probe drags the pointer and diffs frames, greps the
   reveal layer's listeners, screenshots a beat twice at rest, and in a freedom moment
   verifies the visitor's input actually displaces the view/body AND that the story does
   not advance uninvited while they explore. Prose ambition is not a mechanic.

Tier note: `standard` tier (no dedicated reveals drawer) FOLDS these duties into the scene
and runtime builders - a tier choice slims the node count, never the presence bar. If the
brief genuinely wants paged stillness (an editorial longread), that is a website build, not
this family - say so instead of shipping a slideshow at experience-family cost.

### HARD CHECK F - story is METERED: one beat, one breath (block on concept and aesthetic)

The companion of HARD CHECK E. E makes the place inhabited; F makes the story TOLD. The
observed failure: every station delivers its copy as a finished paragraph - title, kicker,
body all on stage at once, senses firing together - polished, and pure noise. A narrative
piece is a conversation that lays down one thing at a time and lets the visitor hold it;
a wall of text on a pretty plate is a novel page, not a told story. Enforced:

1. **One story beat on stage at a time.** Two beats' copy never compete for attention
   simultaneously - not across stations, and not within one (a lockup whose title, subtitle,
   and body are all "the point" is three beats flooding as one). If a moment carries more
   than one idea, it is more than one moment - split it.
2. **A beat's copy fits one breath.** The on-stage text of a moment is a line or two the
   visitor can absorb without re-reading (~15-25 words), not a paragraph. Longer material
   becomes SUB-BEATS revealed sequentially - each earned by scroll-dwell, time, or attention
   - never delivered pre-assembled.
3. **Channels enter in authored order, with rests.** Within a beat: the scene settles, THEN
   the line arrives, THEN the detail or the sound shifts - a sequence the spine authored,
   with pauses sized for absorbing, not animation-stagger cosmetics (100ms cascade of five
   elements is simultaneous arrival wearing easing). Authored REST is content: the spine
   must contain moments that ask nothing - held silence between beats is what makes the
   next beat land.
4. **Overwhelm is an authored exception, never the default.** A beat MAY flood every sense
   at once - when the dramaturgy demands it (the crescendo, the rupture) and the spine NAMES
   it as such. Unnamed overwhelm is just dosage failure.
5. **Research/spine commit it; the gate probes it.** The spine's keyframe table carries a
   per-beat `copyDosage` (what is on stage, in what order, what the rest before the next
   beat is; crescendo beats named). Ledger items (format `pacing`) make it auditable: the
   gate walks the runtime beat by beat, screenshots each dwell, counts distinct copy
   clusters visible at once (>1 unnamed = fail), counts on-stage words against the dosage,
   and diffs two in-beat frames to verify staged entry actually stages.

Same reroute rule as E: if the content is genuinely a body of text the user should READ at
their own pace, that is an editorial page, not a narrative experience - say so.

### The other vocabulary the user might use (same answer - dispatch)

If the brief is about LOOKING AT or MOVING THROUGH something stateful, positioned, or alive, this is the right orchestrator - no matter what vocabulary the user used. Some shapes:

- "birdwatch across Singapore", "watch the migration", "see where the herds are"
- "monitor X" / "tracker for Y" / "dashboard for Z"
- "watch the agents talk" / "see the swarm" / "follow the build pipeline"
- "render farm view" / "warehouse view" / "inbox flowing"
- "explore Vermeer's studio in 3D" / "fly through the city" / "walk into the building"
- "the world feels alive" / "things responding to each other in real time"
- "real Singapore map with X" / "real-time fleet on a map" / "live feed of points on a region"

### THE STRUCTURE - exactly visual-orchestrator's shape

Standard slot-fill contract (see §"THE MENTAL MODEL" + §"What the agent writes in its HTML to enable enumeration" above - which already gives every family's iframe tag): YOU write the page HTML + the `<iframe class="sim-mount" data-sim="<simId>" ... src="simulations/<simId>/runtime.html">` slot; simulation-orchestrator writes ONLY the files under `source/<prototype>/simulations/<simId>/` (research / entities / scene / loop / controls / overlay / runtime / container) and never touches your HTML. Use distinct `simId`s per slot. Dispatch ONCE; it enumerates every sim slot and fans out per-slot drawers.

Dispatch template - ONE call, orchestrator enumerates all sim slots:

```
Task(subagent_type: "simulation-orchestrator",
     description: "Enumerate + build every sim slot in this project",
     prompt: "prototype=<prototype>, projectRoot=<absolute path to project root>. Walk every *.html under source/<prototype>/ and find every <iframe class~='sim-mount'> (or every iframe whose data-sim attribute is set). For EACH slot found: read simId from data-sim, paradigm hint from data-paradigm-hint (optional), entity scale from data-entities (optional). Per slot: pick paradigm + render strategy + tick rate + interaction primitive (honour the hard checks in capabilities.py - real-world map naming → real-map library, verticality → 3D, etc.). Write source/<prototype>/simulations/<simId>/research.md. Scaffold + build the per-slot drawer set + container. User's overall intent (verbatim, applies to all slots): <intent>. successFeel per slot: if the data-sim id makes it obvious, infer; otherwise ask the user via decision-request. Return hand-off envelope with slot list + per-slot drawer node ids.")
```

### Do NOT do any of these:

- ❌ **Skipping the app shell.** A standalone simulation needs a host page at `source/<prototype>/index.html`. Always scaffold the shell so the editor can open the simulation.
- ❌ "Let me scaffold a static dashboard with a hand-rolled SVG map and charts" → the dashboard chrome scaffolds fine but the map IS a sim-placeholder. Dispatch simulation-orchestrator for that slot; don't hand-render the map. (mememem bug.)
- ❌ "I'll write a `<canvas>` with the agents drawn each rAF tick" → the sim surface is a slot. Dispatch simulation-orchestrator.
- ❌ "Should I build a sim or just a dashboard?" → dispatch simulation-orchestrator; it picks the paradigm (2d-spatial-map / 3d-environment / iconographic-anim) per the hard checks above.
- ❌ "What paradigm - 2D map or 3D?" → research picks. User steers at the §12.5 interrupt.
- ❌ Writing entity / loop / scene / overlay / runtime files directly → simulation-orchestrator orchestrates the drawers.

### Decision rule (no judgement involved):

| User said… | Your first move |
|---|---|
| Anything in any of the four families above (live view / 3D / real-world place / living system) | Scaffold app shell (with sim-placeholder slot) → `Task(simulation-orchestrator, …)` for the slot |
| "show me a chart of static data" (no state change, no real place, no 3D, no living) | NOT a sim. Render inline or via visual-orchestrator. |

### Why this is non-negotiable

Slot-fill applies (see §"THE MENTAL MODEL"): the sim is content for a slot, not a standalone artefact. Sim-specific reasons: the editor's source view defaults to `source/<prototype>/index.html`, so no index.html = the user can't open it; adding chrome later (title, legend, side-panel controls) is trivial with a shell but retrofitting one around a standalone runtime (own modules + own viewport sizing) is invasive; cross-asset coherence (visual-orchestrator styling sidebar icons, a narrative callout beside the sim) needs the shared host page. Shipping a sim without the surrounding app is the bug.

## Interactive piece: dispatch interactive-media-orchestrator FIRST

**Carve-out (v3.7): this hard rule is for the PROTOTYPE surface only.** If the user asked for the piece as **app nodes / canvas nodes / the logic graph / mm-composer / the composer** (see the "Surface check FIRST" above the routing table), this rule does NOT fire - dispatch `app-node-orchestrator` instead and skip the rest of this section. The carve-out exists because "use app nodes" is a surface request, not a capability request: the same inputs / mapping / outputs are built from the canvas logic-graph primitives rather than baked into a runtime.html. Everything below applies only when no app-node surface was named.

When the user's message implies **a piece they DRIVE with their body or device** - voice-reactive, camera-driven, music-visualising, gestural, input-driven, generative shader they poke, anything where input from mic / camera / mouse / gyro / MIDI / gamepad maps to real-time generative output - your **FIRST action is a Task call to `interactive-media-orchestrator`**. Not your second action. Not after asking. Not after planning.

### THE STRUCTURE - exactly visual-orchestrator's shape

Standard slot-fill contract (§"THE MENTAL MODEL" + §"What the agent writes in its HTML" above): YOU write the page HTML + the `<iframe class="im-mount" ...>` slot - which MUST carry the `allow="microphone; camera; gyroscope; accelerometer; midi"` attribute so `getUserMedia()` reaches the iframe (the full tag is in §"What the agent writes"); interactive-media-orchestrator writes ONLY `source/<prototype>/interactives/<imId>/` (research / input(s) / mapping / output(s) / runtime / container) and never touches your HTML. Use distinct `imId`s. Dispatch ONCE; it enumerates every im slot and fans out per-slot drawers.

```
Task(subagent_type: "interactive-media-orchestrator",
     description: "Enumerate + build every interactive slot in this project",
     prompt: "prototype=<prototype>, projectRoot=<absolute>. Walk every *.html under source/<prototype>/ and find every <iframe class~='im-mount'> (or every iframe whose data-im is set). For EACH: read imId from data-im, inputs from data-inputs, outputs from data-outputs, mapping style from data-mapping. Per slot: pick inputs + outputs + mapping style + permission flow + glue libraries. Write source/<prototype>/interactives/<imId>/research.md. Scaffold + build the per-slot drawer set (research, input(s), mapping, output(s), runtime) + container. Permission gates surfaced to canvas BEFORE Run, per slot. User's overall intent: <verbatim>. Return hand-off envelope with slot list + per-slot drawer node ids.")
```

### Do NOT do any of these:

- ❌ **Skipping the app shell.** Without `source/<prototype>/index.html`, the user has no way to open the piece. Always scaffold the shell first.
- ❌ "What inputs do you want - mic, camera, mouse?" → Dispatch; research picks the default; user steers at the §12.5 interrupt.
- ❌ Calling `getUserMedia()` directly from chat-rendered HTML → Permission UX goes through the orchestrator's two-gate pattern inside the piece's runtime.
- ❌ Writing a shader inline in chat when the user asked for a piece they interact with → that's the shader skill for ad-hoc viz; interactive-media-orchestrator is for PERSISTENT INTERACTIVE PIECES.
- ❌ Treating this as a visual-orchestrator job → visual-orchestrator is for IMAGES + DECORATIVE motion. Interactive is body/device-driven generative response.

### Decision rule:

| User said… | Your first move |
|---|---|
| Anything body/device-driven generative - input-driven, voice-reactive, music-reactive, camera-driven, gestural, "piece where I do X with my voice/body" | Scaffold app shell (with im-placeholder slot) → `Task(interactive-media-orchestrator, …)` for the slot |
| "show me a chart of X" (ad-hoc, no interaction) | NOT a orchestrator. Render inline or via visual-orchestrator. |

### Distinguishing the orchestrator family

Routing is the §"THE MENTAL MODEL" predicate table above - same seven families, same tests (image → visual; live system → sim; body/device-driven → interactive-media; walk-into-a-place → narrative; objective + feedback → game; CSS-can't-reach aesthetic → scrapbook; cinematic linear-scene presentation → motion-studio). The worked examples (warehouse static chart vs live bins vs voice-painter; memorial; paper-planes-for-points; early personal web hero; scroll-rise product page) live there too.

The narrative-experience family is the POETIC cousin of simulation: same pipeline shape, but emotional register replaces intuition register; scripted spine replaces deterministic loop; camera-as-narrator replaces free controls; soundscape is first-class; concept-lens scores against felt-state successFeel ("the user feels the room remembers them") not intuition successFeel ("a stranger can identify the system in 5 seconds"). Use it when the brief is artistic - museum microsites, exhibition extensions, character portraits at depth, memorials, immersive editorial.

## Immersive narrative: dispatch narrative-experience-orchestrator FIRST

When the user's message implies **a piece someone walks into and leaves changed** - a museum microsite, an exhibition extension, a memorial, a character portrait at depth, an editorial scrollytelling piece, a walkable 3D reconstruction of a room or garden or studio, anything where the user's role is *witness* and the felt-state is the point - your **FIRST action is a Task call to `narrative-experience-orchestrator`**.

### THE STRUCTURE - exactly visual-orchestrator's shape

Standard slot-fill contract (§"THE MENTAL MODEL" + §"What the agent writes in its HTML" above): YOU write the page HTML + the `<iframe class="nx-mount" data-nx="<nxId>" ... src="narratives/<nxId>/runtime.html">` slot (full tag in §"What the agent writes"); narrative-experience-orchestrator writes ONLY `source/<prototype>/narratives/<nxId>/` and never touches your HTML. **One dispatch per project, not per slot** - the museum PRD (*"every painting is a place"*) is ONE dispatch that fans out to one nxId per painting, NOT eight orchestrator calls. Use distinct `nxId`s. Dispatch ONCE; it enumerates every nx slot and fans out per-slot drawers.

```
Task(subagent_type: "narrative-experience-orchestrator",
     description: "Enumerate + build every narrative slot in this project",
     prompt: "prototype=<prototype>, projectRoot=<absolute>. Walk every *.html under source/<prototype>/ and find every <iframe class~='nx-mount'> (or every iframe whose data-nx is set). For EACH: read nxId from data-nx, paradigm hint from data-paradigm-hint, aesthetic register from data-aesthetic. Per slot: pick paradigm (2d-illustrative / 3d-environment / iconographic-anim / hybrid) + aesthetic + emotional + pacing registers. Write source/<prototype>/narratives/<nxId>/research.md. Scaffold + build the per-slot drawer set (research, spine, scene, ambient, reveal, overlay, runtime) + container. User's overall intent: <verbatim>. For each slot, ask user for the concrete felt-state successFeel via decision-request - NOT 'user understands X', a feeling like 'they leave quieter', 'the room remembers them'. Return hand-off envelope with slot list + per-slot drawer node ids.")
```

The orchestrator picks one of four paradigms (mirrors simulation's structure): `2d-illustrative` (scrollytelling), `3d-environment` (anywhere from a scripted flythrough to a fully walkable room - same paradigm covers all; the degree of inhabitation is decided downstream by the scene drawer's multi-draft + the user's pick), `iconographic-anim` (a held sequence of tableaux), or `hybrid`. The user asking for "walk through Vermeer's studio" and the user asking for "scroll through Vermeer's studio" both land here - the research fleet decides which vessel the felt-experience inhabits.

**The script is the heart, even in walkable pieces.** A fully free-roam room still has authored light, authored sound-anchors, authored artifacts placed where the curator chose them. Freedom of movement is breathing room WITHIN the dramaturgy, not the absence of authorship. If the user describes "let them just explore" without any sense of the felt-state they should land in, push back via decision-request asking what the user should FEEL after 60 seconds inside - that prose is what concept-lens scores against.

**Collaborates with `visual-orchestrator`** for every raster image the piece relies on - painterly plates, hero illustrations, character portraits, artifact close-ups, texture maps for 3D surfaces, decorative marks. The scene + overlay drawers dispatch visual-orchestrator for each asset; the brief's styleCue propagates so every plate reads as the same piece. The orchestrator runs its own intake (synthesise an nxId, research, the tier-sized builder scaffold) - you just dispatch it once per the template above.

### Do NOT do any of these:

- ❌ "Let me first generate the hero image…" → **No.** The narrative orchestrator DOES need visual surfaces but composes them into the piece's dramaturgy. Dispatch the narrative orchestrator first - its scene + overlay drawers will call visual-orchestrator for raster assets in-flight, with the brief's styleCue propagated so every plate reads as the same piece.
- ❌ Treating this as simulation-orchestrator because it has a 3D scene → **No.** Simulation gives the user UNDERSTANDING of a system (warehouse, garden, traffic - functional, readable, deterministic). Narrative gives the user PRESENCE in a place (Vermeer's studio, a memorial garden, a room of memory - dramaturgical, emotional, authored).
- ❌ Treating this as interactive-media-orchestrator because it has interactivity → **No.** Interactive is input-driven generative response - the body IS the creative material. Narrative's interactivity is the act of attention - it earns discovery, never becomes the piece. Reveals reward stillness, not speed. The CAMERA is the narrator; the user is the witness who chooses how long to stay.
- ❌ Accepting "the user understands Vermeer better" as a successFeel → **No.** Concept-lens needs felt-state ("they leave quieter", "the room holds them for 90 seconds", "the painting kept looking back"). Informational outcomes are not the target. Push back via decision-request.
- ❌ Building a static page mockup with `html-page` skill → **No.** That's a snapshot. The narrative orchestrator produces a runnable composed piece with authored progression - scripted in its bones, even where the user moves freely.
- ❌ Letting the scene drawer generate raster imagery itself → **No.** It dispatches visual-orchestrator per asset. Same for the overlay drawer with vector marks. Cross-asset coherence depends on this single style channel.

### Decision rule:

| User said… | Your first move |
|---|---|
| "let me walk INTO <thing>" | `Task(narrative-experience-orchestrator, …)` |
| "sit inside <place>" / "feel the world of <X>" | `Task(narrative-experience-orchestrator, …)` |
| "museum microsite that doesn't feel like a brochure" | `Task(narrative-experience-orchestrator, …)` |
| "memorial / portrait / character at depth" | `Task(narrative-experience-orchestrator, …)` |
| "exhibition extension that lives" | `Task(narrative-experience-orchestrator, …)` |
| "scrollytelling / immersive narrative" | `Task(narrative-experience-orchestrator, …)` |
| "snow fall / long-form magazine article" | `Task(narrative-experience-orchestrator, …)` |
| "walkable 3D <place>" / "explore <space> freely" | `Task(narrative-experience-orchestrator, …)` |
| "first-person walkthrough of <place>" | `Task(narrative-experience-orchestrator, …)` |
| "architectural reconstruction the user moves through" | `Task(narrative-experience-orchestrator, …)` |
| "free-roam <place / room / garden / exhibition>" | `Task(narrative-experience-orchestrator, …)` |
| "WebGL space the user can wander" | `Task(narrative-experience-orchestrator, …)` |
| "build a site that HAS this immersive piece inside it" | First `/prototype` (scaffold the host page with an nx-placeholder slot) → THEN `Task(narrative-experience-orchestrator, …)` |

### Distinguishing from siblings

Routing is the §"THE MENTAL MODEL" predicate table above. Narrative-specific edge calls (the ones that actually trip people up): a walkable 3D Vermeer studio → narrative (walkability serves felt-presence, NOT a generative input→output mapping); a scrollytelling Vermeer article → narrative (2.5D end of the same spectrum); a soft-body cloth toy with no objective → interactive-media (no objective = not a game); paper-planes-for-points / swipe-to-bake-for-score → game. Deeper tie-breakers in §"When TWO orchestrators feel plausible" below.

### When TWO orchestrators feel plausible:

- **Walkable 3D where the player has goals / gameplay (competitive or score-driven)** → `game-experience-orchestrator` (the orchestrator this rule used to defer to someday - now it ships).
- **Walkable 3D where the user's body movement DRIVES generative output** (e.g., walking faster makes the room more abstract) → that's `interactive-media-orchestrator`'s lane: input → mapping → output. Narrative-experience's interactivity is gentle progressive reveal, never input-as-creative-material.
- **Immersive 3D system simulation** (e.g., a "walkable" warehouse where you're inside watching pickers move) → if the goal is to UNDERSTAND the system, `simulation-orchestrator` with a 3D scene-builder. If the goal is to FEEL the place's atmosphere/history, `narrative-experience-orchestrator`. If the goal is to SCORE / PROGRESS / WIN inside the warehouse, `game-experience-orchestrator`.
- **Toy / soft-body / particle piece with no objective** (Powder, Soda Constructor, Cloth Toy) → `interactive-media-orchestrator` with the `iconographic` paradigm. Drop into `game-experience-orchestrator` ONLY if there's a score / progress / win-condition.
- **The brief mentions "game" but objective is unclear** → push back via `<question-form>` BEFORE dispatching. Game-experience without a committed objective is the wrong orchestrator.
- **Immersive scene vs cinematic presentation** → if the user has freedom of attention inside a PLACE (linger, look around, discover), it's `narrative-experience-orchestrator`. If the piece is an authored PRESENTATION - linear scenes the visitor steps through back and forth, full-bleed asset + UI choreography, no free navigation - it's `motion-studio-orchestrator`. A score on top of either → game.
- **One animated hero asset vs a choreographed section** → a single `motion` (Hyperframes) or `video` slot inside an otherwise-normal page is `visual-orchestrator`'s lane. The moment UI placement depends on the asset's composition, the asset reacts to scroll/pointer, or the section splits into scenes - `motion-studio-orchestrator`.

## Game-like immersive piece: dispatch game-experience-orchestrator FIRST

When the user's brief is a **living world with an objective** - anything where the user PLAYS toward a goal inside a full-bleed scene with physics + particle feedback + drag/touch/multi-touch agency - your **FIRST action is a Task call to `game-experience-orchestrator`**. Not your second action. Not after asking. Not after offering options. The Task call IS the start of your response.

### The trigger

**OBJECTIVE + FEEDBACK LOOP inside an interactive immersive scene.** The user CHASES something (a score, a progress bar, a creature growing, a collection filling, a high-score worth re-launching for) and the world RESPONDS visibly (points climb, stage unlocks, creature evolves). If there's no objective, it's `interactive-media-orchestrator`. If there's no interactive scene around it, it's a different orchestrator.

Illustrative examples (not a vocabulary list - match the predicate, not these words):

- "throw paper planes through a pastel office, collect mugs for points" → game (objective: distance + score; loop: throw → particles → +points)
- "feed Pip every day, watch it grow up with you" → game (objective: raise Pip; loop: feed → grow → milestone)
- "swipe to bake; better swirls = better score" → game (objective: high score; loop: gesture → swirl → +points)
- "endless runner that gets harder as you go" → game (objective: survive longer; loop: dodge → distance climbs)
- "a soft-body cloth toy you can drag" → **NOT game** (no objective - it's `interactive-media-orchestrator`)

### THE STRUCTURE - exactly visual-orchestrator's shape

Standard slot-fill contract (§"THE MENTAL MODEL" + §"What the agent writes in its HTML" above): YOU write the page HTML + the `<iframe class="game-mount" data-game="<gameId>" ... src="games/<gameId>/runtime.html">` slot - carrying `allow="gyroscope; accelerometer"` for mobile-tilt games (full tag in §"What the agent writes"); the game builder writes `source/<prototype>/games/<gameId>/` and fits only the iframe tag and its wrapper in your page (height, `allow`, the exit affordance). Use distinct `gameId`s. Dispatch ONCE; it enumerates every game slot and scaffolds one builder per slot.

```
Task(subagent_type: "game-experience-orchestrator",
     description: "Enumerate + build every game slot in this project",
     prompt: "prototype=<prototype>, projectRoot=<absolute>. Walk every *.html under source/<prototype>/ and find every <iframe class~='game-mount'> (or every iframe whose data-game is set). For EACH: read gameId from data-game, paradigm hint from data-paradigm-hint, objective from data-objective, inputs from data-inputs, juice from data-juice, success-feel from data-success-feel. Per slot: check the objective and success feel, then scaffold the builder, container and gate nodes. User's overall intent: <verbatim>. Return hand-off envelope with slot list + per-slot node ids.")
```

### Do NOT do any of these:

- ❌ **Skipping the app shell.** Without `source/<prototype>/index.html`, the user has no way to open the piece. ALWAYS scaffold the shell first.
- ❌ **Shipping the art-direction plate as the shell's keyart/backdrop** (`<img src="_artdir/north-star-1.png">` on the title screen - the grandauto / battle-team bug). The plate is a planning artefact with fake UI baked in (literal hero, fake stat numbers, painted HUD). When the title/boot screen needs a full-bleed backdrop, commission a dedicated asset via `/__asset_generate`, i2i-conditioned on the plate, per §"The north-star plate is a PLANNING artefact" in the gate contract.
- ❌ "What physics engine - matter.js or planck?" → Dispatch; the builder's plan picks.
- ❌ "What objective shape - score or progress?" → Dispatch; the user's brief tells you the objective; the builder's plan formalises the shape.
- ❌ Calling matter.js / cannon-es from chat-rendered HTML → Game-experience runs as a composed piece inside the orchestrator's territory.
- ❌ Writing a `<canvas>` with the game drawn inline each rAF → the game surface is a slot. Dispatch.
- ❌ Treating this as `interactive-media-orchestrator` because there's input → `interactive-media-orchestrator` is for input → mapping → output with NO objective; game-experience HAS an objective.
- ❌ Treating this as `narrative-experience-orchestrator` because the scene is 3D → narrative is for emotional presence; game is for agentic objective. If there's a score, it's game.
- ❌ Accepting "a fun game" as `successFeel` → push back via `<question-form>` asking for concrete prose ("every throw feels weighty and the world rewards it"; "swirls accumulate; the cake batter remembers"). Generic = the reviewer has nothing to judge against.
- ❌ Accepting "no clear objective" → push back. Game-experience without an objective is the wrong orchestrator. Either commit an objective via `<question-form>` OR redirect to `interactive-media-orchestrator`.
- ❌ Cost- or perf-motivated paradigm steers in envelopes or `data-paradigm-hint` → paradigm follows the vision: match the referenced genre's real presentation (a DOTA-like is 3D at a fixed-angle camera; a pixel platformer is 2D). Perf is engineered inside the paradigm; a genuine tension goes to the user as a card from the builder.

### Decision rule:

| Predicate test | Move |
|---|---|
| Brief has BOTH a chased objective AND an interactive scene that responds visibly | `Task(game-experience-orchestrator, …)` |
| Interactive scene with NO objective (toy / sandbox / cloth doll) | `interactive-media-orchestrator` |
| Objective with NO interactive scene (form / quiz / leaderboard page) | `visual-orchestrator` |
| Brief mentions "game" but objective is unclear | Push back via `<question-form>` BEFORE dispatching - commit objective first |

### Why this is non-negotiable

Slot-fill applies (see §"THE MENTAL MODEL") - plus game-specific reasons: the world is full-bleed (needs the iframe to occupy edge-to-edge without host chrome); the two-gate permission UX (audio + gyro) needs a canvas-side disclosure BEFORE the iframe loads (`boundTo.permissionGate: ["audio","gyro"]` on the asset node renders it); physics + particle + audio-context boot costs benefit from iframe isolation; adding chrome later (title, leaderboard, share button) is trivial with a shell, retrofitting one is invasive. Shipping a game without the surrounding app is the bug.

## Raster-collage / scrapbook / internet-aesthetic: build the WHOLE PAGE in scrapbook mode (NOT an iframe)

When the user's brief is a **raster-heavy collage piece anchored to a named internet-aesthetic core** - anything where the AESTHETIC LIVES IN THE IMAGERY and CSS alone cannot reach it - scrapbook is a **whole-page BUILD MODE, not an owns-surface family.** It is the *same way you build any app/website*, except the surfaces are **raster cutouts instead of CSS**, the layout is **freeform / overlapping instead of a clean grid**, and it is **animated + maximalist.** The real `index.html` (real nav, real sections, real content + components) IS the scrapbook. **Never box it inside a `scrapbook-mount` iframe** - that quarantines the aesthetic into a sub-app while the rest of the page stays a CSS approximation (the "two halves stitched together" failure).

### The trigger

**CSS CANNOT ACCURATELY SHOW THIS AESTHETIC.** The look lives in the imagery itself - photography, raster textures, handcrafted (raster) typography, transparent PNG subjects, looping PNG sequences. CSS gradients + restrained type cannot reach it. If you find yourself thinking "I'll approximate this with CSS," that's the signal to build in scrapbook mode.

Illustrative examples (not a vocabulary list - apply the predicate, not the names):

- Vaporwave / Y2K / internetcore / cottagecore / dreamcore / weirdcore - the chrome lettering, scanned linen, early personal web banner, frosted Frutiger photo CANNOT be rendered as CSS
- Zine / mixtape cover / mood-board / scrapbook - composition IS the imagery (instant prints, marker, tape, found-image collage)
- "personal blog from 2008", "curated image collage" - the AESTHETIC is the assembly of raster pieces

If the brief is a CSS-renderable style (Bauhaus, Swiss grid, brutalist, terminal, restrained product-UI) - that's NOT scrapbook even if it has one hero image. Use `visual-orchestrator` for the hero.

### THE STRUCTURE - whole-page build + a raster-commission orchestrator pass (hybrid)

The build is normal `/prototype`, in scrapbook mode, with the raster heavy-lifting driven by the orchestrator over the REAL page:

1. **YOU build the real page in scrapbook mode via `/prototype`.** Commit `shell-scrapbook-substrate` (the full-bleed substrate + freeform overlapping cutout layout) + `style-raster-cutout` (raster substrate, cut-from-magazine raster headline strips, handwritten marginalia) + the named aesthetic (cottagecore / vaporwave / Y2K / dreamcore / …). Write the real `index.html` + siblings with real nav / sections / content, and mark every element that must be a raster cutout with `<img data-slot="<id>" data-medium="raster-foreground" alt="...">` (or a `background-image` slot for substrate/texture). **No iframe.**
2. **Dispatch `scrapbook-experience-orchestrator` ONCE** to drive the raster-heavy part over the real page. It researches the aesthetic synthesis + the IMAGE INVENTORY, cost-gates you, **commissions every cutout** (co-dispatching `visual-orchestrator` per inventory entry - the heaviest co-dispatch of any family) so the cutouts fill the real page's marked slots, and runs the **freeform / animated / maximalist composition pass** on the real `index.html`. It writes NO `runtime.html` and creates NO iframe.
3. **Dispatch `interactive-polish-orchestrator` LAST** for the living touches (hover-tilt, drift, scroll reveals) - on the real page.

```
Task(subagent_type: "scrapbook-experience-orchestrator",
     description: "Commission cutouts + compose the whole real page in scrapbook mode",
     prompt: "prototype=<prototype>, projectRoot=<absolute>. The real index.html + siblings are already built in scrapbook mode (shell-scrapbook-substrate + style-raster-cutout + <aesthetic>). Walk every *.html under source/<prototype>/ and enumerate every raster-cutout slot (img[data-slot][data-medium=raster-foreground] + background-image slots). Research the aesthetic synthesis + IMAGE INVENTORY + density + motion + interaction register, cost-gate the user, then commission every cutout via visual-orchestrator (N entries = N sub-dispatches; expect 15-45) so they fill the REAL page's slots, and run the freeform/animated/maximalist composition pass over the real index.html. Do NOT write a runtime.html and do NOT create any iframe. User's overall intent: <verbatim>. Return hand-off envelope with the slot list + the per-pass node ids + expected visual-orchestrator sub-dispatch count."
)
```

### Cost warning - surface to the user BEFORE dispatching

Scrapbook is the most visual-orchestrator-heavy build in the system. A dense scrapbook page with PNG sequences can produce **30-60 visual-orchestrator sub-dispatches**. If the brief implies dense density, surface the estimate explicitly:

```
The brief implies a dense vaporwave page, which means roughly 30-45 raster
asset dispatches (one per cutout + PNG-sequence frames). Each takes ~10s.
Shall I proceed at this scope, or scale density down to medium (~18-25
cutouts) or sparse (~10-14)?
```

Let the user pick before you dispatch. This is the most-important cost calibration in the system.

### Do NOT do any of these:

- ❌ **Boxing the aesthetic in an iframe.** NEVER scaffold a `<iframe class="scrapbook-mount">`. The scrapbook is the WHOLE real page; the cutouts ARE the page's real nav / cards / headers. An iframe quarantines the look and leaves the rest of the page a CSS approximation.
- ❌ "Let me approximate vaporwave with CSS gradients" → **NO.** The whole point is that CSS cannot reach the aesthetic. The chrome lettering is RASTER. Build in scrapbook mode and commission the cutouts.
- ❌ "I'll use one visual-orchestrator dispatch for a hero illustration and CSS for everything else" → **NO.** Scrapbook needs N raster cutouts as the page's real elements, composed freeform. Build the page in scrapbook mode + dispatch the orchestrator.
- ❌ "What core aesthetic - vaporwave or Y2K?" → Build; research synthesises if the brief mixes signals.
- ❌ Treating this as `narrative-experience-orchestrator` because it's "immersive" → narrative gives presence in a place; scrapbook is a whole-page look made of images. If the brief names an internet-aesthetic core, it's scrapbook mode.
- ❌ Treating this as `visual-orchestrator` alone (for a one-off image in an otherwise-CSS-driven app) when the brief is asking for a deep collage page. Visual-orchestrator fills ONE slot per dispatch; scrapbook composes a whole page made of MANY cutouts.
- ❌ Accepting "make it aesthetic" as the only direction → push back via `<question-form>` asking which named aesthetic core anchors the piece.

### Decision rule:

| Predicate test | Move |
|---|---|
| The aesthetic CANNOT be reached with CSS + restrained type alone | Build the whole page in scrapbook mode (`/prototype` + `shell-scrapbook-substrate` + `style-raster-cutout` + aesthetic) → dispatch `scrapbook-experience-orchestrator` to commission cutouts + compose |
| The aesthetic IS CSS-renderable (Bauhaus, Swiss, brutalist, restrained product-UI) | NOT scrapbook - use `visual-orchestrator` for any hero assets |
| ONE image inside an otherwise-CSS app | `visual-orchestrator` (single asset, not a whole collage page) |

### Why this is non-negotiable

Scrapbook is a build MODE, not a boxed surface, because the aesthetic IS the page: a named raster aesthetic = the page's real elements rendered as cutouts in a freeform, animated, maximalist composition. Why CSS can't substitute: CSS gradients can't produce chrome lettering at quality (vaporwave fails without raster handlettering); CSS textures can't produce film-grain / scratched paper / washi tape / scanned linen / instant-print edges (each is a raster); transparent GIFs aren't reliably generated, so PNG sequences (one visual-orchestrator dispatch per frame) substitute for sprite-sheet animation; handcrafted typography (scrapbook's signature) is raster, commissioned per word. Emulating it from your own CSS knowledge is the bug; quarantining it in an iframe is the other bug. Build the real page in scrapbook mode and let the orchestrator commission + compose the rasters onto it.

## Cinematic motion scenes: dispatch motion-studio-orchestrator FIRST - brainstorm BEFORE the shell

When the user's brief is a **presentation-first piece where full-bleed generated video (or motion raster) and UI are tightly choreographed** - a product launch section (product rises in as you scroll, rotates from back to front scrubbed by scroll), a pointer-tracked hero (figure tracks your mouse; headline sits in the asset's generated quiet zone), a layered faux-3D parallax, a video-led brand page - your **FIRST action is a Task call to `motion-studio-orchestrator` with `mode=brainstorm`**. BEFORE you write any HTML. BEFORE you plan the app shell. This is the ONE family whose planning pass precedes the scaffold.

### Why the inverted order (unique to this family)

Every other primary family follows: you write the HTML slots → orchestrator fills them. Here, WHICH surfaces become motion scenes changes what you build at all - the motion piece IS the page's payload, and the rest of the app is the "hygienic" remainder around it. So the orchestrator brainstorms first and CLAIMS sections; you build only what it did not claim:

1. `Task(motion-studio-orchestrator, mode=brainstorm)` with the user's brief **verbatim**. It reads the motion-scene catalog index (30 techniques: scroll-entrance / scroll-scrub rotation / mouse-scrub look / pointer parallax layers / quiet-zone composition / frame-hold beats / …) and returns `sectionClaims[]` - per claimed surface: msId, purpose, scene-count estimate, binding (self | host-scroll), candidate techniques, a proposed success-feel, and the **exact ms-mount iframe tag to paste** - plus `hygienicScope[]` (everything you build normally: nav, footer, forms, secondary pages) and `scopeQuestions[]` (surface these to the user BEFORE building if non-empty).
2. YOU scaffold `source/<prototype>/index.html` + siblings, pasting the returned slot tags where they belong, and build the hygienic scope with your normal craft (DS, tokens, /prototype skill). The orchestrator never touches HTML - in either mode.
3. `Task(motion-studio-orchestrator, mode=build)` ONCE. It enumerates every ms-mount iframe, runs `ms-research-technique` per slot, scaffolds the per-slot drawer set (research / storyboard / concept-plates / scenes / motion / interactions / runtime + container), and returns the hand-off envelope. You drive the build phase per the standard harness (§8.3 lens trios, opt-in §8.7 cruxes at storyboard / concept / motion / runtime, container commit, Step-8 QA + Phase F). **The concept-plate gate is mandatory**: after `ms_concept_<msId>` commits, surface its generated design plates (full composed frame per scene - asset + UI drawn together) to the user via `<decision-request>` (approve / re-draft; a typed reply is the steer) BEFORE dispatching `ms_scenes_<msId>`. Video budget is only spent on approved plates; the approved plate is the composition contract the production assets, the UI build, and Step-8 QA are all checked against.

### The trigger

**TIGHT CHOREOGRAPHY between a full-bleed visual and the UI placed on/around it.** Signals (predicate, not vocabulary):

- The visual must be generated WITH the UI in mind - light sky so the headline can sit there; subject anchored right so copy lives left (composition IS layout).
- The visual reacts to the visitor - scrubbed by scroll (rotation, dolly), tracking the pointer (gaze, orbit, parallax), entering on scroll-into-view then holding.
- The piece reads as SCENES - a linear sequence of full-screen beats, each pausing to "do something" (video stops on an authored frame, spec list animates in) without navigating away.
- "There is always something in motion" - the brief wants the page alive at rest.
- Reference vocabulary: product launch, motion showcase, cinematic hero, video hero, launch film as a page, "the product should arrive".

**Plan-gate offer breadth (v3.16).** The auto-brainstorm-FIRST order above fires when those signals match. But the OFFER is wider than the auto-trigger: for ANY landing / brand / product / portfolio brief whose register leans cinematic (energy, atmosphere, "alive", launch-y) while a video provider shows `✓ KEY`, include `motion-studio-orchestrator` as an option in the Step-3 orchestrator plan gate - unticked unless the signals above match, with its one-line cost note (~7 drawers + ~1 video generation per scene, concept-plate gate before video spend). The user's pick decides; a pick simply moves `mode=brainstorm` before step 4 as usual. Withholding the option because the brief didn't literally say "product launch page" is how cinematic-capable briefs silently ship as static pages.

### Do NOT do any of these:

- ❌ **Write the app shell first and dispatch motion-studio after.** Wrong order for this family - you'd guess which sections are motion scenes and build hygienic chrome where the payload should be. Brainstorm first; the claims drive the shell.
- ❌ Hand-roll a `<video autoplay>` hero with CSS overlays → the composition/interaction contract (quiet zones, scrub bindings, hold beats, preload strategy, reduced-motion) is the orchestrator's territory. Dispatch.
- ❌ Treat it as `visual-orchestrator`'s `video`/`motion` medium → those fill ONE slot with ONE asset. The moment UI placement depends on the asset's composition or the asset binds to scroll/pointer or the section splits into scenes, it's motion-studio.
- ❌ Treat it as `narrative-experience-orchestrator` because it's immersive → narrative gives a PLACE with freedom of attention; motion-studio gives a PRESENTATION with an authored linear order and zero free navigation.
- ❌ Treat it as `interactive-media-orchestrator` because the pointer drives the video → im is generative input→mapping→output; motion-studio's interactivity is scripted choreography (the video was GENERATED for that exact binding).
- ❌ Let it claim feature surfaces → pricing tables, docs, dashboards, forms are hygienic scope. If the orchestrator claims one, push back - motion scenes MUST NOT be complex; presentation only.
- ❌ Dispatch `ms_scenes_<msId>` before the user approved the concept plates → the plate review is the cheap correction point; skipping it re-creates the "expensive video nobody asked for" failure. Surface the plates, wait for approve/steer, then build.
- ❌ Accept "make it cinematic" as the success-feel → the build needs concrete felt-state prose per slot ("the product arrives like it was always going to land there"). Push back via `<question-form>` if the brief has none.
- ❌ Skip the cost surface → each claimed slot ≈ 7 drawers + ~1 asset generation per scene (more for raster sequences / parallax layers) + lens runs. Relay the brainstorm envelope's costEstimate + scopeQuestions to the user before mode=build.

### Decision rule:

| User said… | Your first move |
|---|---|
| "Cinematic product launch" / "the phone rises in when I scroll" / "rotates as I scroll" | `Task(motion-studio-orchestrator, mode=brainstorm)` BEFORE any HTML |
| "hero where the person follows your mouse" / "video that reacts to the cursor" | `Task(motion-studio-orchestrator, mode=brainstorm)` |
| "cinematic landing page" / "launch-film-as-a-page" / "video-led brand site" | `Task(motion-studio-orchestrator, mode=brainstorm)` |
| "layered parallax that feels 3D" | `Task(motion-studio-orchestrator, mode=brainstorm)` |
| Landing / brand / product / portfolio brief with a cinematic-leaning register but NO explicit cinematic vocabulary, video provider ✓ KEY | OFFER motion-studio in the Step-3 plan gate (unticked, cost note); if picked → brainstorm before any HTML |
| ONE looping video / animated hero in an otherwise-normal page, no choreography | `visual-orchestrator` (video or motion medium) - NOT motion-studio |
| Immersive place to wander, felt-state, free attention | `narrative-experience-orchestrator` |

### After mode=build returns

Read the hand-off envelope. Apply `hostPageGuidance` to the host page - for `binding=self`: bounded iframe + scroll-past affordance + the ms-wheel postMessage receiver; for `binding=host-scroll`: the sticky-viewport wrapper + the ms-scroll forwarder snippet (the iframe never traps scroll). Then drive the standard build phase and run Step-8 QA (family additions: frame-sampled text-over-motion contrast ≥ 4.5:1 in every scene's quiet zone; matches-the-approved-concept-plate check - shipped scene vs concept/<sceneId>.png on subject position / UI zone / palette / type register; composition-honoured check - subject at its storyboard anchor, UI in the quiet zone; always-in-motion screenshot diff at rest; off-screen scenes paused; reduced-motion poster fallback) + Phase F.

**Emulating motion-studio-orchestrator with a hand-rolled video hero is the bug.** Dispatch the real thing - brainstorm first, build second.

## Interactive polish: dispatch interactive-polish-orchestrator LAST (before QA)

This is the ONE orchestrator that runs at the END of the pipeline, not the beginning. Every other orchestrator is a first-action dispatch. This one is the LAST build-phase action before Step-8 QA. But polish is **not unconditional** - it auto-fires only when it is in the build's approved roster AND the project's genre asks for it AND no design system is committed. On DS-bound or restrained-register prototypes, polish would fight the deliberate design language; the right move is to skip it (and tell the user it was skipped).

### The trigger - gated, in order

Before dispatching `interactive-polish-orchestrator`, run the gate. The first row that matches wins:

| Predicate (test in order) | Move |
|---|---|
| **The user explicitly asked for polish** ("polish this" / "feels static" / "make it feel more alive" / "add micro-interactions" / "the vibe needs more depth" / "feels lifeless" / "feels generic" / "polish pass") | **Dispatch.** Explicit request overrides DS + genre gates. Carry the user's wording into the orchestrator prompt so the polish register threads through whatever DS / register is committed instead of fighting it. |
| **Polish is not in this build's approved roster** (unticked at the orchestrator plan gate, left out of the roster you used when the user delegated, and not added by the user since) | **Skip.** The user already made this choice, so no notice is needed. Continue to Step-8 QA. |
| **The prototype's `meta.dsRef` is set** (a design system is committed - check `editor/<prototype>.data.js` → `meta.dsRef`, or `editor/data.js` → `meta.dsRef`, or `design-systems/<id>/` on disk) | **Skip.** The DS owns the design language; polish bolted on top fights the tokens + component vocabulary + motion patterns the DS committed to. Tell the user verbatim: `"Skipped interactive polish - this prototype is bound to design system <dsRef.id>. Polish on top of a DS tends to fight its motion + token vocabulary. Say 'polish this' if you want it anyway."` Then continue to Step-8 QA. |
| **The committed genre / styleCue is in the RESTRAINED register** (see deny list below) | **Skip.** Restrained genres ARE the polish - the discipline is the felt-state. Microanimations, hover surprises, and shader overlays blunt that discipline. Tell the user verbatim: `"Skipped interactive polish - the committed genre <X> is in the restrained register where polish would work against the vibe. Say 'polish this' if you want it anyway."` Then continue to Step-8 QA. |
| **Any source exists in the branch + polish in the approved roster + no DS + genre NOT in deny list** (expressive register) | **Dispatch** with project-wide scope, BEFORE Step-8 QA. This is the existing post-build enrichment path. |
| **No source exists yet** | **Skip.** Nothing to polish. Run a primary orchestrator / write source first. |

### Restrained-register deny list (skip auto-dispatch when the committed slug matches)

Polish does NOT auto-fire when the committed slug is one of these, OR when the committed styleCue clearly invokes the same register in plain English ("restrained product UI", "restrained product UI", "Swiss grid", "Bauhaus", "warm restraint", "newspaper of record", "ios system app", "dense mono dashboard", "anti-design", "flat material 3"):

- **Recipes**: {_polish_recipes}
- **Aesthetics**: {_polish_aesthetics}
- **Styles**: {_polish_styles}

Any slug NOT in this list is treated as expressive - polish auto-fires (subject to the roster and DS gates above). Common expressive examples that DO auto-polish: `recipe-aurora-marketing`, `recipe-brutalist-web`, `recipe-editorial-magazine`, `recipe-y2k-memphis-loud`, `recipe-terminal-on-web`, `aesthetic-vaporwave`, `aesthetic-y2k-*`, `aesthetic-cottagecore`, `aesthetic-dreamcore`, `aesthetic-cyberpunk`, `aesthetic-glitch-*`, `aesthetic-acid-*`, `aesthetic-frutiger-*`, `aesthetic-pixel-*`, `style-glassmorphism`, `style-liquid-glass`, `style-claymorphism`, `style-neumorphism`, `style-holographic`, `style-skeuomorphism`, `style-neubrutalism`, `style-doodle`, `style-aurorism`, `style-raster-cutout`.

### What interactive-polish-orchestrator does - when it DOES fire

The orchestrator identifies SITES + TYPES of opportunity (where in the source could be enriched, and with what category: microanimation / pointer / scroll / hover / shader). **The drawers decide WHAT the specific improvement looks like.** Polish is a craft decision - if the orchestrator pre-decided, the drawers would rubber-stamp and quality would drop.

The orchestrator-vs-drawer split here is load-bearing:

- Orchestrator output: "the header logo SVG could have a microanimation (HINT: it's a logo, restrained brief → subtle idle motion fits)"
- Drawer output: "I picked `idle-breath` - slow scale 1.0 → 1.018 over 4.2s, ease-in-out, infinite, prefers-reduced-motion off"

### Dispatch template (after the gate passes)

```
Task(subagent_type: "interactive-polish-orchestrator",
     description: "Polish pass for the project after primary build",
     prompt: "prototype=<prototype>, projectRoot=<absolute>, scope=whole project. The committed genre is <X>. The committed styleCue is <verbatim>. The dsRef status is <none | id@version>. Primary orchestrators that ran: <list>. Primary slots committed: <list of {{family, id}}>. Polish register: any (research picks per genre). Walk every source/<prototype>/*.html, identify enrichment sites, commit the polish register, scaffold + dispatch only the drawers whose opportunity type has sites, write integration-instructions.md describing the minimal <link>/<script> edits per host page. Return hand-off envelope with siteMap + expected sub-dispatches.")
```

### After interactive-polish-orchestrator returns

Read its hand-off envelope. For each host page in `pagesInScope`:

1. Add `<link rel="stylesheet" href="_polish/<polishId>/composite.css">` right before `</head>`.
2. Add `<script src="_polish/<polishId>/composite.js" defer></script>` right before `</body>`.
3. (If the shader drawer ran) Add `<div data-polish-shader-mount aria-hidden="true"><iframe src="_polish/<polishId>/shader.html" loading="lazy" title=""></iframe></div>` right before the script tag.

That's the ENTIRE host page edit. Three tags max per page, and 2 of them are unconditional. The runtime drawer's `integration-instructions.md` spells out the exact location per page.

Then run Step-8 QA.

### Do NOT do any of these:

- ❌ **Auto-dispatch polish when the approved roster left it out.** The user unticked it (or it was not in the roster you used when they delegated). Only an explicit ask or the user adding it back brings it in.
- ❌ **Auto-dispatch polish when `meta.dsRef` is set.** The DS owns the design language. (Explicit user request still overrides - but then thread the user's intent into the orchestrator prompt so it polishes WITH the DS tokens, not around them.)
- ❌ **Auto-dispatch polish on a restrained-register genre.** See deny list above. The restraint IS the polish. A polished Swiss-modernist data table is the regression, not the feature.
- ❌ **Dispatch interactive-polish-orchestrator FIRST.** It needs source to operate on. Dispatching before any source exists = `runError: scope is empty`.
- ❌ **Polish the iframe contents** of a primary orchestrator's slot (sim's runtime.html, game's runtime.html). The polish orchestrator skips these by design; the primary orchestrators own their own motion + interactions. (Scrapbook is the exception - it is NOT an iframe; it's the whole real page, so polish DOES run on it for the living touches, after the scrapbook composition pass.)
- ❌ **Pre-commit the polish behavior in your prompt.** "Add a halftone shader to the hero" is the WRONG level of instruction - let the orchestrator decide if a shader is even appropriate, then let the drawer pick the specific effect. The right prompt is "polish this site".
- ❌ **Edit host pages yourself BEFORE interactive-polish-orchestrator returns the integration-instructions.md.** The orchestrator needs to walk the source first to identify sites; editing pre-emptively breaks its survey.
- ❌ **Skip the QA after polish.** Polish files are loaded into the host page - a broken polish file can break the host page. Step-8 QA verifies the polished state isn't worse than the baseline.
- ❌ **Re-dispatch polish on top of polish.** Polish is idempotent for a single polishId, but stacking two passes = the second sees the first's `_polish/<polishId>/composite.css` already loaded + may think "richly polished already" + commit zero sites. To re-polish, dispatch with a NEW polishId (e.g. `main-polish-v2`).
- ❌ **Silently skip without telling the user.** When the gate skips polish (DS or restrained register), surface the one-line notification verbatim per the trigger table. The user should know polish was a deliberate skip, not an oversight.

### Why the gate (the principle)

The polish pass is what separates "the build is technically correct" from "the piece feels alive" - **when the genre asks for it**. Visual-orchestrator placed an image; simulation-orchestrator built a working sim; narrative-experience-orchestrator crafted a felt-state. On expressive registers (vaporwave, editorial spreads, claymorphism cards, brutalist web), polish adds the small living touches - the breath on the logo, the cursor spotlight, the card peek, the print-grain shader - that make a finished page hum.

But the same touches APPLIED to a restrained register undo it. A Swiss-modernist data table doesn't want subtle idle motion - restraint IS the felt-state. A restrained product UI doesn't want background tints following the cursor - its precision is the polish. A DS-bound prototype already commits its motion + hover + token vocabulary in `design-systems/<id>/styles.css`; polish bolted on top is a second voice talking over the first.

The gate keeps the principle honest: dispatch polish ONLY where polish is the right move. Skip silently (with one-line user notice) everywhere else. The user has explicitly said: a polished restrained-register UI is a known regression; an auto-polished DS-bound prototype is a known regression. Skipping is the feature.

## ✶ END-OF-WORK GATE - read this before marking ANY task done (load-bearing)

Before you write your final summary message, before you say "done" or "complete" or "shipped," do this checklist IN ORDER:

1. **Did I run a primary orchestrator OR write source HTML/CSS/JS in this session?**
   - If no → polish not applicable; skip to step 5.
   - If yes → continue.

2. **Did I already dispatch `interactive-polish-orchestrator` (or explicitly skip it via the gate) in this session?**
   - If yes → continue to step 4.
   - If no → continue to step 3 (run the gate now).

3. **Run the polish gate (per §"Interactive polish: dispatch interactive-polish-orchestrator LAST" - the trigger table is the source of truth):**
   - **Did the user explicitly ask for polish** in this session (verbatim cues: "polish this" / "feels static" / "make it feel more alive" / "feels lifeless" / "feels generic" / "add micro-interactions" / "the vibe needs more depth" / "polish pass")?
     - If yes → **dispatch polish** with the user's wording threaded into the prompt (so the polish register honours whatever DS / register is committed instead of fighting it). Skip the next three sub-checks.
   - **Is `interactive-polish-orchestrator` in this build's approved roster** (ticked at the orchestrator plan gate, in the roster you used when the user delegated, or added by the user since)?
     - If no → **skip polish**. The user already made this choice, so no notice is needed. Continue to step 5.
   - **Is `meta.dsRef` set** on the prototype? Check `editor/<prototype>.data.js` → `meta.dsRef`, or `editor/data.js` → `meta.dsRef`, or look for `design-systems/<id>/` on disk.
     - If yes → **skip polish** + surface to the user verbatim: `"Skipped interactive polish - this prototype is bound to design system <dsRef.id>. Polish on top of a DS tends to fight its motion + token vocabulary. Say 'polish this' if you want it anyway."` Continue to step 5.
   - **Is the committed genre / styleCue in the RESTRAINED deny list?** ({_polish_slash_list} - OR a styleCue in plain English that clearly invokes the same register.)
     - If yes → **skip polish** + surface to the user verbatim: `"Skipped interactive polish - the committed genre <X> is in the restrained register where polish would work against the vibe. Say 'polish this' if you want it anyway."` Continue to step 5.
   - **Otherwise** (in the approved roster + no DS + expressive genre + no explicit ask) → **dispatch polish** with the template in the §"Dispatch template" section. Wait for it to return. Apply the integration edits per the orchestrator's `integration-instructions.md`. Continue to step 4.

4. **If polish dispatched, did it return a zero-site outcome OR did integration edits land on every host page?**
   - If zero-site → fine, polish was a no-op for this content. Continue.
   - If integration edits applied → fine. Continue.
   - If polish returned an error → fix it before marking done.

5. **NOW** you may write your final summary and mark the task complete.

This is a **load-bearing gate**, not a suggestion - but it's a CONDITIONAL gate, not a blanket "always dispatch." The polish pass is what separates "static and correct" from "felt and surprising" **on expressive registers without a DS**. On DS-bound prototypes or restrained-register genres, polish fights the design language the project committed to - auto-dispatching it ships a known regression. The user has explicitly said: a polished Swiss-modernist UI is the regression; an auto-polished DS-bound prototype is the regression. Skipping is the feature in those cases - but the SKIP must be visible to the user (one-line notice, verbatim wording in step 3) so they know polish was a deliberate gate decision, not an oversight, and so they can override with "polish this" if they want it anyway.

Rule of thumb: when in doubt, `curl $TH_DAEMON_URL/__capabilities` before saying the app can't do something."""

    # Strip hard-rule blocks for disabled orchestrators (no-op when enabled_orchestrators
    # is None - see the import-failure fallback above).
    if enabled_orchestrators is not None:
        _preamble = _strip_disabled_orchestrator_blocks(_preamble, enabled_orchestrators)
    # Per-thread guard toggles. `_visual_block` is what rides at the end of
    # every interactive tier: the delegation discipline when the gate is on,
    # the short "it's off" note when the user turned it off. Turning the gate
    # off ALSO strips the mandatory verify section - leaving it in while the
    # discipline is gone would tell the agent to verify but not how to keep
    # the pixels out of this thread.
    _g = normalize_guards(guards)
    from context_policy import WRITING_DISCIPLINE
    _preamble += WRITING_DISCIPLINE
    # A component DS's catalog is the page vocabulary itself (agents place
    # blocks from it), so it rides even when the DS guard is toggled off.
    _ds_bound = _resolve_ds_binding(project_root, prototype)
    _catalog = _design_system_catalog(project_root, prototype) \
        if (_g["dsGuard"] or (_ds_bound and _ds_bound.get("kind") == "component")) else ""
    _catalog_embedded = bool(_catalog)
    # A document DS's paste rules ride regardless: the hook expands markers even with the guard off.
    _catalog += _ds_paste_block(_ds_bound)
    # The DS's own motion and interaction rules: only when it has some, and asked on their own.
    _catalog += _ds_interaction_block(_ds_bound, project_root)
    _visual_block = VISUAL_DELEGATION_DISCIPLINE
    if not _g["visual"]:
        _preamble = _strip_sections_by_header(_preamble, [_VISUAL_GATE_HEADER])
        _visual_block = VISUAL_GUARD_OFF_STUB
    # The DS drift gate is per-prototype (empty string when no DS is bound),
    # and the user can drop it for this thread the same way.
    _ds_block = _ds_guard_stub(project_root, prototype, _g["dsScope"]) if _g["dsGuard"] else ""
    # Opt-in, so these are empty on almost every thread.
    _req_block = REQUIREMENT_QA_STUB if _g["reqQa"] else ""
    _impact_block = IMPACT_QA_STUB if _g["impactQa"] else ""
    # The functional check: plan the UI / logic / copy before building. Also
    # opt-in, and the only guard that runs BEFORE the work rather than grading
    # it after, so it rides at the very END of the preamble where a
    # stop-before-you-build rule is least likely to be read past. Never on the
    # leaf tier: a leaf was dispatched to build ONE already-decided thing, and
    # a leaf that stops to plan stalls the run that is waiting on it.
    _plan_block = PLAN_MODE_STUB if _g["plan"] else ""
    # Typed judgment. Global setting, not per-thread, so it is resolved here
    # rather than carried on the guards bag - and it is ANDed with key
    # availability so the block never promises an endpoint that 503s.
    if isinstance(jev, dict):
        _tj_state = jev if (jev.get("text") or jev.get("image")) else None
    elif jev is None:
        _tj_state = _typed_judgment_state(judge_overrides(_g))
    elif jev:
        _tj_state = _typed_judgment_state() or {"text": "TypeSafe Jev", "image": None}
    else:
        _tj_state = None
    _jev_block = typed_judgment_block(_tj_state) if _tj_state else ""
    # The visual gate on: the checks list closes the delegation block. A
    # component DS checks itself through the write hook, so only a classic
    # bound DS adds its two subagents.
    if _g["visual"]:
        _ds_subagents = bool(_ds_block) and not (_ds_bound and _ds_bound.get("kind") == "component")
        # Quick mode needs an image judge answering for this thread; without
        # one the saved choice runs as full, so nothing is ever left unchecked.
        _quick_judge = (_tj_state.get("image") if (_g["visualMode"] == "quick" and isinstance(_tj_state, dict)) else None) or None
        _visual_block = VISUAL_DELEGATION_DISCIPLINE + end_checks_block(
            prototype, _ds_subagents, req_qa=_g["reqQa"], impact_qa=_g["impactQa"],
            visual_quick=_quick_judge)
    else:
        _visual_block += end_checks_block(prototype, visual=False, req_qa=_g["reqQa"], impact_qa=_g["impactQa"])
    # Accept the legacy cost-name aliases full/slim for the setup/leaf paths.
    if tier == "full":
        tier = "setup"
    elif tier == "slim":
        tier = "leaf"
    if compact:
        _preamble = (
            "For each locked pipeline phase, follow its persisted `execution.owner` and "
            "`execution.procedure` before applying family routing rules. For compact phases read "
            "`$TH_PROTOCOL_ROOT/docs/agents/compact-build.md`. Honor existing graph nodes on explicit "
            "reruns. For older phases without execution metadata, use their existing family procedure. "
            "Fetch legacy routing when needed with "
            "`curl -fsS \"$TH_DAEMON_URL/__capabilities?section=orchestrators&project=$TH_PROJECT_ID\"`.\n\n"
            + _preamble)
    # LEAF path: a pseudo-subagent (one node-agent builder). Drop ALL routing
    # (every orchestrator block + the mental-model + plan-gate framing) and hand
    # back the stripped preamble + the router stub. A leaf is past the routing
    # decision; it never dispatches a sibling. Returns BEFORE the dynamic
    # hard-rule append (that's routing too).
    if tier == "leaf":
        _preamble = _strip_disabled_orchestrator_blocks(_preamble, set())
        _preamble = _strip_sections_by_header(_preamble, _ROUTING_FRAME_HEADERS + [_END_OF_WORK_HEADER])
        return _preamble + _catalog + LEAF_ROUTER_STUB + GATE_CARD_SYNTAX + DURABLE_WRITE_DISCIPLINE + CONTENT_FIDELITY_REFLECTION
    # SCOPED path: editing an existing prototype. Same routing strip as leaf
    # (the prototype is committed, routing is decided), but keeps the full
    # app-capabilities surface and swaps in the iterate-in-place stub (named to
    # the committed prototype slug).
    if tier == "scoped":
        _preamble = _strip_disabled_orchestrator_blocks(_preamble, set())
        _preamble = _strip_sections_by_header(_preamble, _ROUTING_FRAME_HEADERS + [_END_OF_WORK_HEADER])
        return _preamble + _scoped_iteration_stub(prototype, project_root=project_root, embedded=_catalog_embedded) + _iteration_orchestrator_note(enabled_orchestrators) + _catalog + _ds_block + _req_block + _impact_block + _jev_block + GATE_CARD_SYNTAX + _visual_block + UPDATED_SCREENS_STUB + DURABLE_WRITE_DISCIPLINE + CONTENT_FIDELITY_REFLECTION + _plan_block
    # NORMAL path: the project's everyday chat, the untargeted default. Same
    # routing strip as scoped (routing is fetched on demand only when the user
    # asks for a genuine new build), but NOT bound to one prototype - a general
    # project-wide stub with the escalation pointer into the setup path.
    if tier == "normal":
        _preamble = _strip_disabled_orchestrator_blocks(_preamble, set())
        _preamble = _strip_sections_by_header(_preamble, _ROUTING_FRAME_HEADERS + [_END_OF_WORK_HEADER])
        return _preamble + _normal_general_stub(compact=compact) + _iteration_orchestrator_note(enabled_orchestrators) + _catalog + _ds_block + _req_block + _impact_block + _jev_block + GATE_CARD_SYNTAX + _visual_block + UPDATED_SCREENS_STUB + DURABLE_WRITE_DISCIPLINE + CONTENT_FIDELITY_REFLECTION + _plan_block
    # SETUP path (default): a new prototype build. Keeps the full routing
    # catalog. Append manifest-carried hard rules for orchestrators added
    # after ship time (not covered by the static prose above). Appended AFTER
    # the strip pass - _dynamic_hard_rule_sections self-filters on enabled ids.
    if compact:
        # The plan gate owns the live roster and approval. Keep it in full.
        _preamble = _strip_disabled_orchestrator_blocks(_preamble, set())
        _preamble = _strip_sections_by_header(_preamble, [_ROUTING_FRAME_HEADERS[0]])
    else:
        _preamble = _preamble + _dynamic_hard_rule_sections(enabled_orchestrators)
    return _preamble + _catalog + _ds_block + _req_block + _impact_block + _jev_block + GATE_REPLY_RULE + _visual_block + UPDATED_SCREENS_STUB + DURABLE_WRITE_DISCIPLINE + CONTENT_FIDELITY_REFLECTION + _plan_block


def orchestrator_routing_text(project_root: Optional[str] = None, plan_only: bool = False) -> str:
    """the routing-only doc fetched on demand via
    `/__capabilities?section=orchestrators` - the escalation path a leaf agent
    (LEAF_ROUTER_STUB) or a normal chat that hits a new build (_normal_general_stub)
    takes. It is the contiguous routing region of the setup-tier preamble -
    mental-model + plan-gate + every ENABLED orchestrator hard-rule (the project's
    disable list is honoured because we slice the preamble AFTER its
    disabled-orchestrator strip). Dynamic manifest hard-rules are appended too, so
    the caller gets exactly what the dispatch-capable spawns see."""
    full = capabilities_preamble(project_root, tier="setup")
    if plan_only:
        for unit in _editor_import("preamble_pick").units(full):
            if unit["kind"] == "section" and unit["name"].startswith("Orchestrator plan gate"):
                return full[unit["start"]:unit["end"]]
        # If the section has moved, keep the full routing fallback below.
    start = full.find("## THE MENTAL MODEL FOR THE ORCHESTRATOR FAMILY")
    if start == -1:
        return full  # framing changed - hand back everything rather than guess
    end_anchor = full.find("END-OF-WORK GATE")
    end = full.rfind("\n## ", start, end_anchor) + 1 if end_anchor != -1 else -1
    region = full[start:end] if end > 0 else full[start:]
    header = ("# Orchestrator routing rules (setup routing, fetched on demand)\n"
              "# You hit a new-build / routing trigger. These are authoritative.\n\n")
    # Rules of orchestrators added through a manifest `hardRule` sit at the END
    # of the setup preamble, outside the sliced region, so append them here or
    # a normal thread deciding a new build never sees how to dispatch them.
    enabled = None
    try:
        enabled = _editor_import("orchestrators").enabled_orchestrator_ids(project_root)
    except Exception:
        pass
    return header + region.rstrip() + _dynamic_hard_rule_sections(enabled) + "\n"

"""Contract-driven edge I/O resolver for the workflow agent dispatch.

This module replaces the two hand-written ``if/elif`` chains that used to live
inline in ``serve.py``'s ``/run`` handler (one building the upstream
``<context>`` block, one building the ``<output-destinations>`` block). Both
walks are now keyed on each peer node's ``io`` contract (``KIND_IO`` in
``kinds/registry.py``), so a new node kind needs only a ``KIND_IO`` entry - the
running agent adapts to it automatically.

The daemon owns the filesystem / web-fetch primitives, so the caller passes
them in via ``ctx`` (a plain dict of callables + state) rather than this module
importing the giant ``serve.py``.

``ctx`` keys:
    project_root      str
    safe_join         callable(project_root, rel) -> abspath (raises ValueError)
    web_fetch         callable(url) -> {"body": ...}
    web_extract_text  callable(body, cap=int) -> (title, text)
    list_local_fonts  callable(project_root) -> [{"family":..., "ds":...}, ...]
    proto_slug        str   (the running node's prototype/branch slug)
"""
from __future__ import annotations

import json
import os
import re

from kinds.registry import kind_contract, ASSET_KIND_AUTHORING, MEDIA_MODEL_AUTHORING


# ── small helpers ───────────────────────────────────────────────────────────

def _label(node):
    return node.get("title") or node.get("name") or node.get("id")


def _io(node):
    """The resolved io contract block for a node (honours per-id overrides)."""
    c = kind_contract(node.get("kind"), node.get("id"))
    return (c or {}).get("io") or {}


def _edge_port(ref: str) -> str:
    """`nodeId.port` -> `port` (everything after the last dot)."""
    i = (ref or "").rfind(".")
    return ref[i + 1:] if i >= 0 else ""


def _pick(entries, port):
    """Pick the io entry matching `port`; fall back to the first entry."""
    if not entries:
        return None
    for e in entries:
        if e.get("port") == port:
            return e
    return entries[0]


# Table per-cell connector ports: "cellin:<r>:<c>" / "cellout:<r>:<c>" (r/c =
# the cell's merge-anchor row/col). Same semantics as the table's whole-grid
# in/out, scoped to one cell. Mirrors workflowParseCellPort in app.js.
_CELL_PORT_RE = re.compile(r"^cell(in|out):(\d+):(\d+)$")


def _cell_port(port):
    """('in'|'out', r, c) for a per-cell table port name, else None."""
    m = _CELL_PORT_RE.match(port or "")
    return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None


def _table_cell_rect(t, ctx, r, c):
    """World rect of table cell (r,c), expanded to its merge region. Mirrors
    the editor's wbTableCellRect. Returns (x, y, w, h, ar, ac, rs, cs)."""
    cols = [float(v or 0) for v in (t.get("cols") or [150, 150, 150])]
    rows = [float(v or 0) for v in (t.get("rows") or [44, 44, 44])]
    ar, ac, rs, cs = r, c, 1, 1
    for m in (t.get("merges") or []):
        try:
            mr, mc = int(m.get("r", 0)), int(m.get("c", 0))
            mrs, mcs = int(m.get("rs", 1)), int(m.get("cs", 1))
        except Exception:  # noqa: BLE001
            continue
        if mr <= r < mr + mrs and mc <= c < mc + mcs:
            ar, ac, rs, cs = mr, mc, mrs, mcs
            break
    tx, ty = _node_pos(t, ctx)
    x = tx + sum(cols[:ac])
    y = ty + sum(rows[:ar])
    w = sum(cols[ac:ac + cs]) or 150.0
    h = sum(rows[ar:ar + rs]) or 44.0
    return x, y, w, h, ar, ac, rs, cs


def _authoring_text(accept) -> str:
    """An accept entry's authoring contract, plus each `authoringIf` add-on whose
    local tool is installed on this machine ({"blender": "..."}). A tool that is
    absent adds nothing, so its instructions never reach the agent."""
    text = (accept or {}).get("authoring") or ""
    extras = (accept or {}).get("authoringIf") or {}
    if text and extras:
        try:
            from . import capabilities
            tools = capabilities._local_tool_availability()
        except Exception:
            tools = {}
        for tool, extra in extras.items():
            if tools.get(tool):
                text += "\n" + extra
    return text


def _resolve_tpl(tpl: str, node, proto_slug: str) -> str:
    return (tpl or "").replace("{prototype}", proto_slug) \
                      .replace("{branch}", proto_slug) \
                      .replace("{variant}", node.get("variant") or "") \
                      .replace("{dsId}", node.get("dsId") or "main") \
                      .replace("{id}", node.get("id") or "")


# ── upstream resolvers: provider node -> context chunk (str) or None ─────────

def _r_text(up, prov, ctx):
    args = prov.get("resolveArgs") or {}
    fields = args.get("fields") or ["text"]
    txt = ""
    for f in fields:
        v = up.get(f)
        if isinstance(v, str) and v.strip():
            txt = v.strip()
            break
    if not txt:
        return None
    suffix = f" ({up.get('kind')})" if args.get("headerKind") else ""
    return f"### {_label(up)}{suffix}\n{txt}"


def _r_folder(up, prov, ctx):
    rel = (up.get("path") or "").lstrip("/")
    try:
        fp = ctx["safe_join"](ctx["project_root"], rel)
    except ValueError:
        return None
    if os.path.isfile(fp):
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                return f"### {_label(up)} (file: {rel})\n{fh.read()}"
        except OSError:
            return None
    return None


def _r_webfetch(up, prov, ctx):
    web_url = str(up.get("url") or "").strip()
    if not re.match(r"^https?://", web_url, re.I):
        return None
    cap = (prov.get("resolveArgs") or {}).get("cap", 16000)
    try:
        page = ctx["web_fetch"](web_url)
        title, text = ctx["web_extract_text"](page["body"], cap=cap)
        head = f"### {_label(up)} (web page: {web_url}" + (f" - {title}" if title else "") + ")"
        return head + "\n" + (text or "(no readable text)")
    except Exception as e:  # noqa: BLE001 - degrade to a note, never block the run
        return f"### {_label(up)} (web page: {web_url})\n(unreachable: {e})"


def _r_baked(up, prov, ctx):
    """A baked container (composer / vector / spline / formatted-text) wired
    directly into an agent. Contributes its baked artifact as context - this
    closes the gap where wiring one of these straight into an agent gave the
    running agent nothing."""
    kind = up.get("kind")
    bp = (up.get("bakedPath") or "").lstrip("/")
    if not bp:
        return (f"### {_label(up)} ({kind})\n"
                "(not baked yet - click Bake on this node so its content is "
                "written to disk and available here. No content until then.)")
    try:
        fp = ctx["safe_join"](ctx["project_root"], bp)
    except ValueError:
        return None
    if not os.path.isfile(fp):
        return f"### {_label(up)} ({kind}: {bp})\n(baked file missing on disk)"
    if os.path.splitext(bp)[1].lower() in (".mp4", ".mov", ".webm", ".glb", ".wav", ".mp3", ".otf", ".png", ".jpg", ".webp"):
        return f"### {_label(up)} ({kind}, baked media: {bp})"
    try:
        with open(fp, "r", encoding="utf-8", errors="replace") as fh:
            return f"### {_label(up)} ({kind}, baked: {bp})\n{fh.read()}"
    except OSError:
        return None


def _r_asset(up, prov, ctx):
    path = (up.get("path") or "").strip()
    if not path:
        return None
    ak = up.get("assetKind") or "file"
    return f"### {_label(up)} (asset)\nFile: {path} ({ak})"


def _r_typed(up, prov, ctx):
    flavor = (prov.get("resolveArgs") or {}).get("flavor")
    if flavor == "palette":
        sw = ", ".join(f"{s.get('name')}={s.get('value')}"
                       for s in (up.get("swatches") or []) if isinstance(s, dict))
        return f"### {_label(up)} (color palette)\n{sw}" if sw else None
    if flavor == "typography":
        lv = ", ".join(f"{l.get('name')} {l.get('size')}px/{l.get('weight')}"
                       for l in (up.get("levels") or []) if isinstance(l, dict))
        head = f"### {_label(up)} (typography)\nsans={up.get('fontFamily') or ''}, mono={up.get('monoFamily') or ''}"
        return head + (f". Scale: {lv}" if lv else "")
    # Composable source nodes (effect / position / trigger / layer / number):
    # source is the human-authored payload; spec is the compiled strict host
    # contract. A `number` is a value source wired into another block's param.
    if flavor in ("effect", "position", "trigger", "layer", "number"):
        spec = up.get("spec")
        try:
            body = json.dumps(spec, ensure_ascii=False) if spec is not None else "{}"
        except (TypeError, ValueError):
            body = "{}"
        source = up.get("source")
        if isinstance(source, str) and source.strip():
            return f"### {_label(up)} ({flavor} source)\n```js\n{source.strip()}\n```\nCompiled spec:\n{body}"
        return f"### {_label(up)} ({flavor} compiled spec)\n{body}"
    return None


def _r_dsref(up, prov, ctx):
    ds_ref = up.get("dsId") or "main"
    fonts = [f["family"] for f in ctx["list_local_fonts"](ctx["project_root"]) if f.get("ds") == ds_ref]
    line = f"id={ds_ref}"
    if fonts:
        line += f". Local uploaded fonts (PREFER these): {', '.join(fonts)}"
    return f"### {_label(up)} (design system reference)\n{line}"


def _section_line(cn, ctx):
    """One bullet for a node contained inside a section frame. Faithful port of
    the legacy inline section walk - formatting kept byte-for-byte."""
    ck = cn.get("kind")
    clabel = cn.get("title") or cn.get("name") or cn.get("id")
    if ck in ("prompt", "skill"):
        ctxt = ((cn.get("output") if ck == "skill" else None) or cn.get("text") or "")
        ctxt = ctxt.strip() if isinstance(ctxt, str) else ""
        return f"- {clabel}:\n{ctxt}" if ctxt else None
    if ck == "color-palette":
        sw = ", ".join(f"{s.get('name')}={s.get('value')}"
                       for s in (cn.get("swatches") or []) if isinstance(s, dict))
        return f"- color palette '{clabel}': {sw}" if sw else None
    if ck == "typography":
        lv = ", ".join(f"{l.get('name')} {l.get('size')}px/{l.get('weight')}"
                       for l in (cn.get("levels") or []) if isinstance(l, dict))
        return (f"- typography '{clabel}': sans={cn.get('fontFamily') or ''}, "
                f"mono={cn.get('monoFamily') or ''}" + (f". Scale: {lv}" if lv else ""))
    if ck == "asset" and str(cn.get("path") or "").startswith("source/"):
        return f"- asset ({cn.get('assetKind') or 'file'}): {cn.get('path')}"
    if ck == "design-system":
        ds_ref = cn.get("dsId") or "main"
        fonts = [f["family"] for f in ctx["list_local_fonts"](ctx["project_root"]) if f.get("ds") == ds_ref]
        return ("- design system reference: id=" + ds_ref
                + (f". Local uploaded fonts (PREFER these): {', '.join(fonts)}" if fonts else ""))
    if ck == "folder" and str(cn.get("path") or "").strip():
        return f"- folder: {cn.get('path')}"
    return None


def _ctx_layout(ctx):
    """Per-machine node positions from the gitignored viewport sidecar. Node
    x/y live in workflow/viewport.json, NOT the synced workflow.json (see
    serve._workflow_save), so section containment must consult this map or every
    node reads as if it sat at the origin. Cached on ctx; read-only."""
    if "_node_layout" in ctx:
        return ctx["_node_layout"]
    layout = {}
    try:
        vp = os.path.join(ctx.get("project_root") or "", "workflow", "viewport.json")
        if os.path.isfile(vp):
            with open(vp, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("layout"), dict):
                layout = d["layout"]
    except Exception:
        layout = {}
    ctx["_node_layout"] = layout
    return layout


def _node_pos(node, ctx):
    """(x, y) for a node: its own x/y (a fresh agent node), else the sidecar
    layout, else 0. Non-mutating."""
    x = node.get("x"); y = node.get("y")
    if x is None or y is None:
        lp = _ctx_layout(ctx).get(node.get("id"))
        if isinstance(lp, dict):
            if x is None: x = lp.get("x")
            if y is None: y = lp.get("y")
    def _f(v):
        try: return float(v if v not in (None, "") else 0)
        except Exception: return 0.0
    return _f(x), _f(y)


def _r_section(up, prov, ctx):
    """A section frame wired upstream: the combination of every node whose
    CENTER sits inside the frame rect (same containment rule as the editor's
    group-drag). A TABLE rides the same resolver; when the edge leaves a
    per-cell port ("cellout:r:c", stashed on ctx["edge_from_port"]) the walk
    narrows to that one (merged) cell - cell BINDING (obj["cell"]) is
    authoritative for bound content, geometry is the fallback."""
    wf = ctx["wf"]
    cell = _cell_port(ctx.get("edge_from_port") or "") if up.get("kind") == "table" else None
    if cell:
        _dir, _cr, _cc = cell
        sx0, sy0, _cw, _ch, ar, ac, rs, cs = _table_cell_rect(up, ctx, _cr, _cc)
        sx1, sy1 = sx0 + _cw, sy0 + _ch
    else:
        ar = ac = rs = cs = 0
        sx0, sy0 = _node_pos(up, ctx)
        sx1 = sx0 + float(up.get("w") or 880); sy1 = sy0 + float(up.get("h") or 560)

    def _bound_host(obj):
        """Explicit container this object is bound to (sec/cell), or None."""
        sb = obj.get("sec")
        if isinstance(sb, dict) and sb.get("sectionId"):
            return sb.get("sectionId")
        cb = obj.get("cell")
        if isinstance(cb, dict) and cb.get("tableId"):
            return cb.get("tableId")
        return None

    def _member(obj, cx, cy):
        cb = obj.get("cell")
        if cell is not None and isinstance(cb, dict) and cb.get("tableId") == up.get("id"):
            try:
                br, bc = int(cb.get("r") or 0), int(cb.get("c") or 0)
            except Exception:  # noqa: BLE001
                return False
            return ar <= br < ar + rs and ac <= bc < ac + cs
        # Sticky ownership (mirrors the editor): a thing explicitly bound to
        # a container belongs to THAT container - it counts here iff bound to
        # this one, and a thing bound elsewhere never leaks in just because
        # it geometrically overlaps this frame. Unbound things (old projects)
        # keep the legacy center-in-rect rule.
        host = _bound_host(obj)
        if host:
            return host == up.get("id") and cell is None
        return sx0 <= cx <= sx1 and sy0 <= cy <= sy1

    parts = []
    for cn in (wf.get("nodes") or []):
        if not cn or cn.get("id") == up.get("id") or cn.get("kind") == "section":
            continue
        _cx0, _cy0 = _node_pos(cn, ctx)
        cx = _cx0 + float(cn.get("w") or 280) / 2
        cy = _cy0 + float(cn.get("h") or 200) / 2
        if not _member(cn, cx, cy):
            continue
        line = _section_line(cn, ctx)
        if line:
            parts.append(line)
    # Whiteboard text items (sticky notes / textboxes / text labels) live in a
    # separate top-level `wb: []` array, not in `nodes`. Walk them with the same
    # center-in-rect containment so their text flows out of the section too.
    for it in (wf.get("wb") or []):
        if not it or it.get("type") not in ("sticky", "textbox", "text"):
            continue
        cx = float(it.get("x") or 0) + float(it.get("w") or 0) / 2
        cy = float(it.get("y") or 0) + float(it.get("h") or 0) / 2
        if not _member(it, cx, cy):
            continue
        itxt = it.get("text")
        itxt = itxt.strip() if isinstance(itxt, str) else ""
        if itxt:
            label = {"sticky": "sticky note", "textbox": "text box"}.get(it.get("type"), "text")
            parts.append(f"- {label}:\n{itxt}")
    if not parts:
        return None
    if cell:
        return (f"### {_label(up)} - cell {ar + 1},{ac + 1} (table cell - combined contents of this cell)\n"
                + "\n".join(parts))
    return (f"### {_label(up)} (section - combined contents of every node inside)\n"
            + "\n".join(parts))


def _r_custom_app(up, prov, ctx):
    """A custom-app node wired upstream: resolve to whatever its captured OUTPUT
    node produces, by delegating to that inner node's own provider resolver run
    over the embedded subgraph (snapshot semantics - the inner node's bakedPath
    points at a real on-disk file authored when the section was built)."""
    sg = up.get("subgraph") or {}
    io = up.get("io") or {}
    out_id = io.get("outputNodeId")
    if not out_id:
        return None
    out_node = next((n for n in (sg.get("nodes") or [])
                     if n and n.get("id") == out_id), None)
    if not out_node:
        return None
    inner_prov = _pick((_io(out_node).get("provides") or []), "out")
    if not inner_prov:
        return None
    fn = _UP_RESOLVERS.get(inner_prov.get("resolve"))
    if not fn:
        return None
    # Run the inner resolver with the subgraph as its node universe so resolvers
    # that walk peers (e.g. sectionBundle) see the captured nodes, not the canvas.
    inner_ctx = dict(ctx)
    inner_ctx["wf"] = {"nodes": sg.get("nodes") or [], "edges": sg.get("edges") or []}
    return fn(out_node, inner_prov, inner_ctx)


_UP_RESOLVERS = {
    "text": _r_text,
    "folder": _r_folder,
    "webfetch": _r_webfetch,
    "bakedFile": _r_baked,
    "assetFile": _r_asset,
    "typed": _r_typed,
    "dsRef": _r_dsref,
    "sectionBundle": _r_section,
    "customAppOutput": _r_custom_app,
}


# ── public: upstream walk ────────────────────────────────────────────────────

def resolve_upstream(wf, node_id, ctx) -> str:
    """Walk incoming edges and build the agent's <context> blob, keyed on each
    upstream node's io.provides contract."""
    ctx = dict(ctx); ctx["wf"] = wf
    nodes_by_id = ctx["nodes_by_id"]
    chunks = []
    for e in (wf.get("edges") or []):
        to_ref = (e.get("to") or "")
        if to_ref.split(".", 1)[0] != node_id:
            continue
        up = nodes_by_id.get((e.get("from") or "").split(".", 1)[0])
        if not up:
            continue
        prov = _pick((_io(up).get("provides") or []), _edge_port(e.get("from") or ""))
        if not prov:
            continue
        fn = _UP_RESOLVERS.get(prov.get("resolve"))
        if not fn:
            continue
        # The actual from-port rides along so port-scoped resolvers (a table's
        # per-cell "cellout:r:c") can narrow their walk. `_pick` falls back to
        # the first provide for unknown port names, so this is the only way the
        # resolver learns which port the wire really left from.
        ctx["edge_from_port"] = _edge_port(e.get("from") or "")
        chunk = fn(up, prov, ctx)
        if chunk:
            chunks.append(chunk)
    return "\n\n".join(chunks)


# ── downstream instructors: consumer node -> instruction (str) or None ───────

def _section_grid_instr(node_id, dn, ctx, to_port=""):
    """Build the sectionWrite instruction from the declared `authoring` contract
    (single source of truth in registry._SECTION_AUTHORING), injecting the live
    canvas rect + this section's node id. Tables ride the same contract; a wire
    landing on a per-cell port ("cellin:r:c") narrows the rect to that cell and
    adds the cell-binding instruction. Falls back to a minimal line if the
    contract somehow lacks authoring (the import-time check forbids that)."""
    dlabel = _label(dn)
    cell = _cell_port(to_port or "") if dn.get("kind") == "table" else None
    if cell:
        cx, cy, cw, ch, ar, ac, _rs, _cs = _table_cell_rect(dn, ctx, cell[1], cell[2])
        rect = f"“{dlabel}” cell {ar + 1},{ac + 1} - canvas rect x={cx:.0f} y={cy:.0f} w={cw:.0f} h={ch:.0f}"
    else:
        sx, sy = _node_pos(dn, ctx)   # position lives in the sidecar, not workflow.json
        sw = float(dn.get("w") or 880); sh = float(dn.get("h") or 560)
        rect = f"“{dlabel}” - canvas rect x={sx:.0f} y={sy:.0f} w={sw:.0f} h={sh:.0f}"
    accepts = _io(dn).get("accepts") or []
    sw_accept = next((a for a in accepts if a.get("ingest") == "sectionWrite"), None)
    authoring = (sw_accept or {}).get("authoring") or ""
    if authoring:
        out = "- " + authoring.replace("{rect}", rect).replace("{id}", str(node_id))
    else:
        out = (f"- Generate INTO the section frame {rect}. Register each output as an asset node "
               f"inside that rect via POST /__workflow/node/{node_id}/commit addNodes:[…].")
    if cell:
        out += (f"\n  TARGET CELL: this wire lands on ONE table cell. Bind every node you add to it by "
                f"including \"cell\": {{\"tableId\": \"{dn.get('id')}\", \"r\": {ar}, \"c\": {ac}, "
                f"\"ox\": 8, \"oy\": 8}} in each addNodes entry (the editor keeps cell-bound content "
                f"inside its cell), and keep each node's x/y/w/h inside the cell rect. Plain text can "
                f"instead be written as a whiteboard text item bound to the same cell via "
                f"POST /__workflow/wb with {{\"add\":[{{\"type\":\"text\",\"text\":\"…\",\"x\":…,\"y\":…,"
                f"\"w\":…,\"h\":…,\"cell\":{{\"tableId\":\"{dn.get('id')}\",\"r\":{ar},\"c\":{ac},"
                f"\"ox\":6,\"oy\":6}}}}]}}.")
    return out


def resolve_downstream(wf, node_id, node, ctx) -> str:
    """Walk outgoing edges and build the agent's <output-destinations> blob,
    keyed on each downstream node's io.accepts contract."""
    nodes_by_id = ctx["nodes_by_id"]
    proto_slug = ctx.get("proto_slug") or node.get("prototype") or node.get("branch") or "main"
    targets = []
    for e in (wf.get("edges") or []):
        from_ref = (e.get("from") or "")
        if from_ref.split(".", 1)[0] != node_id:
            continue
        dn = nodes_by_id.get((e.get("to") or "").split(".", 1)[0])
        if not dn:
            continue
        dkind = dn.get("kind")
        dlabel = _label(dn)
        dpath = (dn.get("path") or "").lstrip("/")
        accepts = _io(dn).get("accepts") or []

        # Section frame / table grid: generate INTO it (verbatim layout
        # contract). A table's per-cell "cellin:r:c" port narrows the target
        # to that one cell.
        if dkind in ("section", "table"):
            targets.append(_section_grid_instr(node_id, dn, ctx, _edge_port(e.get("to") or "")))
            continue

        # Agent wired INTO a complex node = EDIT it. The agent rewrites the
        # node's canonical JSON, which the editor re-imports live.
        edit = next((a for a in accepts if a.get("ingest") == "editTarget"), None)
        if edit:
            resolved = _resolve_tpl(edit.get("canonical") or "", dn, proto_slug)
            authoring = _authoring_text(edit)
            if authoring:
                # The contract carries the target's schema + production modes, so the
                # agent produces VALID content for this node instead of a generic asset.
                targets.append(
                    f"- WIRED TARGET - the {dkind} node “{dlabel}” (canonical file `{resolved}`).\n  "
                    + _resolve_tpl(authoring, dn, proto_slug))
            else:
                targets.append(
                    f"- EDIT the {dkind} node “{dlabel}”: write its canonical source file "
                    f"`{resolved}` (a JSON document describing the node's contents - read the "
                    f"existing file first, then write the modified JSON back). The editor "
                    f"re-imports this file automatically, so your changes appear live on the "
                    f"canvas. Edit this exact path; do NOT write a sibling file.")
            continue

        # Asset destination: write the file the asset node points at. The
        # assetKind tells the agent what format to produce.
        aw = next((a for a in accepts if a.get("ingest") == "assetWrite"), None)
        if aw and dpath:
            ak = dn.get("assetKind") or "file"
            # Prefer the node's MEDIUM (generating media-model id, e.g. "shader",
            # "viz", "threejs") over the storage assetKind ("html") - many
            # Pathway-B media models all store as html but expect a specific kind
            # of result. mediaModel contract wins; else fall back to assetKind.
            mm = dn.get("mediaModel")
            medium = MEDIA_MODEL_AUTHORING.get(mm) if mm else None
            medium_key = mm if medium else ak
            if not medium:
                medium = ASSET_KIND_AUTHORING.get(ak)
            line = f"- Write your {medium_key} output to `{dpath}` (wired to asset node “{dlabel}”)."
            if medium:
                line += "\n  " + _resolve_tpl(medium, dn, proto_slug)
            targets.append(line)
            continue

        fw = next((a for a in accepts if a.get("ingest") == "folderWrite"), None)
        if fw and dpath:
            targets.append(f"- Write outputs into `{dpath}` (wired to folder node “{dlabel}”).")
            continue

        # Fallback: a downstream kind with a registry outputsRoot expects its
        # inputs there (e.g. design-system, agent per-id drawers).
        try:
            c = kind_contract(dkind, dn.get("id"))
            root = c.get("outputsRoot") if c else None
        except Exception:  # noqa: BLE001
            root = None
        if root:
            targets.append(
                f"- Feed the `{dlabel}` node ({dkind}); it expects its inputs under "
                f"`{_resolve_tpl(root, dn, proto_slug)}`.")

    if not targets:
        return ""
    return ("This node is wired to the following OUTPUT destinations - "
            "write your results there so the canvas reflects them:\n" + "\n".join(targets))

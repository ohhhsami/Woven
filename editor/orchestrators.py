"""editor/orchestrators.py - orchestrator-registry aggregator + enable/disable state.

Single source of truth for "what orchestrators does this app ship, what does each
do, and which are turned on for this project."

Adding a new orchestrator is a single-file operation: drop a
`.claude/agents/<name>.manifest.json` next to its `.md` playbook. This module
walks the directory and auto-discovers it; the daemon's /__orchestrators endpoint
+ the landing-page Orchestrators view pick it up without code changes.

State model:
  • Per-orchestrator default: `defaultEnabled` field in the manifest (almost always true).
  • Per-project override: `<projectRoot>/.orchestrators-disabled.json` lists IDs
    the user has switched off. Empty / missing = all defaults respected.
  • Workspace default: the same file at the workspace root (the landing-page
    toggles). No project reads it at run time; it is COPIED into a project
    when the project is created (seed_project), unless the new-project form
    sent its own pick.
  • `followPlan: true` in a project's file (set at creation) means the
    project's first orchestrator-plan decision rewrites the toggles to the
    families it picked (apply_plan). Later decisions only switch picked
    families back on.

The capabilities preamble (capabilities.capabilities_preamble) consults the
project's disable list when composing the per-spawn system prompt - disabled
orchestrators' hard-rule blocks are omitted, so agents spawned in that project
do NOT see "dispatch this orchestrator FIRST" cues for off orchestrators.

The same list hides an off family's agents from a spawn's agent catalog
(hidden_agents): the orchestrator and the research / component / per-medium
drawers its manifest lists, minus anything an enabled family still dispatches
(its lenses, its collaborators and their drawers).
"""
from __future__ import annotations

import json
import os
import re
from typing import Optional


_HERE          = os.path.dirname(os.path.abspath(__file__))
_PROTOCOL_ROOT = os.path.dirname(_HERE)
_AGENTS_DIR    = os.path.join(_PROTOCOL_ROOT, ".claude", "agents")
_DISABLED_FILE = ".orchestrators-disabled.json"   # per project, at project root


# ── Manifest discovery ───────────────────────────────────────────────────


def _scan_manifests() -> list[dict]:
    """Walk .claude/agents/*.manifest.json and return parsed manifests.

    Manifests are pure data - parse failures are silently skipped so a single
    broken file can't take down the whole registry. The caller can detect
    "missing orchestrator" by absence in the returned list.
    """
    out: list[dict] = []
    if not os.path.isdir(_AGENTS_DIR):
        return out
    for fn in sorted(os.listdir(_AGENTS_DIR)):
        if not fn.endswith(".manifest.json"):
            continue
        path = os.path.join(_AGENTS_DIR, fn)
        try:
            with open(path, "r", encoding="utf-8") as f:
                m = json.load(f)
            if not isinstance(m, dict) or not m.get("id"):
                continue
            out.append(m)
        except (json.JSONDecodeError, OSError):
            continue
    return out


# ── Per-project disable state ────────────────────────────────────────────


def _disabled_path(project_root: Optional[str]) -> Optional[str]:
    if not project_root:
        return None
    return os.path.join(project_root, _DISABLED_FILE)


def _load_state(project_root: Optional[str]) -> dict:
    """The whole file: {"disabled": [...], "followPlan": bool}. Missing or
    unreadable file = nothing disabled, not following a plan."""
    state = {"disabled": [], "followPlan": False}
    p = _disabled_path(project_root)
    if not p or not os.path.isfile(p):
        return state
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return state
    if isinstance(data, dict):
        disabled = data.get("disabled")
        if isinstance(disabled, list):
            state["disabled"] = [str(x) for x in disabled if isinstance(x, (str, int, float))]
        state["followPlan"] = data.get("followPlan") is True
    return state


def load_disabled(project_root: Optional[str]) -> list[str]:
    """Return the list of orchestrator IDs the user has switched off for this
    project. Missing file = empty list."""
    return _load_state(project_root)["disabled"]


def save_disabled(project_root: str, disabled_ids: list[str],
                  follow_plan: Optional[bool] = None) -> None:
    """Atomically persist the disable list to <project_root>/.orchestrators-disabled.json.

    Empty list still writes the file so the toggle state is auditable; callers
    that want to delete the file should remove it explicitly. `follow_plan`
    None keeps the file's current flag."""
    if not project_root:
        raise ValueError("project_root required to save disabled state")
    p = _disabled_path(project_root)
    if not p:
        return
    if follow_plan is None:
        follow_plan = _load_state(project_root)["followPlan"]
    # Dedupe + stringify defensively; preserve order so the UI shows a
    # stable list.
    seen: set = set()
    cleaned: list[str] = []
    for x in disabled_ids:
        s = str(x)
        if s in seen:
            continue
        seen.add(s)
        cleaned.append(s)
    data: dict = {"disabled": cleaned}
    if follow_plan:
        data["followPlan"] = True
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, p)


def set_orchestrator_enabled(project_root: str, orchestrator_id: str, enabled: bool) -> list[str]:
    """Flip one orchestrator's enabled state in the project's disable list.

    Returns the new disable list (sorted alphabetically for caller convenience)."""
    if not orchestrator_id:
        raise ValueError("orchestrator_id required")
    cur = load_disabled(project_root)
    s = set(cur)
    if enabled:
        s.discard(orchestrator_id)
    else:
        s.add(orchestrator_id)
    new_list = sorted(s)
    save_disabled(project_root, new_list)
    return new_list


def _is_plan_family(manifest: dict) -> bool:
    """A family the orchestrator-plan gate can pick. `directionImpact: none`
    ones (publish) never ride a build plan, so neither the new-project pick
    nor a plan decision switches them off."""
    return str(manifest.get("directionImpact") or "fills-slots") != "none"


def seed_project(project_root: str, default_root: Optional[str] = None,
                 enabled_ids=None) -> list[str]:
    """Write a NEW project's toggles. `enabled_ids` is the new-project form's
    pick (a list of ids, or "all"); None copies the workspace default at
    `default_root`. Non-plan families keep the workspace default either way.
    The project follows its first plan decision (followPlan)."""
    default_off = set(load_disabled(default_root))
    picked = None
    if isinstance(enabled_ids, (list, tuple, set)):
        picked = {str(x) for x in enabled_ids}
    disabled = []
    for m in _scan_manifests():
        oid = m.get("id")
        if not oid:
            continue
        if not _is_plan_family(m) or enabled_ids is None:
            off = oid in default_off
        elif picked is None:          # "all"
            off = False
        else:
            off = oid not in picked
        if off:
            disabled.append(oid)
    disabled.sort()
    save_disabled(project_root, disabled, follow_plan=True)
    return disabled


def apply_plan(project_root: str, picked) -> Optional[dict]:
    """Apply an orchestrator-plan decision to the project's toggles.

    While the project follows its plan (its first decision since creation),
    the picked plan families are switched on and every other plan family off;
    the flag is then cleared. After that, a decision only switches its picked
    families back on - a later small-change plan must not switch off what an
    earlier build needed. Returns what changed (ids + labels), or None when
    nothing was written."""
    state = _load_state(project_root)
    by_id = {m["id"]: m for m in _scan_manifests() if m.get("id")}
    chosen = {str(v) for v in (picked or []) if str(v) in by_id}
    cur = set(state["disabled"])
    if state["followPlan"]:
        family = {oid for oid, m in by_id.items() if _is_plan_family(m)}
        new = (cur - family) | (family - chosen)
    else:
        new = cur - chosen
    if new == cur and not state["followPlan"]:
        return None
    save_disabled(project_root, sorted(new), follow_plan=False)

    def items(ids):
        return [{"id": i, "label": by_id[i].get("label") or i}
                for i in sorted(ids) if i in by_id]
    return {
        "followedPlan": state["followPlan"],
        "on":         items(oid for oid, m in by_id.items()
                            if _is_plan_family(m) and oid not in new
                            and m.get("defaultEnabled", True) is not False),
        "turnedOn":   items(cur - new),
        "turnedOff":  items(new - cur),
    }


# ── Public registry ──────────────────────────────────────────────────────


def get_registry(project_root: Optional[str] = None) -> dict:
    """Aggregate every manifest + resolve per-orchestrator enabled state for the
    given project. Returns a structure the /__orchestrators HTTP handler returns
    verbatim.

    Each orchestrator in `orchestrators[]` carries an `enabled` field merging the
    manifest's `defaultEnabled` with the project's disable list - `enabled`
    is False iff the orchestrator is in the disable list (or absent and the
    manifest set defaultEnabled to False)."""
    manifests = _scan_manifests()
    disabled  = set(load_disabled(project_root))

    # v3.13 - per-orchestrator art. A square SVG illustration at
    # editor/orchestrator-art/<id>.svg, served (shared) at
    # /editor/orchestrator-art/<id>.svg. `art` is null when no file exists
    # (e.g. a freshly-added orchestrator) so the landing card shows a
    # placeholder instead of a broken image.
    art_dir = os.path.join(_HERE, "orchestrator-art")

    orchestrators: list[dict] = []
    for m in manifests:
        default_enabled = bool(m.get("defaultEnabled", True))
        is_disabled     = m.get("id") in disabled
        enabled         = default_enabled and not is_disabled
        oid             = m.get("id")
        art_url = None
        if oid and os.path.isfile(os.path.join(art_dir, f"{oid}.svg")):
            art_url = f"/editor/orchestrator-art/{oid}.svg"
        orchestrators.append({
            **m,
            "enabled":        enabled,
            "defaultEnabled": default_enabled,
            "userDisabled":   is_disabled,
            "art":            art_url,
        })

    return {
        "version":       "1",
        "count":         len(orchestrators),
        "disabledIds":   sorted(disabled),
        "orchestrators": orchestrators,
    }


def enabled_orchestrator_ids(project_root: Optional[str] = None) -> set:
    """Cheap helper for capabilities_preamble: which orchestrators' hard-rule
    blocks should be included in the per-spawn system prompt?"""
    reg = get_registry(project_root)
    return {p["id"] for p in reg["orchestrators"] if p.get("enabled")}


# Manifest `dispatches` groups a family owns outright. Lenses are shared by
# every family; collaborators (and hero-3d's `orchestrators`) are other
# families or shared drawers the family calls on, so a family needs them
# without owning them.
_OWNED_GROUPS  = ("research", "components", "drawers")
_NEEDED_GROUPS = ("lenses", "collaborators", "orchestrators")


def _dispatch_names(manifest: dict, groups) -> set:
    d = manifest.get("dispatches") or {}
    out = set()
    for g in groups:
        for name in (d.get(g) or []) if isinstance(d.get(g), list) else []:
            if isinstance(name, str) and name:
                out.add(name)
    return out


def _owned_agents(manifest: dict) -> set:
    return {manifest["id"]} | _dispatch_names(manifest, _OWNED_GROUPS)


def _needed_agents(family_ids, by_id: dict) -> set:
    """Every agent the given families may dispatch: what they own, their
    lenses and collaborators, and - for a collaborator that is itself a
    family - everything that family needs in turn."""
    out, todo, seen = set(), list(family_ids), set()
    while todo:
        oid = todo.pop()
        if oid in seen or oid not in by_id:
            continue
        seen.add(oid)
        m = by_id[oid]
        names = _owned_agents(m) | _dispatch_names(m, _NEEDED_GROUPS)
        out |= names
        todo.extend(n for n in names if n in by_id and n not in seen)
    return out


def hidden_agents(project_root: Optional[str] = None, keep=()) -> list:
    """Agent names a spawn in this project should not list: the agents of
    switched-off families that no switched-on family needs. `keep` names
    agents (or family ids) the spawn runs or works for, e.g. a node's drawer;
    the families owning them count as on for this spawn. No project = none."""
    if not project_root:
        return []
    reg = get_registry(project_root)
    by_id = {p["id"]: p for p in reg["orchestrators"] if p.get("id")}
    keep = {str(k) for k in (keep or ()) if k}
    on = {oid for oid, p in by_id.items()
          if p.get("enabled") or oid in keep or keep & _owned_agents(p)}
    off = set(by_id) - on
    if not off:
        return []
    owned_off = set()
    for oid in off:
        owned_off |= _owned_agents(by_id[oid])
    return sorted(owned_off - _needed_agents(on, by_id) - keep)


def kept_for(project_root: Optional[str] = None) -> dict:
    """{switched-off family id: labels of the switched-on families that still
    dispatch it}, for the families hidden_agents has to leave listed."""
    reg = get_registry(project_root)
    by_id = {p["id"]: p for p in reg["orchestrators"] if p.get("id")}
    on = [oid for oid, p in by_id.items() if p.get("enabled")]
    out: dict = {}
    for oid, p in by_id.items():
        if p.get("enabled"):
            continue
        users = sorted((by_id[o].get("label") or o) for o in on
                       if o != oid and oid in _needed_agents([o], by_id))
        if users:
            out[oid] = users
    return out


def direction_impact_map() -> dict:
    """Map every orchestrator id -> its manifest `directionImpact`.

    The archetype classifier the pipeline reconciler consults. Values seen in
    the manifests: `owns-surface` (embeds a self-contained full-feel runtime -
    game / sim / motion / narrative / scrapbook / scene-3d / interactive-media),
    `sets-direction` (art-director, pre-build), `fills-slots` /
    `imposes-register` (page-build enrichers), `none`. An orchestrator with no
    declared impact defaults to `fills-slots` (a page enricher - the safe,
    non-archetype-claiming assumption). Read from the manifests so the taxonomy
    can't drift out of sync with a hardcoded list in serve.py."""
    out: dict = {}
    for m in _scan_manifests():
        oid = m.get("id")
        if oid:
            out[oid] = str(m.get("directionImpact") or "fills-slots")
    return out


def render_layer_map() -> dict:
    """Map orchestrator id -> the owns-surface HOST families it can fold into
    as a subordinate render layer (manifest `renderLayerFor`).

    Consulted by the pipeline reconciler: an owns-surface picked ALONGSIDE one
    of its declared hosts (e.g. scene-3d next to narrative-experience) is an
    ESCALATION of that host's scene, not a second whole-app - so it must fold
    into the host instead of demoting the host out of the `whole` resolution.
    Only ids that declare the field appear in the map."""
    out: dict = {}
    for m in _scan_manifests():
        oid = m.get("id")
        hosts = m.get("renderLayerFor")
        if oid and isinstance(hosts, list):
            out[oid] = [str(h) for h in hosts if isinstance(h, str) and h]
    return out

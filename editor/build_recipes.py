"""Execution recipes for newly locked plans. Old ledgers keep their original steps."""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

VERSION = 2
GUIDE = "docs/agents/compact-build.md"
# Display name, slot field, runtime directory, host attribute, container kind.
SURFACES = {
    "simulation": ("Simulation", "simId", "simulations", "data-sim", "simulation"),
    "interactive-media": ("Interactive media", "imId", "interactives", "data-im", "interactive-media"),
    "narrative-experience": ("Narrative experience", "nxId", "narratives", "data-nx", "narrative-experience"),
    "scene-3d": ("Scene 3D", "sceneId", "scene3d", "data-scene3d", "scene-3d"),
    "hero-3d": ("Hero 3D", "sceneId", "scene3d", "data-scene3d", "scene-3d"),
}

# The procedure is loaded only for the approved phase. A named stage with a
# decision remains a user-visible checkpoint across restart.
TASKS = {
    "art-director": ("Art direction", "direction", "Prepare and inspect plates, preserve the selected plate and its contract revision."),
    "visual": ("Visual assets", "assets", "Build one inventory. Reuse references and draft checkpoints. Run operations for approved slots."),
    "photography": ("Photography", "asset-style", "Check portrait coverage and prepare style, lens, lighting and references for the photo operation."),
    "illustration": ("Illustration", "asset-style", "Preserve role, line, color, negatives and the selected composition or subject reference."),
    "shader": ("Shader", "asset-style", "Validate source, filter and unifier order. Retain editable fxStack or the prototype shader."),
    "creative-visual": ("Editorial composition", "page", "Group selected promotions on the host and preserve accessible text and exposed asset bindings."),
    "material": ("Material fidelity", "page", "Group object materials by owner. Apply a frame-wide effect once and retain interactive controls."),
    "scrapbook-experience": ("Scrapbook", "costed-page", "Build the real host page from the approved inventory, including cutouts, lettering, hit targets and requested motion."),
    "interactive-polish": ("Interactive polish", "page", "Inspect selected host sites and integrate useful effects once. An empty site list is valid."),
    "motion-studio": ("Motion studio", "motion", "Storyboard and inspect concept plates, then produce each approved scene and integrate motion with the specified scroll drive."),
    "sound": ("Sound", "sound", "Approve cast, script, cost and bindings. Produce decodable assets or the selected plan-only synth descriptors."),
    "voice-interaction": ("Voice interaction", "voice", "Approve triggers and cost, integrate speech and mic controls with the existing voice helper and share restrictions."),
    "app-node": ("App nodes", "graph", "Author editable canonical files and named ports. Verify the mounted bake or the selected PNG or MP4 draft."),
    "publish": ("Publish", "publish", "Resume the per-prototype publish.json, honor the selected account, domain, data and deployment approvals."),
}

# A build step is ordinary work. A gate records a user's choice. A QA row
# records independently sourced evidence.
STAGES = {
    "surface": [("build", "Build the surface and integrate its host", "build"), ("gate-final", "Exercise and review the host", "qa")],
    "direction": [("plate", "Prepare design plates", "build"), ("gate-plate", "Select the direction", "gate"), ("contract", "Publish selected references and contract", "build")],
    "assets": [("assets", "Prepare and produce approved assets", "build"), ("qa-render", "Verify generated outputs", "qa")],
    "asset-style": [("enrich", "Record selected style and references on the asset", "gate")],
    "page": [("build", "Integrate the selected changes on the page", "build"), ("gate-final", "Review affected host states", "qa")],
    "costed-page": [("gate-cost", "Approve the inventory and budget", "gate"), ("build", "Compose and wire the host page", "build"), ("gate-final", "Review the host page", "qa")],
    "motion": [("plates", "Design storyboard and concept plates", "build"), ("gate-plate", "Approve the plates for production", "gate"), ("build", "Produce and integrate approved scenes", "build"), ("gate-final", "Review motion in the host", "qa")],
    "sound": [("gate-cost", "Choose production or plan-only", "gate"), ("build", "Produce and bind the selected soundscape", "build"), ("gate-final", "Verify the selected audio deliverable", "qa")],
    "voice": [("gate-design", "Approve runtime voice design and cost", "gate"), ("build", "Connect speech, listening and fallbacks", "build"), ("gate-final", "Exercise runtime voice and share settings", "qa")],
    "graph": [("build", "Author and wire the editable graph", "build"), ("gate-final", "Verify the mounted output", "qa")],
    "publish": [("gate-target", "Confirm account, scope and domain", "gate"), ("build", "Resume the approved deployment", "build"), ("gate-final", "Verify the published result", "qa")],
}


def phase(orchestrator):
    suffix = "-orchestrator"
    if not orchestrator.endswith(suffix):
        return None
    family = orchestrator[:-len(suffix)]
    if family in SURFACES:
        title, mode, instruction = SURFACES[family][0], "surface", "Scaffold one owner for each bound surface using /__workflow/surface."
    elif family == "game-experience":
        title, mode, instruction = "Game experience", "surface", "Use the game builder and its independent playthrough."
    elif family in TASKS:
        title, mode, instruction = TASKS[family]
    else:
        return None
    return {
        "id": orchestrator, "orchestrator": orchestrator, "title": title, "recipeVersion": VERSION,
        "execution": {"owner": mode, "procedure": GUIDE, "instruction": instruction},
        "steps": [{"id": key, "title": label, "kind": kind, "status": "pending"} for key, label, kind in STAGES[mode]],
    }


class _Mounts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.frames = []

    def handle_starttag(self, tag, attrs):
        if tag == "iframe":
            self.frames.append(dict(attrs))


def surface_graph(project, plan, body):
    """Prepare an idempotent scaffold. Only the caller writes, via locked append."""
    if not isinstance(body, dict) or not isinstance(plan, dict):
        raise ValueError("A locked plan and surface request are required")
    family = body.get("family")
    if not isinstance(family, str) or family not in SURFACES:
        raise ValueError("Choose a supported surface family")
    prototype, slot = body.get("prototype"), body.get("slotId")
    if not all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", v) for v in (prototype, slot)):
        raise ValueError("Invalid prototype or slot ID")
    phase_id = family + "-orchestrator"
    active = next((p for p in plan.get("phases", []) if p.get("id") == phase_id), {})
    if not body.get("planId") or plan.get("planId") != body["planId"]:
        raise ValueError("The plan has changed. Reload the approved plan")
    if active.get("recipeVersion") != VERSION or active.get("deferred") or plan.get("reconciliation", {}).get("required"):
        raise ValueError("This surface requires an active, resolved compact plan phase")
    page = body.get("hostPage")
    root = Path(project).resolve()
    base = root / "source" / prototype
    if not isinstance(page, str) or base.resolve() != base or Path(page).is_absolute():
        raise ValueError("Invalid host page")
    host = (root / page).resolve()
    if base not in host.parents or host.suffix.lower() not in (".html", ".htm") or not host.is_file():
        raise ValueError("Host page must exist under the selected prototype")
    title, field, directory, attribute, kind = SURFACES[family]
    attributes = (attribute, "data-h3d", "data-slot") if family == "hero-3d" else (attribute,)
    parser = _Mounts()
    parser.feed(host.read_text(encoding="utf-8"))
    matches = []
    for frame in parser.frames:
        for name in attributes:
            if frame.get(name) == slot:
                matches.append((name, frame))
                break
    if len(matches) != 1:
        raise ValueError("The host must contain exactly one iframe for this slot")
    attr, frame = matches[0]
    folder = "source/{}/{}/{}".format(prototype, directory, slot)
    runtime = root / folder / "runtime.html"
    if runtime.resolve() != runtime:
        raise ValueError("The runtime must stay in its assigned surface directory")
    if frame.get("src"):
        src = urlsplit(frame["src"])
        path = unquote(src.path)
        destination = root / path.lstrip("/") if path.startswith("/") else host.parent / path
        if src.scheme or src.netloc or destination.resolve() != runtime:
            raise ValueError("The iframe points to a different runtime. Reuse its existing binding")
    key = hashlib.sha256(json.dumps([kind, prototype, slot]).encode()).hexdigest()[:20]
    builder, container, gate = ("surface_build_" + key, "surface_" + key, "surface_review_" + key)
    binding = {"slotFile": host.relative_to(root).as_posix(), "slotSelector": 'iframe[{}="{}"]'.format(attr, slot)}
    common = {"family": family, "slotId": slot, field: slot, "prototype": prototype, "branch": prototype,
              "familyDir": directory, "hostPage": binding["slotFile"], "recipeVersion": VERSION, "planId": plan["planId"],
              "builderNode": builder, "containerNode": container, "gateNode": gate}
    envelope = dict(common, outputDir=folder, runtime=folder + "/runtime.html",
                    researchPath=folder + "/research.md", mount=frame, brief=plan.get("brief", ""))
    def agent(node_id, role, name, procedure):
        return dict(common, id=node_id, kind="agent", name=role, title=name,
                    text=json.dumps(envelope, ensure_ascii=False, indent=2) + "\nRead $TH_PROTOCOL_ROOT/" + procedure)
    nodes = [
        agent(builder, "surface-builder", "Build " + title, ".claude/agents/surface-builder.md"),
        dict(common, id=container, kind=kind, title=title, boundTo=binding, exposedAssets=[], lockedState={}),
        agent(gate, "experience-reviewer", "Review " + title, "docs/agents/surface-review.md"),
    ]
    return {"addNodes": nodes, "addEdges": [{"from": builder + ".out", "to": container + ".runtime"}]}, common


def legacy_owner(nodes, container):
    kinds = {container["kind"]}
    if container["kind"] == "scene-3d":
        kinds.add("hero-3d")
    for node in nodes:
        if node.get("kind") not in kinds:
            continue
        # Legacy containers sometimes omit branch and carry only the host binding.
        if is_surface(node):
            continue
        bound = node.get("boundTo") or {}
        same_project_slot = (node.get("prototype") or node.get("branch")) == container["prototype"]
        same_host = bound.get("slotFile") == container["hostPage"]
        slot_field = SURFACES[container["family"]][1]
        if (same_host or same_project_slot) and (node.get(slot_field) or node.get("heroId")) == container["slotId"]:
            return node
    return None


def scaffold_conflict(nodes, edges, graph, allow_prior_plan=False):
    builder, container, gate = graph["addNodes"]
    expected = {node["id"]: node for node in (builder, container, gate)}
    existing = [node for node in nodes if node.get("id") in expected]
    if legacy_owner(nodes, container):
        return "A saved container already owns this slot. Use its existing graph."
    if not existing:
        return ""
    if len(existing) != len(expected):
        return "Part of this saved surface was removed. Inspect its existing graph."
    for node in existing:
        original = expected[node["id"]]
        if node.get("planId") != original["planId"] and not allow_prior_plan:
            return "This slot belongs to a previous plan"
        for key in ("kind", "slotId", "hostPage", "family", "prototype", "builderNode", "gateNode", "containerNode"):
            if node.get(key) != original[key]:
                return "This slot has an existing build with another binding or plan."
    edge = graph["addEdges"][0]
    incoming = [e.get("from") for e in edges if e.get("to") == edge["to"]]
    actual = next(node for node in existing if node["id"] == container["id"])
    if incoming != [edge["from"]] or actual.get("boundTo") != container["boundTo"]:
        return "This surface was rewired. Use its existing graph."
    return ""


def reuse_surface(nodes, edges, graph, brief):
    """Rebind a complete idle surface after an explicit request to use the saved work."""
    if scaffold_conflict(nodes, edges, graph, allow_prior_plan=True):
        return False
    new = {n["id"]: n for n in graph["addNodes"]}
    saved = [node for node in nodes if node.get("id") in new]
    if len(saved) != 3 or any(n.get("runStatus") == "running" for n in saved):
        return False
    old_ids = {node.get("planId") for node in saved}
    new_id = graph["addNodes"][0]["planId"]
    if len(old_ids) != 1 or new_id in old_ids:
        return False
    for node in saved:
        node["planId"] = new_id
        if node.get("kind") == "agent":
            # Keep the editable node brief verbatim. The dispatcher appends the
            # current plan separately so a previous plan's request cannot win.
            node["activeSurfaceBrief"] = brief
        for key in ("outputs", "runError", "runId", "runRunId"):
            node.pop(key, None)
        node["runStatus"] = "queued"
    return True


def is_surface(node):
    return node.get("recipeVersion") == VERSION and node.get("family") in SURFACES and bool(node.get("builderNode"))


def runtime_path(node):
    return Path("source", node["prototype"], SURFACES[node["family"]][2], node["slotId"], "runtime.html")


def built(node):
    return (node.get("runStatus") == "done" and bool(node.get("runId"))
            and node.get("outputs", {}).get("builderRunId") == node["runId"])


def reviewed(node, run_id, review_id):
    outputs = node.get("outputs") or {}
    return (node.get("runStatus") == "done" and outputs.get("builderRunId") == run_id
            and bool(review_id) and outputs.get("reviewRunId") == review_id
            and outputs.get("lensVerdict") == "pass" and outputs.get("reviewer") == "pass"
            and bool(outputs.get("qaReport")))


def commit_problem(project, node, nodes, outputs):
    """Require the current attempt on the POST itself, before staging or merging."""
    if not is_surface(node):
        return None
    attempt = outputs.get("builderRunId")
    builder = nodes.get(node["builderNode"], {})
    if not attempt or attempt != builder.get("runId"):
        return "The surface commit must identify the current builder attempt"
    runtime = runtime_path(node)
    if node["id"] == builder["id"]:
        if outputs.get("runtime") != runtime.as_posix():
            return "The builder must commit its bound runtime path"
        return None
    gate = nodes.get(node["gateNode"], {})
    if (not built(builder) or gate.get("runStatus") not in ("running", "done")
            or gate.get("reviewingBuilderRunId") != attempt or not gate.get("runId")
            or outputs.get("reviewRunId") != gate["runId"]):
        return "Review evidence belongs to another builder or review attempt"
    if outputs.get("lensVerdict") != "pass" or outputs.get("reviewer") != "pass":
        return "Surface completion requires an independent reviewer pass"
    if not re.fullmatch(r"[A-Za-z0-9_-]+", attempt):
        return "Invalid builder attempt"
    report = runtime.parent / "review-evidence" / (attempt + ".json")
    if outputs.get("qaReport") != report.as_posix():
        return "The QA report must identify this surface and builder attempt"
    try:
        qa = json.loads((Path(project) / report).read_text(encoding="utf-8"))
        quality = Path(project) / "source" / node["prototype"] / "QUALITY_REPORT.json"
        entries = json.loads(quality.read_text(encoding="utf-8"))["verdicts"]
        cases = qa["cases"]
        if not cases or qa["verdict"] != "pass" or not all(case["verdict"] == "pass" for case in cases):
            return "Surface QA must include passing executable cases"
        target = runtime.relative_to("source").as_posix()
        if qa.get("page") not in (target, runtime.as_posix()):
            return "Surface QA must exercise the bound runtime"
        matching = [v for v in entries if v.get("componentId") == node["slotId"] and v.get("lens") == "reviewer"
                    and v.get("builderRunId") == attempt and v.get("reviewRunId") == gate["runId"]]
        if not matching or matching[-1].get("verdict") != "pass":
            return "The current independent review is missing or failed"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "Surface QA and reviewer evidence must exist and be readable"
    return None


def refresh_progress(manifest, nodes):
    """Project current graph attempts onto compact rows, including after restart."""
    for phase_ in manifest.get("phases", []):
        family = phase_.get("id", "").removesuffix("-orchestrator")
        if family not in SURFACES or phase_.get("recipeVersion") != VERSION or phase_.get("deferred"):
            continue
        owners = [n for n in nodes.values() if is_surface(n) and n.get("planId") == manifest.get("planId")
                  and n.get("family") == family and n.get("id") == n["builderNode"]]
        # Include registered IDs whose nodes the user later removed.
        expected = set(phase_.get("surfaceNodes", [])) | {o["id"] for o in owners}
        all_built = bool(expected) and all(built(nodes.get(i, {})) for i in expected)
        all_reviewed = all_built
        for owner in owners:
            gate = nodes.get(owner["gateNode"], {})
            for member in (gate, nodes.get(owner["containerNode"], {})):
                all_reviewed = all_reviewed and reviewed(member, owner.get("runId"), gate.get("runId"))
        for step in phase_.get("steps", []):
            done = all_built if step["id"] == "build" else all_reviewed
            if done:
                step["status"] = "done"
                if step["id"] == "gate-final":
                    step.update(verdict="pass", verdictBy="experience-reviewer", selfIssued=False)
            elif step["status"] == "done":
                step["status"] = "pending"
                for key in ("verdict", "verdictBy", "selfIssued"):
                    step.pop(key, None)


def start_attempt(workflow, node):
    """Clear prior evidence when the owner or gate is run again."""
    if not is_surface(node):
        return
    if node["id"] == node["gateNode"]:
        builder = next((n for n in workflow["nodes"] if n.get("id") == node["builderNode"]), {})
        node["reviewingBuilderRunId"] = builder.get("runId")
    ids = {node["gateNode"], node["containerNode"], node["id"]}
    for member in workflow.get("nodes", []):
        if member.get("id") not in ids:
            continue
        member.pop("outputs", None)
        if member["id"] != node["id"]:
            member["runStatus"] = "queued"
            for field in ("runError", "runId", "runRunId", "reviewingBuilderRunId"):
                member.pop(field, None)


def record_checks(project, builder, attempt, page, report, write_json):
    if (not is_surface(builder) or builder.get("id") != builder["builderNode"]
            or not built(builder) or builder["runId"] != attempt
            or not re.fullmatch(r"[A-Za-z0-9_-]+", attempt or "")):
        return None
    runtime = runtime_path(builder)
    if page != runtime.as_posix():
        return None
    rel = runtime.parent / "review-evidence" / (attempt + ".json")
    root = Path(project).resolve()
    target = root / rel
    if target.resolve() != target:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    write_json(str(target), {"verdict": report.get("verdict"), "page": page,
                             "cases": [{"id": c.get("id"), "verdict": c.get("verdict")}
                                       for c in (report.get("cases") or [])]})
    return rel.as_posix()

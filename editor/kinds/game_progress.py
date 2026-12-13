"""Game gate evidence and progress for version 2 pipeline ledgers."""
import json
import re
from pathlib import Path

PHASE = "game-experience-orchestrator"


def read_json(path):
    try:
        with open(path, encoding="utf-8") as source:
            value = json.load(source)
        if not isinstance(value, dict):
            raise ValueError("expected an object in " + str(path))
        return value
    except FileNotFoundError:
        return {}


def compact_phase(manifest):
    return next((p for p in manifest.get("phases", []) if p.get("id") == PHASE
                 and p.get("recipeVersion") == 2), None)


def is_builder(node):
    return node.get("kind") == "agent" and str(node.get("id", "")).startswith("game_build_")


def active_phase(manifest, node):
    phase = compact_phase(manifest)
    if phase is None or phase.get("deferred") or (manifest.get("reconciliation") or {}).get("required"):
        return None
    return phase if node.get("planId") == manifest.get("planId") else None


def bind_nodes(project, requested_nodes, by_id):
    """Bind newly requested game graphs through either supported append route."""
    requested_games = [n for n in requested_nodes if isinstance(n, dict)
                       and (is_builder(n) or n.get("kind") == "game-experience")]
    if not requested_games:
        return [], False
    plan = read_json(Path(project) / "pipeline.json")
    phase = compact_phase(plan)
    if phase is None:
        return [], False
    if phase.get("deferred") or (plan.get("reconciliation") or {}).get("required"):
        raise ValueError("resolve the active game phase before adding its slots")
    builders, rebound = [], False
    for requested in requested_games:
        node = by_id.get(requested.get("id"))
        if node is None:
            continue
        slot = requested.get("gameId")
        if not isinstance(slot, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", slot):
            raise ValueError("invalid game slot ID")
        if node.get("kind") != requested.get("kind") or node.get("gameId") != slot:
            raise ValueError("an existing node owns this game ID")
        if any(requested.get(k) and node.get(k) != requested[k] for k in ("branch", "prototype", "boundTo")):
            raise ValueError("this game ID belongs to a different binding")
        if node.get("planId") != plan["planId"]:
            if node.get("runStatus") == "running":
                raise ValueError("wait for this game run before changing its plan")
            node["planId"] = plan["planId"]
            rebound = True
        if is_builder(node):
            builders.append(node)
    return builders, rebound


def reset_nodes(builder, nodes):
    """Keep canvas badges aligned with the new attempt while preserving saved versions."""
    if not builder.get("planId"):
        return
    slot = builder.get("gameId")
    builder.pop("outputs", None)
    container = nodes.get("game_" + slot, {})
    if container.get("planId") == builder["planId"]:
        container["runStatus"] = "queued"
        for field in ("lensVerdict", "reviewer", "iterationCount", "builderRunId", "qaReport"):
            (container.get("outputs") or {}).pop(field, None)
    gate = nodes.get("qa_gate_" + slot)
    if gate and gate.get("runStatus") != "running":
        gate["runStatus"] = "queued"
        gate.pop("runError", None)


def register_slots(phase, builders):
    slots = phase.setdefault("slotRuns", {})
    for node in builders:
        slot = node.get("gameId")
        if slot and slot not in slots:
            slots[slot] = {"built": False}
            for step in phase["steps"]:
                step["status"] = "pending"
                for key in ("verdict", "verdictBy", "selfIssued"):
                    step.pop(key, None)


def record_checks(phase, run_id, page, report, report_id):
    """Bind the daemon's actual runtime checks to the slot and attempt it tested."""
    for slot, attempt in phase.get("slotRuns", {}).items():
        if attempt.get("runId") != run_id or not attempt.get("built"):
            continue
        if page != "source/{}/games/{}/runtime.html".format(attempt["branch"], slot):
            continue
        cases = report.get("cases")
        passed = (report.get("exitCode") == 0 and report.get("verdict") == "pass"
                  and isinstance(cases, list) and cases
                  and all(isinstance(c, dict) and c.get("verdict") == "pass" for c in cases))
        attempt["qaReport"] = report_id if passed else None
        if attempt.pop("verdict", None):
            gate = next(s for s in phase["steps"] if s["id"] == "gate-final")
            gate["status"] = "pending"
            for key in ("verdict", "verdictBy", "selfIssued"):
                gate.pop(key, None)
        return True
    return False


def record(phase, node, stage):
    """Return whether the current attempt was updated. Other plans ignore late exits."""
    slot = node.get("gameId") or node["id"].removeprefix("game_build_")
    slots = phase.setdefault("slotRuns", {})
    run_id = node.get("runId") if is_builder(node) else (node.get("outputs") or {}).get("builderRunId")
    if not run_id:
        return False
    if stage == "start":
        slots[slot] = {"runId": run_id, "branch": node.get("prototype") or node.get("branch") or "main",
                       "built": False}
    elif slots.get(slot, {}).get("runId") != run_id:
        return False
    elif stage == "built":
        slots[slot]["built"] = True
    elif stage == "reviewed":
        slots[slot]["verdict"] = node["outputs"]["lensVerdict"]
    else:
        return False
    for step in phase["steps"]:
        if step["id"] == "build":
            step["status"] = "done" if all(v["built"] for v in slots.values()) else "in_progress"
        elif step["id"] == "gate-final":
            if all(v.get("verdict") for v in slots.values()):
                override = any(v["verdict"] == "accept-override" for v in slots.values())
                step.update(status="done", verdict="accept-override" if override else "pass",
                            verdictBy="user" if override else "experience-reviewer", selfIssued=False)
            elif stage == "start":
                step["status"] = "pending"
                for key in ("verdict", "verdictBy", "selfIssued"):
                    step.pop(key, None)
    return True


def evidence_error(node, project_root):
    """The validator also runs from reconciliation and reads only persisted evidence."""
    root = Path(project_root)
    manifest = read_json(root / "pipeline.json")
    phase = active_phase(manifest, node)
    slot = node.get("gameId") or ""
    outputs = node.get("outputs") or {}
    override = outputs.get("lensVerdict") == "accept-override"
    if node.get("planId") and phase is None:
        return "game review belongs to a previous or inactive plan"
    if phase is None and not override:
        return None
    if not isinstance(slot, str) or not re.fullmatch(r"[\w.-]+", slot) or slot in (".", ".."):
        return "gameId is missing or invalid"
    run_id = outputs.get("builderRunId")
    if phase is not None:
        attempt = phase.get("slotRuns", {}).get(slot, {})
        if not run_id or attempt.get("runId") != run_id or not attempt.get("built"):
            return "game gate requires the completed current builderRunId"
    if override:
        keys = (["cp_game_gate_" + run_id] if phase is not None else
                ["cp_game_gate_" + slot, "cp_game-experience_gate_" + slot])
        for key in keys:
            decision = read_json(root / ("DECISION_" + key + ".json"))
            if decision.get("values") == ["accept"]:
                return None
        return "accept-override requires the saved Accept decision for this game attempt"
    branch = attempt["branch"]
    if not re.fullmatch(r"[\w.-]+", branch) or branch in (".", ".."):
        return "invalid game prototype"
    if (not outputs.get("qaReport") or outputs["qaReport"] != attempt.get("qaReport")
            or outputs.get("reviewer") != "pass"):
        return "game gate requires a QA report and independent reviewer pass"
    verdicts = read_json(root / "source" / branch / "QUALITY_REPORT.json").get("verdicts", [])
    reviews = [v for v in verdicts if isinstance(v, dict) and v.get("componentId") == slot
               and v.get("builderRunId") == run_id and v.get("lens") == "reviewer"]
    if not reviews or reviews[-1].get("verdict") != "pass":
        return "the latest reviewer verdict for this slot and builderRunId must pass"
    return None

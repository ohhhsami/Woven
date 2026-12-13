"""Compact pipeline routing, saved graph compatibility and attempt-bound review."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import build_recipes as recipes
import serve


class Recipes(unittest.TestCase):
    def test_every_shipped_orchestrator_has_an_execution_recipe(self):
        guides = (EDITOR.parent / ".claude" / "agents").glob("*-orchestrator.md")
        for guide in guides:
            with self.subTest(guide=guide.stem):
                phase = recipes.phase(guide.stem)
                self.assertTrue((EDITOR.parent / phase["execution"]["procedure"]).is_file())
                self.assertEqual(len(phase["steps"]), len({s["id"] for s in phase["steps"]}))

    def test_version_and_spend_boundaries(self):
        picks = ["motion-studio-orchestrator", "game-experience-orchestrator"]
        old, _ = serve._pipeline_assemble(picks, "section", 1)
        new, _ = serve._pipeline_assemble(picks, "section")
        self.assertNotIn("execution", old[-1])
        self.assertEqual([s["id"] for s in new[-1]["steps"]], ["build", "gate-final"])
        self.assertLess(len(new[-1]["steps"]), len(old[-1]["steps"]))
        motion = next(p for p in new if p["id"] == picks[0])
        self.assertEqual([s["id"] for s in motion["steps"]], ["plates", "gate-plate", "build", "gate-final"])

    def test_final_completion_includes_work_after_plate_approval(self):
        phase = recipes.phase("art-director-orchestrator")
        for step in phase["steps"][:2]:
            step["status"] = "done"
        self.assertEqual(["contract"], [s["stepId"] for s in serve._pipeline_outstanding({"phases": [phase]})])


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.phase = recipes.phase("simulation-orchestrator")
        self.plan = {"planId": "p", "phases": [self.phase]}
        self.body = {"planId": "p", "prototype": "main", "family": "simulation",
                     "hostPage": "source/main/index.html", "slotId": "city"}
        self.host = self.root / self.body["hostPage"]
        self.host.parent.mkdir(parents=True)
        self.host.write_text('<iframe data-sim="city" src="simulations/city/runtime.html"></iframe>')
        self.graph, self.surface = recipes.surface_graph(self.root, self.plan, self.body)
        self.builder, self.container, self.gate = self.graph["addNodes"]
        self.nodes = {n["id"]: n for n in self.graph["addNodes"]}

    def test_host_bindings_and_collisions(self):
        self.host.write_text('<iframe data-sim="city" src="/source/main/simulations/city/runtime.html?v=2"></iframe>')
        graph, _ = recipes.surface_graph(self.root, self.plan, self.body)
        self.assertEqual(graph["addEdges"], self.graph["addEdges"])
        self.assertEqual(self.gate["name"], "experience-reviewer")
        for family, (_, field, directory, attr, kind) in recipes.SURFACES.items():
            with self.subTest(family=family):
                self.host.write_text(f'<iframe {attr}="city" src="{directory}/city/runtime.html"></iframe>')
                phase = recipes.phase(family + "-orchestrator")
                graph, _ = recipes.surface_graph(self.root, dict(self.plan, phases=[phase]), dict(self.body, family=family))
                self.assertEqual(graph["addNodes"][1][field], "city")
                self.assertEqual(graph["addNodes"][1]["kind"], kind)
        self.host.write_text('<iframe data-sim="city" src="wrong.html"></iframe>')
        with self.assertRaises(ValueError):
            recipes.surface_graph(self.root, self.plan, self.body)
        with self.assertRaises(ValueError):
            recipes.surface_graph(self.root, self.plan, dict(self.body, planId="old"))

    def test_handler_rerun_preserves_edits_and_requires_explicit_review(self):
        serve._write_json_atomic(str(self.root / "pipeline.json"), self.plan)
        handler = object.__new__(serve.H)
        handler._reply = lambda code, data: (code, data)
        handler._read_json_body = lambda: self.body
        handler.headers = {}
        qs = {"project": ["fixture"]}
        with patch.object(serve, "resolve_project_root", return_value=str(self.root)):
            status, first = handler._workflow_surface(qs)
            self.assertEqual(status, 200, first)
            self.assertEqual(len(first["addedNodes"]), 3)
            status, retry = handler._workflow_surface(qs)
            self.assertEqual(status, 200, retry)
            self.assertEqual(retry["addedNodes"], [])
            wfpath = self.root / "workflow/workflow.json"
            wf = json.loads(wfpath.read_text())
            wf["edges"].clear()
            serve._write_json_atomic(str(wfpath), wf)
            self.assertEqual(handler._workflow_surface(qs)[0], 409)
            raw = json.dumps({"phaseId": self.phase["id"], "stepId": "gate-final", "status": "done"}).encode()
            handler.headers["Content-Length"] = str(len(raw))
            handler.rfile = io.BytesIO(raw)
            self.assertEqual(handler._pipeline_step(qs)[0], 409)
            self.assertFalse(handler._pipeline_get(qs)[1]["complete"])
        self.assertEqual(json.loads((self.root / "pipeline.json").read_text())["phases"][0]["surfaceNodes"],
                         [self.builder["id"]])

    def test_user_owned_graph_and_removed_nodes(self):
        legacy = {"kind": "simulation", "id": "sim_city", "simId": "city", "branch": "main"}
        self.assertTrue(recipes.scaffold_conflict([legacy], [], self.graph))
        self.assertTrue(recipes.scaffold_conflict([self.gate], [], self.graph))
        self.assertFalse(recipes.scaffold_conflict([], [], self.graph))

    def test_explicit_reuse_between_plans_retains_user_work_and_resets_review(self):
        import copy
        saved = copy.deepcopy(self.graph["addNodes"])
        for node in saved:
            node.update(planId="previous", runStatus="done", outputs={"builderRunId": "stale"})
        saved[0]["text"] = "Keep the user's chosen rainfall model."
        saved[1]["versions"] = [{"versionId": "original"}]
        self.assertTrue(recipes.scaffold_conflict(saved, self.graph["addEdges"], self.graph))
        self.assertFalse(recipes.reuse_surface(saved, [], self.graph, "New request"))
        self.assertTrue(recipes.reuse_surface(saved, self.graph["addEdges"], self.graph, "New request"))
        self.assertEqual(saved[0]["text"], "Keep the user's chosen rainfall model.")
        self.assertEqual(saved[0]["activeSurfaceBrief"], "New request")
        self.assertEqual(saved[1]["versions"], [{"versionId": "original"}])
        self.assertTrue(all(n["runStatus"] == "queued" and "outputs" not in n for n in saved))

    def test_legacy_slot_can_use_its_saved_graph_without_changing_node_history(self):
        plan_path = self.root / "pipeline.json"
        serve._write_json_atomic(str(plan_path), self.plan)
        path = self.root / "workflow/workflow.json"
        path.parent.mkdir()
        legacy = {"kind": "simulation", "id": "sim_city", "simId": "city", "branch": "main",
                  "versions": [{"versionId": "v1"}]}
        path.write_text(json.dumps({"nodes": [legacy], "edges": []}))
        handler = object.__new__(serve.H)
        handler._reply = lambda code, data: (code, data)
        handler._read_json_body = lambda: dict(self.body, reuseSaved=True)
        with patch.object(serve, "resolve_project_root", return_value=str(self.root)):
            code, reply = handler._workflow_surface({"project": ["fixture"]})
        self.assertEqual(code, 200, reply)
        self.assertEqual(reply["containerNode"], "sim_city")
        self.assertEqual(json.loads(path.read_text())["nodes"], [legacy])
        phase = json.loads(plan_path.read_text())["phases"][0]
        self.assertTrue(phase["usesSavedGraph"])
        self.assertEqual(phase["recipeVersion"], 1)
        self.assertNotIn("execution", phase)

    def test_stale_review_and_restart(self):
        runtime = recipes.runtime_path(self.builder).as_posix()
        outputs = {"builderRunId": "build1", "runtime": runtime}
        self.builder.update(runStatus="done", runId="build1", outputs=outputs)
        self.gate.update(runStatus="running", runId="review1")
        recipes.start_attempt({"nodes": list(self.nodes.values())}, self.gate)
        self.assertIsNone(recipes.commit_problem(self.root, self.builder, self.nodes, outputs))
        evidence = dict(builderRunId="build1", reviewRunId="review1", lensVerdict="pass", reviewer="pass")
        evidence["qaReport"] = recipes.record_checks(self.root, self.builder, "build1", runtime,
                {"verdict": "pass", "cases": [{"id": "input", "verdict": "pass"}]}, serve._write_json_atomic)
        self.assertTrue(recipes.commit_problem(self.root, self.container, self.nodes, evidence))
        quality = self.host.parent / "QUALITY_REPORT.json"
        quality.write_text(json.dumps({"verdicts": [{"lens": "reviewer", "componentId": "city",
                    "builderRunId": "build1", "reviewRunId": "review1", "verdict": "pass"}]}))
        self.assertIsNone(recipes.commit_problem(self.root, self.container, self.nodes, evidence))
        for node in [self.gate, self.container]:
            node.update(runStatus="done", outputs=evidence.copy())
        recipes.refresh_progress(self.plan, self.nodes)
        self.assertEqual(self.phase["steps"][-1]["status"], "done")
        self.builder.update(runStatus="running", runId="build2")
        recipes.start_attempt({"nodes": list(self.nodes.values())}, self.builder)
        recipes.refresh_progress(self.plan, self.nodes)
        self.assertEqual(self.phase["steps"][-1]["status"], "pending")
        self.assertTrue(recipes.commit_problem(self.root, self.container, self.nodes, evidence))


if __name__ == "__main__":
    unittest.main()

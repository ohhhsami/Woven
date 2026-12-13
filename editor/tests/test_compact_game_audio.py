"""Regression coverage for game gate provenance, parallel slots, and audio Run."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audio_nodes
import build_recipes
from kinds import game_progress
from kinds.validate import validate_node
import serve


class GameContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.flow = self.root / "workflow/workflow.json"
        self.flow.parent.mkdir()
        self.flow.write_text('{"nodes":[],"edges":[]}')
        self.plan = self.root / "pipeline.json"
        self.plan.write_text(json.dumps({"planId": "plan1", "phases": [build_recipes.phase(game_progress.PHASE)]}))
        self.project = {"project": [self.root.name]}
        self.patch("resolve_project_root", return_value=str(self.root))
        self.patch("_history_bracket", return_value=nullcontext())
        self.patch("_broadcast_workflow_change")
        self.handler = object.__new__(serve.H)
        self.handler.headers = {}
        self.handler._reply = lambda status, payload: (status, payload)
        self.handler._default_prototype_slug = lambda root: "other"
        self.next_id = "run1"
        self.handler._spawn_node_agent = lambda **kwargs: (kwargs["run_id"], None)
        self.nodes = [{"id": "game_build_A", "kind": "agent", "name": "game-builder",
                       "gameId": "A", "branch": "test", "text": "build game A"},
                      {"id": "game_A", "kind": "game-experience", "gameId": "A", "branch": "test"},
                      {"id": "game_build_B", "kind": "agent", "gameId": "B", "branch": "test"}]
        self.payload = {"addNodes": self.nodes, "addEdges": []}
        result = self.handler._workflow_nodes_add_body(str(self.root), self.payload)
        self.assertEqual(result[0], 200, result)

    def patch(self, name, **kwargs):
        patcher = patch.object(serve, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def phase(self):
        return json.loads(self.plan.read_text())["phases"][0]

    def commit(self, node, outputs):
        self.handler._read_json_body = lambda: {"outputs": outputs, "runStatus": "done"}
        return self.handler._workflow_node_commit(self.project, node)

    def begin(self):
        self.handler.rfile = io.BytesIO()
        with patch.object(serve.uuid, "uuid4") as new_id:
            new_id.return_value.hex = self.next_id
            result = self.handler._workflow_node_run(self.project, "game_build_A")
        self.assertEqual(result[0], 200, result)
        return json.loads(self.flow.read_text())["nodes"][0]

    def finish(self, run_id, code=0):
        state = SimpleNamespace(project_root=str(self.root), project_id=self.root.name,
                                workflow_node_id="game_build_A", run_id=run_id, lock=threading.Lock(),
                                jobs={}, chain_rest=[])
        serve._fire_node_completion_hook(state, exit_code=code)

    def test_gate_requires_current_run_checks_and_review(self):
        self.assertEqual(set(self.phase()["slotRuns"]), {"A", "B"})
        builder = self.begin()
        target = self.root / "source/test/games/A"
        target.mkdir(parents=True)
        (target / "research.md").write_text("plan")
        self.assertEqual(self.commit("game_build_A", {"builderRunId": "run1"})[0], 400)
        (target / "test-cases.json").write_text('{"cases":[]}')
        (target / "runtime.html").write_text("<canvas></canvas>")
        self.assertEqual(self.commit("game_build_A", {"builderRunId": "stale"})[0], 409)
        self.assertEqual(self.commit("game_build_A", {"builderRunId": "run1"})[0], 200)
        self.finish(builder["runId"])
        page = "source/test/games/A/runtime.html"
        checks = {"verdict": "pass", "cases": [{"verdict": "pass"}], "exitCode": 0}
        outputs = {"reviewer": "pass", "iterationCount": 1, "lensVerdict": "pass",
                   "builderRunId": "run1", "qaReport": "qa1"}
        serve._record_game_checks(str(self.root), "stale", page, checks, "qa1")
        self.assertEqual(self.commit("game_A", outputs)[0], 400)
        serve._record_game_checks(str(self.root), "run1", page, checks, "qa1")
        self.assertEqual(self.commit("game_A", outputs)[0], 400)
        self.handler._read_json_body = lambda: {"prototype": "test", "entry": {
            "lens": "reviewer", "verdict": "pass", "componentId": "A", "builderRunId": "run1"}}
        self.assertEqual(self.handler._workflow_review(self.project)[0], 200)
        self.assertEqual(self.commit("game_A", outputs)[0], 200)
        self.assertEqual(self.phase()["slotRuns"]["A"]["verdict"], "pass")
        self.assertNotEqual(self.phase()["steps"][1]["status"], "done")  # B is waiting.
        self.next_id = "run2"
        self.begin()
        self.assertNotIn("verdict", self.phase()["slotRuns"]["A"])
        self.assertEqual(self.commit("game_A", outputs)[0], 400)

    def test_fast_exit_and_old_exit_cannot_certify_a_new_attempt(self):
        self.begin()
        self.finish("run1")
        self.assertEqual(json.loads(self.flow.read_text())["nodes"][0]["runStatus"], "error")
        self.assertFalse(self.phase()["slotRuns"]["A"]["built"])
        self.next_id = "run2"
        self.begin()
        self.finish("run1", 1)
        self.assertEqual(json.loads(self.flow.read_text())["nodes"][0]["runStatus"], "running")

    def test_browser_save_can_edit_text_without_reviving_stale_game_results(self):
        self.begin()
        workflow = json.loads(self.flow.read_text())
        builder = workflow["nodes"][0]
        builder.update(runStatus="done", runId="obsolete", outputs={"builderRunId": "obsolete"},
                       text="my edited prompt")
        body = json.dumps(workflow).encode()
        self.handler.rfile = io.BytesIO(body)
        self.handler.headers = {"Content-Length": str(len(body))}
        result = self.handler._workflow_save(self.project)
        self.assertEqual(result[0], 200, result)
        saved = json.loads(self.flow.read_text())["nodes"][0]
        self.assertEqual((saved["runStatus"], saved["runId"], saved["text"]),
                         ("running", "run1", "my edited prompt"))
        self.assertNotIn("outputs", saved)

    def test_acceptance_belongs_to_this_run(self):
        builder = self.begin()
        serve._record_game_progress(str(self.root), builder, "built")
        outputs = {"lensVerdict": "accept-override", "builderRunId": "run1", "iterationCount": 3}
        (self.root / "DECISION_cp_game_gate_A.json").write_text('{"values":["accept"]}')
        self.assertEqual(self.commit("game_A", outputs)[0], 400)
        (self.root / "DECISION_cp_game_gate_run1.json").write_text('{"values":["accept"]}')
        self.assertEqual(self.commit("game_A", outputs)[0], 200)
        self.assertEqual(self.phase()["slotRuns"]["A"]["verdict"], "accept-override")

    def test_saved_graph_reuse_preserves_edits_and_detects_conflicting_binding(self):
        graph = json.loads(self.flow.read_text())
        graph["nodes"][0]["text"] = "changed by user"
        self.flow.write_text(json.dumps(graph))
        plan = json.loads(self.plan.read_text())
        plan["planId"] = "plan2"
        self.plan.write_text(json.dumps(plan))
        result = self.handler._workflow_nodes_add_body(str(self.root), self.payload)
        self.assertEqual(result[0], 200)
        nodes = json.loads(self.flow.read_text())["nodes"]
        self.assertEqual((len(nodes), nodes[0]["text"], nodes[0]["planId"]), (3, "changed by user", "plan2"))
        result = self.handler._workflow_nodes_add_body(str(self.root), {"addNodes": [dict(self.nodes[0], branch="other")]})
        self.assertEqual(result[0], 409)

    def test_legacy_pass_and_shader_kind(self):
        self.plan.unlink()
        container = dict(self.nodes[1], outputs={"lensVerdict": "pass", "iterationCount": 1})
        self.assertEqual(validate_node(container, "commit", str(self.root)), [])
        shader = {"kind": "shader-enrichment", "outputs": {"enrichmentNodes": ["pe_shader_sky"]}}
        self.assertEqual(validate_node(shader, "commit", str(self.root)), [])

    def test_parallel_report_entries(self):
        (self.root / "source/test").mkdir(parents=True)
        def append(i):
            handler = object.__new__(serve.H)
            handler._reply = self.handler._reply
            handler._read_json_body = lambda: {"prototype": "test", "entry": {
                "lens": "reviewer", "componentId": str(i), "verdict": "pass"}}
            return handler._workflow_review(self.project)[0]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(append, range(12))), [200] * 12)
        self.assertEqual(len(json.loads((self.root / "source/test/QUALITY_REPORT.json").read_text())["verdicts"]), 12)

    def test_audio_run_checks_transport_and_latest_wired_prompt(self):
        skill = {"kind": "skill", "id": "snd", "skill": "audio-gen", "model": "elevenlabs/tts",
                 "options": {"voice_id": "selected"}}
        path = "source/test/audio/voice.mp3"
        self.flow.write_text(json.dumps({"nodes": [skill, {"kind": "prompt", "id": "p", "text": "edited script"},
            {"kind": "asset", "id": "a", "path": path}], "edges": [
                {"from": "p.out", "to": "snd.in"}, {"from": "snd.out", "to": "a.in"}]}))
        def fail(*args):
            raise RuntimeError("provider unavailable")
        self.handler._self_api_post = fail
        self.assertEqual(self.handler._workflow_node_run(self.project, "snd")[0], 502)
        self.assertEqual(json.loads(self.flow.read_text())["nodes"][0]["runStatus"], "error")
        def generate(route, body, project):
            self.assertEqual((route, body["prompt"], body["output"], body["options"]["voice_id"]),
                             ("/__asset_generate", "edited script", path, "selected"))
            dest = self.root / path
            dest.parent.mkdir(parents=True)
            dest.write_bytes(bytes.fromhex("fffb9000") + bytes(413))
            return {"ok": True}
        self.handler._self_api_post = generate
        self.assertEqual(self.handler._workflow_node_run(self.project, "snd")[0], 200)
        audio_nodes.check_mp3((self.root / path).read_bytes())
        with self.assertRaises(ValueError):
            audio_nodes.check_mp3(b"ID3")
        with self.assertRaises(ValueError):
            audio_nodes.check_mp3(bytes.fromhex("fffb9000") + bytes(30))

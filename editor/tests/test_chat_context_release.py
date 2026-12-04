"""A saved project chat exercises the readers, gate binding and restart path together."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import context_artifacts as artifacts
import context_policy as policy
import serve


class ChatContextReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = serve.RunState("contextfixture", None, "claude", "main", "freeform",
                                  "Layout review", project_root=str(self.root))
        self.registry = patch.dict(serve.RUNS, {}, clear=True)
        self.registry.start()
        self.addCleanup(self.registry.stop)
        self.run.append("status", {"label": "spawned", "tier": "scoped",
                                   "model": "haiku", "prototype": "atlas", "guards": {"impact": True}})

    def send(self, text, **fields):
        self.run.append("user_message", dict(text=text, **fields))

    def agent(self, kind, **fields):
        self.run.append("agent", dict(type=kind, **fields))

    def endpoint(self, action, qs=None, body=None):
        request = SimpleNamespace(_reply=lambda status, payload: (status, payload),
                                  _read_json_body=lambda: body)
        with patch.object(serve, "resolve_project_root", return_value=str(self.root)):
            return serve.H._run_evidence(request, self.run.run_id, action, qs or {})

    def test_saved_journey_recall_and_late_correction(self):
        picture = self.root / "attachments" / "layout.png"
        picture.parent.mkdir()
        picture.write_bytes(b"first screenshot")
        self.send("Discuss this layout.\n  • attachments/layout.png", mode="normal")
        quoted = "Rejected alternatives: tabs, rail, menu."
        self.agent("text_delta", delta="Rejected alternatives: ")
        self.agent("text_delta", delta="Worker preference: rail.", parentToolUseId="worker-one")
        self.agent("text_delta", delta="tabs, rail, menu.")
        self.agent("text", text=quoted)
        self.agent("status", label="done")
        self.send("Investigate the spacing error", mode="triage")
        self.agent("tool_result", content="ok " * 4000 + "LayoutError: width 317px" + " ok" * 4000,
                   isError=True)
        self.send("Plan the correction", mode="plan")
        manifest = self.root / "plan-splits" / "contextfixture.json"
        manifest.parent.mkdir()
        for i, width in enumerate([317, 420], 1):
            manifest.write_text(json.dumps({"items": [{"title": "Resize", "brief": "Width %s" % width}]}))
            self.agent("text", text='Use %spx. <decision-request id="plan-next-%s">Execute</decision-request>' % (width, i))
            self.agent("status", label="done")
            if i == 1:
                self.send("Show another revision", mode="plan")
        self.send("[decision:plan-next-1] execute", mode="plan")
        status, binding = self.endpoint("plan-revision", {"card": ["plan-next-1"]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads((self.root / binding["path"]).read_text())["items"][0]["brief"], "Width 317")
        self.assertNotEqual(binding["revision"], artifacts.digest(json.loads(manifest.read_text())))
        self.send("Build the approved plan", mode="normal",
                  turnContext={"surface": "canvas", "canvasPost": {"on": True, "annotate": True, "flow": True}})
        self.run.append("worker_brief", {"text": "Resize to 317px and check the detail screen."})
        self.agent("job", jobId="check", qaCheck="visual-qa", status="skipped")
        screens = [{"page": "source/atlas/detail.html", "search": "view=one", "hash": "details",
                    "notes": [{"sel": "#title", "text": "The approved width."}],
                    "flow": [{"sel": "#next", "to": 1, "text": "Continue"}]},
                   {"page": "source/atlas/next.html"}]
        screen = "<updated-screens>" + json.dumps(screens) + "</updated-screens>"
        self.agent("text", text=screen)
        self.agent("status", label="done")
        self.assertEqual(self.run.updated_screens["screens"][0]["hash"], "#details")
        self.assertEqual(self.run.updated_screens["screens"][0]["notes"], screens[0]["notes"])
        self.assertEqual(self.run.updated_screens["screens"][0]["flow"], screens[0]["flow"])
        original = list(self.run.events)
        state, boundary = serve._context_snapshot(self.run)
        self.assertIn("LayoutError: width 317px", state)
        self.assertNotIn("Worker preference", state)
        correction = "Correction during summary: preserve the left margin."
        self.send(correction, queueId="correction1")
        serve._compact_commit(self.run, "Approved a width change.", None, "manual", boundary)
        picture.write_bytes(b"new screenshot")
        saved = serve._rehydrate_run_from_jsonl(self.run.run_id, str(self.root))
        self.assertEqual(saved.events[:len(original)], original)
        self.assertEqual(saved.model, "haiku")
        self.assertEqual(saved.guards["impact"], True)
        self.assertEqual(serve._transcript_from_run_events(saved).count(correction), 1)
        self.assertTrue(serve._already_delivered(saved, "correction1"))
        hit = lambda qs: next(r for r in self.endpoint("recall", qs)[1]["records"] if r["match"])
        self.assertEqual(hit({"q": ["first rejected alternatives"]})["text"], quoted)
        self.assertEqual(hit({"seq": ["3"]})["actor"], "worker-one")
        ref = hit({"seq": ["1"]})["images"]["attachments/layout.png"]
        self.assertEqual((self.root / ref).read_bytes(), b"first screenshot")
        self.assertIn("317px", hit({"q": ["LayoutError"]})["text"])
        self.assertEqual(hit({"seq": ["2"], "detail": ["full"]})["text"], quoted)

    def test_large_rendered_example_and_tool_screenshot_are_retrievable(self):
        import base64
        fence = chr(96) * 3
        example = fence + "html\n" + ("<p>detail</p>" * 400) + "\n" + fence
        self.agent("text", text=example)
        self.send("Compare the screenshot")
        raw = b"fixture pixels"
        self.agent("tool_result", images=[{"mediaType": "image/png", "data": base64.b64encode(raw).decode()}])
        self.agent("text", text="First comparison.")
        self.send("Summarize")
        self.agent("text", text="Comparison complete.")
        text = serve._transcript_from_run_events(self.run)
        self.assertIn("Full example at event 1", text)
        exact = next(row for row in policy.recall(self.run.events, seq=1, full=True) if row["match"])
        self.assertEqual(exact["text"], example)
        screenshot = next(row for row in policy.recall(self.run.events, seq=3) if row["match"])
        self.assertEqual((self.root / next(iter(screenshot["images"].values()))).read_bytes(), raw)

    def test_passive_revision_and_retention(self):
        original = "| Segment | Width |\n|---|---|\n| Card | 317 |"
        self.agent("text", text=original)
        change = {"seq": 1, "revision": hashlib.sha256(original.encode()).hexdigest(),
                  "before": "317", "after": "420"}
        code, revision = self.endpoint("revise-reply", body=change)
        self.assertEqual(code, 200)
        self.assertEqual(self.endpoint("revise-reply", body=dict(change, revision="old"))[0], 409)
        self.send("Apply the edit")
        self.agent("text", text=revision["marker"])
        self.assertIn("Card | 420", serve._transcript_from_run_events(self.run))
        path = artifacts.retain_bytes(self.root, self.run.run_id, b"report", "txt")
        artifacts.retain_references(self.root, "worker2", path)
        artifacts.release_run(self.root, self.run.run_id)
        self.assertTrue((self.root / path).exists())
        artifacts.release_run(self.root, "worker2")
        self.assertFalse((self.root / path).exists())

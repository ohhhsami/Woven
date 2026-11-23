"""What a run does now, for the canvas avatar (editor/run_activity.py)."""
import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_activity as ra  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


class KindTest(unittest.TestCase):
    def test_tool_kinds(self):
        want = {"Read": "read", "Grep": "search", "Glob": "search", "Edit": "write", "Write": "write",
                "Bash": "shell", "WebFetch": "web", "WebSearch": "web", "Agent": "delegate", "Task": "delegate",
                "TodoWrite": "plan", "AskUserQuestion": "plan", "bash": "shell", "apply_patch": "write",
                "SomethingNew": "other", "mcp__sample__list_things": "other",
                "mcp__claude_preview__preview_screenshot": "look"}
        for name, kind in want.items():
            self.assertEqual(ra.tool_kind(name), kind, name)
            self.assertIn(kind, ra.KINDS)
        self.assertEqual(ra.tool_kind("Read", {"file_path": "/p/shot.PNG"}), "look")
        self.assertEqual(ra.tool_kind("Bash", {"command": "cd x && curl -s http://localhost/a"}), "web")
        self.assertEqual(ra.tool_kind("Bash", {"command": "git status"}), "shell")

    def test_agent_kinds(self):
        want = {"visual-verifier": "look", "visual-qa": "look", "woven:visual-verifier": "look",
                "ds-guardian": "ds", "ds-compare": "ds", "craft-lens": "judge", "experience-reviewer": "judge",
                "solution-proposer": "judge", "sim-research-technique": "research", "Explore": "research",
                "visual-orchestrator": "orchestrate", "Plan": "orchestrate", "raster-photo": "image",
                "photography-style-enricher": "image", "vector-icon": "vector", "motion": "motion",
                "lottie": "motion", "video": "motion", "3d": "three-d", "shader": "three-d",
                "particle-gl": "three-d", "s3d-subsystem-author": "three-d", "sound-orchestrator": "orchestrate",
                "soundscape-composer": "sound", "voice-ux-author": "sound", "game-builder": "build",
                "sim-loop-author": "build", "general-purpose": "other", "": "other", None: "other"}
        for name, kind in want.items():
            self.assertEqual(ra.agent_kind(name), kind, name)

    def test_every_shipped_agent_has_a_known_kind(self):
        names = [os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, ".claude", "agents", "*.md"))]
        names = [n for n in names if n == n.lower()]
        if not names:
            self.skipTest("no agent definitions here")
        kinds = {n: ra.agent_kind(n) for n in names}
        for n, k in kinds.items():
            self.assertIn(k, ra.AGENT_KINDS, n)
        # The catch-all is for agents nobody named a kind for, not for most of them.
        self.assertLess(sum(1 for k in kinds.values() if k == "other"), len(names) / 5, kinds)


class FeedTest(unittest.TestCase):
    def test_thread_kind_follows_the_events(self):
        act = ra.new()
        self.assertTrue(ra.feed(act, {"type": "thinking_delta", "delta": "hm"}))
        self.assertFalse(ra.feed(act, {"type": "thinking_delta", "delta": "more"}))
        self.assertEqual(ra.view(act)["kind"], "think")
        ra.feed(act, {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}})
        self.assertEqual(ra.view(act)["kind"], "shell")
        ra.feed(act, {"type": "tool_result", "toolUseId": "t1", "content": "a"})
        self.assertEqual(ra.view(act)["kind"], "think")
        ra.feed(act, {"type": "text_delta", "delta": "Done."})
        self.assertEqual(ra.view(act)["kind"], "talk")
        ra.feed(act, {"type": "status", "label": "done"})
        self.assertEqual(ra.view(act)["kind"], "")

    def test_stream_says_it_first(self):
        act = ra.new()
        start = lambda block, parent=None: {"type": "stream_event", "parent_tool_use_id": parent,
                                            "event": {"type": "content_block_start", "content_block": block}}
        self.assertTrue(ra.stream(act, start({"type": "thinking"})))
        self.assertEqual(act["kind"], "think")
        self.assertTrue(ra.stream(act, start({"type": "tool_use", "name": "Grep", "input": {}})))
        self.assertEqual(act["kind"], "search")
        # A subagent's block is not the thread's.
        self.assertFalse(ra.stream(act, start({"type": "text"}, "t9")))
        self.assertFalse(ra.stream(act, {"type": "stream_event", "event": {"type": "content_block_delta"}}))
        self.assertEqual(act["kind"], "search")

    def test_subagents(self):
        act = ra.new()
        ra.feed(act, {"type": "tool_use", "id": "a1", "name": "Agent",
                      "input": {"subagent_type": "visual-verifier", "description": "look"}})
        ra.feed(act, {"type": "tool_use", "id": "a2", "name": "Task", "input": {"subagent_type": "general-purpose"}})
        v = ra.view(act)
        self.assertEqual(v["kind"], "delegate")
        self.assertEqual([(s["id"], s["type"], s["kind"]) for s in v["subs"]],
                         [("a1", "visual-verifier", "look"), ("a2", "general-purpose", "other")])
        # What a subagent runs is its own act, never the thread's kind.
        self.assertTrue(ra.feed(act, {"type": "tool_use", "id": "x", "name": "Bash", "input": {},
                                      "parentToolUseId": "a2", "sidechain": True}))
        self.assertFalse(ra.feed(act, {"type": "text_delta", "delta": "sub says", "parentToolUseId": "a2", "sidechain": True}))
        v = ra.view(act)
        self.assertEqual((v["kind"], v["subs"][1]["act"]), ("delegate", "shell"))
        # Its call answers: it is gone, and the thread reads the answer.
        ra.feed(act, {"type": "tool_result", "toolUseId": "a1", "content": "pass"})
        v = ra.view(act)
        self.assertEqual(([s["id"] for s in v["subs"]], v["kind"]), (["a2"], "think"))

    def test_background_subagent_lives_while_its_job_does(self):
        act = ra.new()
        ra.feed(act, {"type": "tool_use", "id": "a1", "name": "Agent",
                      "input": {"subagent_type": "ds-guardian", "run_in_background": True}})
        ra.feed(act, {"type": "tool_result", "toolUseId": "a1", "content": "launched in the background"})
        jobs = {"j1": {"toolUseId": "a1", "status": "running"}}
        self.assertEqual([s["id"] for s in ra.view(act, jobs)["subs"]], ["a1"])
        jobs["j1"]["status"] = "completed"
        self.assertEqual(ra.view(act, jobs)["subs"], [])


if __name__ == "__main__":
    unittest.main()

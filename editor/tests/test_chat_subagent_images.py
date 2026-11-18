"""In a Caretaker thread a subagent's image reads keep no base64 in memory or
in the chat JSONL.

A visual-verifier subagent Reading screenshots returns each image as base64 in
its tool_result. Nothing renders a subagent's own results, so persisting them
only grew the Caretaker log to 1.5 GB that every daemon start rescans. Normal
Woven chats keep every image, and so does the thread's own image results. No
CLI or model calls.

Run from editor/: python3 -m unittest tests.test_chat_subagent_images
"""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

_EDITOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _EDITOR)
sys.path.insert(0, os.path.join(_EDITOR, "tools"))
import caretaker  # noqa: E402
import chat_images  # noqa: E402
import serve  # noqa: E402
import slim_chat_log  # noqa: E402

B64 = "iVBORw0KGgo" + "A" * 400_000   # a ~300 KB screenshot read


def _assistant_tool_use(tool_id, parent=None):
    frame = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": tool_id, "name": "Read",
         "input": {"file_path": "/tmp/shot.png"}}]}}
    if parent:
        frame["parent_tool_use_id"] = parent
    return frame


def _user_image_result(tool_id, parent=None):
    frame = {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": tool_id, "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": B64}}]}]}}
    if parent:
        frame["parent_tool_use_id"] = parent
    return frame


class SubagentImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.object(serve, "WORKSPACE_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.st = serve.RunState("si%014d" % 1, None, "claude", "main", "freeform", "Caretaker",
                                 project_root=self.tmp.name)
        self.st.scope, self.st.section = "system", "caretaker"

    def feed(self, frame):
        for ev in serve._normalize_frame("claude", frame):
            self.st.append("agent", ev)

    def log(self):
        path = serve._system_chat_path("caretaker")
        with open(path, encoding="utf-8") as f:
            return path, [json.loads(line) for line in f if line.strip()]

    def results(self):
        _, lines = self.log()
        return [l["data"] for l in lines if l["data"].get("type") == "tool_result"]

    def test_subagent_image_read_persists_a_placeholder_not_the_bytes(self):
        self.feed(_assistant_tool_use("toolu_sub", parent="toolu_agent"))
        self.feed(_user_image_result("toolu_sub", parent="toolu_agent"))
        path, _ = self.log()
        self.assertLess(os.path.getsize(path), 4096, "the log must not carry the screenshot")
        [res] = self.results()
        self.assertNotIn("images", res)
        self.assertTrue(res["sidechain"])
        self.assertEqual(res["parentToolUseId"], "toolu_agent")
        self.assertEqual(res["omittedImages"], [{"mediaType": "image/png", "bytes": len(B64) * 3 // 4}])
        mem = [e["data"] for e in self.st.events if e["data"].get("type") == "tool_result"]
        self.assertNotIn("images", mem[0], "the in-memory event (SSE replay) is slim too")

    def test_untagged_result_of_a_subagent_call_is_slimmed_by_its_call_id(self):
        self.feed(_assistant_tool_use("toolu_sub2", parent="toolu_agent"))
        self.feed(_user_image_result("toolu_sub2"))   # a CLI that leaves the result untagged
        [res] = self.results()
        self.assertNotIn("images", res)
        self.assertEqual(res["omittedImages"][0]["mediaType"], "image/png")

    def test_thread_own_image_read_keeps_its_image(self):
        self.feed(_assistant_tool_use("toolu_main"))
        self.feed(_user_image_result("toolu_main"))
        [res] = self.results()
        self.assertEqual(res["images"], [{"mediaType": "image/png", "data": B64}])
        self.assertNotIn("sidechain", res)
        self.assertNotIn("omittedImages", res)

    def test_worker_transcripts_are_caretaker_too(self):
        self.assertIn(caretaker.WORKER_SECTION, chat_images.CARETAKER_SECTIONS)
        self.st.section = caretaker.WORKER_SECTION
        self.feed(_assistant_tool_use("toolu_w", parent="toolu_agent"))
        self.feed(_user_image_result("toolu_w", parent="toolu_agent"))
        [res] = [e["data"] for e in self.st.events if e["data"].get("type") == "tool_result"]
        self.assertNotIn("images", res)

    def test_normal_chats_keep_subagent_images(self):
        for scope, section in ((None, None), ("system", "design-systems")):
            st = serve.RunState("si%014d" % 2, None, "claude", "main", "freeform", "Chat",
                                project_root=self.tmp.name)
            st.scope, st.section = scope, section
            for frame in (_assistant_tool_use("toolu_n", parent="toolu_agent"),
                          _user_image_result("toolu_n", parent="toolu_agent")):
                for ev in serve._normalize_frame("claude", frame):
                    st.append("agent", ev)
            [res] = [e["data"] for e in st.events if e["data"].get("type") == "tool_result"]
            self.assertEqual(res["images"], [{"mediaType": "image/png", "data": B64}], section)

    def test_slim_log_rehydrates(self):
        self.st.append("status", {"label": "spawned", "agentId": "claude"})
        self.st.append("agent", {"type": "status", "label": "starting", "sessionId": "sess-1"})
        self.feed(_assistant_tool_use("toolu_sub3", parent="toolu_agent"))
        self.feed(_user_image_result("toolu_sub3", parent="toolu_agent"))
        back = serve._rehydrate_system_run(self.st.run_id)
        self.assertIsNotNone(back)
        res = [e["data"] for e in back.events if (e.get("data") or {}).get("type") == "tool_result"]
        self.assertEqual(len(res), 1)
        self.assertIn("omittedImages", res[0])


class SlimLogTests(unittest.TestCase):
    """editor/tools/slim_chat_log.py: an old log gets the same rule, the
    original is never changed or deleted."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.makedirs(os.path.join(self.tmp.name, ".system-chats"))
        self.log = os.path.join(self.tmp.name, ".system-chats", "caretaker.jsonl")
        img = [{"mediaType": "image/png", "data": B64}]
        rows = [
            {"runId": "r1", "data": {"type": "tool_use", "id": "t_sub", "name": "Read", "sidechain": True,
                                     "parentToolUseId": "t_agent"}},
            {"runId": "r1", "data": {"type": "tool_result", "toolUseId": "t_sub", "content": "", "images": img}},
            {"runId": "r1", "data": {"type": "tool_use", "id": "t_main", "name": "Read"}},
            {"runId": "r1", "data": {"type": "tool_result", "toolUseId": "t_main", "content": "", "images": img}},
        ]
        with open(self.log, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.write('{"not json "images"\n')
        with open(self.log, "rb") as f:
            self.original = f.read()

    def test_report_and_write_leave_the_log_alone(self):
        st = chat_images.slim_log(self.log)
        self.assertEqual((st["lines"], st["slimmed"], st["images"]), (5, 1, 1))
        self.assertLess(st["dstBytes"], st["srcBytes"] - 250_000)
        out = self.log + ".slim"
        chat_images.slim_log(self.log, out)
        with open(self.log, "rb") as f:
            self.assertEqual(f.read(), self.original)
        with open(out, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertIn("omittedImages", json.loads(lines[1])["data"])
        self.assertEqual(json.loads(lines[3])["data"]["images"][0]["data"], B64, "the thread's own image stays")
        self.assertEqual(lines[4], '{"not json "images"', "unparseable lines pass through")

    def test_swap_keeps_the_original(self):
        slim_chat_log.main([self.log, "--swap"])
        with open(self.log + ".pre-slim", "rb") as f:
            self.assertEqual(f.read(), self.original)
        self.assertLess(os.path.getsize(self.log), len(self.original) - 250_000)
        self.assertFalse(os.path.exists(self.log + ".slim"))
        with self.assertRaises(SystemExit):
            slim_chat_log.main([self.log, "--swap"])   # never overwrites a kept original

    def test_refuses_a_normal_chat_log(self):
        chat = os.path.join(self.tmp.name, "proj", "editor", "chat.jsonl")
        os.makedirs(os.path.dirname(chat))
        with open(self.log, "rb") as src, open(chat, "wb") as dst:
            dst.write(src.read())
        with self.assertRaises(SystemExit):
            slim_chat_log.main([chat, "--swap"])
        with open(chat, "rb") as f:
            self.assertEqual(f.read(), self.original)
        self.assertEqual(os.listdir(os.path.dirname(chat)), ["chat.jsonl"])


if __name__ == "__main__":
    unittest.main()

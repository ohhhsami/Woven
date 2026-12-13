"""Woven's codex home keeps its own threads, so they never show in the ChatGPT
app's list (it reads ~/.codex). Login and config still come from ~/.codex, and
a thread recorded there before the split is copied in when it resumes."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import codex_hooks
import runtime_drivers
import serve

SID = "0199aaaa-bbbb-cccc-dddd-eeeeffff0000"


class CodexHomeThreads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.home = os.path.join(root, "home")
        self.real = os.path.join(self.home, ".codex")
        self.install = os.path.join(root, "install")
        os.makedirs(os.path.join(self.real, "sessions", "2026", "11", "02"))
        os.makedirs(os.path.join(self.real, "skills"))
        os.makedirs(os.path.join(self.real, "sqlite"))
        os.makedirs(self.install)
        for name in ("auth.json", "state_5.sqlite", "state_5.sqlite-wal",
                     "thread_history_1.sqlite", "session_index.jsonl", "history.jsonl"):
            open(os.path.join(self.real, name), "w").close()
        self.rollout = os.path.join(self.real, "sessions", "2026", "11", "02",
                                    "rollout-2026-11-02T10-00-00-%s.jsonl" % SID)
        with open(self.rollout, "w") as f:
            f.write('{"type":"session_meta"}\n')
        self.woven = os.path.join(self.install, ".codex-home")
        # A link an older build made must go.
        os.makedirs(self.woven)
        os.symlink(os.path.join(self.real, "sessions"), os.path.join(self.woven, "sessions"))
        self.patches = [
            patch.dict(os.environ, {"HOME": self.home, "WOVEN_MACAPP": ""}),
            patch.object(serve, "INSTALL_ROOT", self.install),
            patch.object(serve, "_ensure_harness_settings", lambda: None),
            patch.object(codex_hooks, "ensure_config", lambda *a, **k: None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_threads_stay_private_login_shared(self):
        home = serve._ensure_sanitised_codex_home()
        self.assertEqual(home, self.woven)
        self.assertTrue(os.path.islink(os.path.join(home, "auth.json")))
        for name in ("sessions", "state_5.sqlite", "state_5.sqlite-wal", "thread_history_1.sqlite",
                     "session_index.jsonl", "history.jsonl", "sqlite", "skills"):
            self.assertFalse(os.path.lexists(os.path.join(home, name)), name)

    def test_old_thread_copied_in_on_resume(self):
        home = serve._ensure_sanitised_codex_home()
        self.assertTrue(serve._codex_session_file_exists(SID, {"CODEX_HOME": home}))
        copied = os.path.join(home, os.path.relpath(self.rollout, self.real))
        self.assertTrue(os.path.isfile(copied))
        self.assertFalse(os.path.islink(copied))
        self.assertFalse(serve._codex_session_file_exists("0199ffff-0000-0000-0000-000000000000",
                                                          {"CODEX_HOME": home}))

    def test_other_homes_never_adopt(self):
        guest = os.path.join(self.tmp.name, "guest")
        os.makedirs(guest)
        self.assertFalse(serve._codex_adopt_session(SID, guest))
        self.assertFalse(os.path.exists(os.path.join(guest, "sessions")))

    def test_mac_update_recovers_one_thread_and_survives_next_update(self):
        app = Path(self.install)
        old = app / "v0.1.6" / ".codex-home" / Path(self.rollout).relative_to(self.real)
        old.parent.mkdir(parents=True)
        old.write_text("previous private history")
        old.with_name("other.jsonl").write_text("unrelated")
        current = app / "current"
        (app / "v0.1.7").mkdir()
        current.symlink_to("v0.1.7")
        os.unlink(self.rollout)
        with patch.dict(os.environ, {"WOVEN_MACAPP": "1"}), \
             patch.object(serve, "WOVEN_RUNTIME_DIR", str(Path(self.tmp.name) / "runtime")), \
             patch.object(serve, "INSTALL_ROOT", str(current)):
            home = serve._ensure_sanitised_codex_home()
            self.assertFalse(Path(home).is_relative_to(app))
            self.assertTrue(serve._codex_adopt_session(SID, home))
            copy = Path(home) / Path(self.rollout).relative_to(self.real)
            self.assertEqual(copy.read_text(), "previous private history")
            self.assertFalse(copy.with_name("other.jsonl").exists())
            copy.write_text("continued")
            self.assertEqual(old.read_text(), "previous private history")
            old.unlink()
            current.unlink()
            (app / "v0.1.8").mkdir()
            current.symlink_to("v0.1.8")
            self.assertEqual(serve._ensure_sanitised_codex_home(), home)
            self.assertTrue(serve._codex_adopt_session(SID, home))
            self.assertEqual(copy.read_text(), "continued")


class CodexResume(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = serve.RunState("abcdef123456", None, "codex", "planner",
                                    "planner:art-director-orchestrator", "Planner",
                                    project_id="fixture", project_root=tmp.name)
        self.state.bin_path = "/fake/codex"
        self.state.execution_profile = {"driver": "app-server"}
        self.state.session_id = SID
        self.state.append("worker_brief", {"text": "Prepare the Ludo board"})
        self.state.append("agent", {"type": "text_delta", "delta": "Pick a board"})
        self.handler = object.__new__(serve.H)
        self.handler._reply = lambda status, value: (status, value)
        self.answer = "[decision:art_direction] plate-1"

    def resume(self, error):
        # Exercise the actual driver handshake, stopping just before turn/start.
        methods = []
        def respond(driver, packet):
            method = packet["method"]
            methods.append(method)
            if "id" in packet:
                result = {"thread": {"id": "new-session"}}
                frame = {"error": error} if method == "thread/resume" else {"result": result}
                driver.responses[packet["id"]].put(frame)
        driver = runtime_drivers.CodexDriver
        with patch.object(serve, "_build_child_env", return_value={"CODEX_HOME": self.state.project_root}), \
             patch.object(serve, "_history_open_for_respawn"), patch.object(serve, "_start_chat_readers"), \
             patch.object(serve, "_codex_chat_preamble", return_value="test preamble"), \
             patch.object(serve, "_codex_mcp_spawn_args", return_value=[]), \
             patch.object(serve, "_mcp_servers_for_spawn", return_value={}), \
             patch("subprocess.Popen"), patch.object(driver, "_read"), \
             patch.object(driver, "_write", respond), patch.object(driver, "start") as start:
            status, _ = self.handler._run_resume_codex(self.state, self.state.run_id, self.answer)
        return status, methods, start

    def test_missing_rollout_replays_transcript_and_decision_once(self):
        status, methods, start = self.resume({"code": -32600, "message": "no rollout found for thread id " + SID})
        self.assertEqual(status, 200)
        self.assertEqual(methods.count("thread/resume"), 1)
        self.assertEqual(methods.count("thread/start"), 1)
        start.assert_called_once()
        prompt = start.call_args.args[0]
        self.assertIn("Prepare the Ludo board", prompt)
        self.assertIn("Pick a board", prompt)
        self.assertEqual(prompt.count(self.answer), 1)
        self.assertEqual([e["data"]["text"] for e in self.state.events if e["type"] == "user_message"],
                         [self.answer])
        self.assertIsNone(self.state.session_id)

    def test_other_resume_errors_do_not_duplicate_a_turn(self):
        status, methods, start = self.resume({"code": -32600, "message": "unrelated error"})
        self.assertEqual(status, 502)
        self.assertNotIn("thread/start", methods)
        start.assert_not_called()
        self.assertEqual(self.state.session_id, SID)
        self.assertFalse(any(e["type"] == "user_message" for e in self.state.events))


if __name__ == "__main__":
    unittest.main()

"""Woven's codex home keeps its own threads, so they never show in the ChatGPT
app's list (it reads ~/.codex). Login and config still come from ~/.codex, and
a thread recorded there before the split is copied in when it resumes."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import codex_hooks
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
            patch.dict(os.environ, {"HOME": self.home}),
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


if __name__ == "__main__":
    unittest.main()

"""Delegated QA has a parent result, a temporary session and no top-level chat."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime_drivers
import serve
from tools import cleanup_codex_qa as cleanup


class CodexQaThreads(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.session = "12345678-1234-4321-8765-123456789abc"
        self.parent = self.run_state("parent", "freeform")
        self.qa = self.run_state("check", "planner:visual-qa")
        self.qa.parent_run_id = "parent"
        self.qa.qa_check = "visual QA"
        self.addCleanup(patch.stopall)
        patch.dict(serve.RUNS, {"parent": self.parent, "check": self.qa}, clear=True).start()
        patch.object(serve, "resolve_project_root", return_value=str(self.root)).start()
        patch.object(serve, "_clean_legacy_qa_chats").start()
        self.handler = Mock()
        self.handler._reply.side_effect = lambda status, result: result
        self.parent.append("status", {"label": "spawned"})

    def run_state(self, name, kind):
        return serve.RunState(name, None, "codex", "main", kind, name, project_root=str(self.root))

    def dispatch(self):
        self.qa.append("status", {"label": "planner-dispatched", "type": "visual-qa"})
        self.qa.append("agent", {"type": "status", "label": "starting", "sessionId": self.session})
        serve._notify_bridge_parent(self.qa, "running")

    def test_history_and_cleanup_require_parent_and_result(self):
        self.dispatch()
        standalone = self.run_state("solo", "planner:visual-qa")
        standalone.append("status", {"label": "planner-dispatched", "type": "visual-qa"})
        def ids(view):
            return {row["runId"] for row in serve.H._runs_list(self.handler, view)["runs"]}
        self.assertEqual(ids({"view": ["chats"]}), {"parent", "solo"})
        self.assertIn("check", ids({}))
        self.qa.append("agent", {"type": "text_delta", "delta": "VERIFIED report 123"})
        self.qa.finish(0)
        self.qa.append("planner_output", serve._planner_done_payload(self.qa, "check", "visual-qa", "codex"))
        self.assertEqual(list(cleanup.candidates(self.root)), [])
        serve._notify_bridge_parent(self.qa, "completed")
        self.assertEqual(self.parent.jobs["check"]["result"], "VERIFIED report 123")
        self.assertEqual(list(cleanup.candidates(self.root)), [("check", self.session)])
        with patch.dict(serve.RUNS, {}, clear=True):
            self.assertEqual(ids({"view": ["chats"]}), {"parent", "solo"})
            result = serve.H._dispatch_planner_result(self.handler, {"runId": ["check"]})
            self.assertEqual((result["done"], result["output"]), (True, "VERIFIED report 123"))
        self.qa.append("user_message", {"text": "Continue this chat"})
        self.assertEqual(list(cleanup.candidates(self.root)), [])

    def test_only_single_turn_leaf_can_be_removed(self):
        user = {"type": "userMessage", "content": [{"type": "text", "text": "===== PLANNER SPEC =====\n..."}]}
        turn = {"status": "completed", "items": [user]}
        thread = {"id": self.session, "cwd": str(self.root), "turns": [turn], "status": {"type": "notLoaded"}}
        self.assertTrue(cleanup.disposable(thread, self.session, self.root))
        for change in [{"status": {"type": "active"}}, {"cwd": "/"}, {"id": "wrong"}, {"turns": [turn, turn]},
                       {"turns": [dict(turn, items=[user, {"type": "collabAgentToolCall"}])]}]:
            self.assertFalse(cleanup.disposable(dict(thread, **change), self.session, self.root))

    def test_terminal_error_releases_qa_worker(self):
        self.qa.proc = Mock(spec=runtime_drivers.CodexDriver)
        self.qa.turn_done = True
        with patch.object(serve, "_kill_run_tree") as kill:
            self.qa.append("agent", {"type": "status", "label": "error", "isError": True})
            serve._settle_run_jobs(self.qa)
            kill.assert_not_called()
            self.qa.append("agent", {"type": "status", "label": "error", "isError": True, "turnId": "final"})
            serve._settle_run_jobs(self.qa)
            kill.assert_called_once_with(self.qa)
            self.assertEqual(self.qa.stop_reason, "turn-failed")

    def test_planner_dispatch_marks_only_delegated_qa_as_temporary(self):
        from kinds import capabilities
        patch.object(capabilities, "capabilities_preamble", return_value="").start()
        for name, value in (("_build_child_env", {}), ("_codex_mcp_spawn_args", []),
                            ("_mcp_servers_from_config", {}), ("_compact_config", {}),
                            ("_agent_default_runtime", "codex"), ("detect_agent_bin", "/fake/codex")):
            patch.object(serve, name, return_value=value).start()
        spawn = patch.object(serve, "_spawn_runtime_process", return_value=None).start()
        patch.object(serve, "_start_chat_readers", side_effect=lambda state: state.finish(0)).start()
        for role, parent, expected in (("visual-qa", "parent", True), ("ds-compare", "parent", True),
                                       ("visual-qa", "", False), ("vector-icon", "parent", False)):
            self.handler._read_json_body.return_value = {"type": role, "brief": "Check fixture", "model": "inherit"}
            serve.H._dispatch_planner(self.handler, {"parent": [parent]})
            self.assertEqual(spawn.call_args.kwargs["ephemeral"], expected)

    def test_transports(self):
        argv = ["codex", "exec", "--sandbox", "danger-full-access", "brief"]
        with patch.object(serve, "_mcp_servers_for_spawn", return_value={}), patch("subprocess.Popen") as popen:
            for ephemeral in (False, True):
                serve._spawn_runtime_process("codex", argv, driver_mode="exec", cwd=str(self.root), ephemeral=ephemeral)
                self.assertEqual("--ephemeral" in popen.call_args.args[0], ephemeral)
                self.assertEqual(popen.call_args.args[0][-1], "brief")
            with patch.object(runtime_drivers.CodexDriver, "request",
                              side_effect=[{}, {"thread": {"id": self.session}}]) as request, \
                    patch.object(runtime_drivers.CodexDriver, "start"):
                serve._spawn_runtime_process("codex", argv, driver_mode="app-server", cwd=str(self.root), ephemeral=True)
                self.assertEqual(request.call_args.args[0], "thread/start")
                self.assertTrue(request.call_args.args[1]["ephemeral"])


if __name__ == "__main__":
    unittest.main()

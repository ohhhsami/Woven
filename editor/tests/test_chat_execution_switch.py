"""Switch an existing chat's model/CLI without sending paid model requests."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import serve


class ChatExecutionSwitchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, value in {
            "_compact_config": {}, "detect_agent_bin": "/test/cli",
            "_build_child_env": {}, "_ensure_harness_settings": None,
            "_mcp_config_spawn_args": [], "_agents_plugin_spawn_args": [],
            "_codex_mcp_spawn_args": [], "_chat_system_prompt": "PROJECT RULES",
            "_codex_chat_preamble": "PROJECT RULES", "_history_open_for_respawn": None,
        }.items():
            p = patch.object(serve, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(serve, "_mode_send", side_effect=lambda s, text, *args: (text, {}))
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(serve.threading, "Thread")
        p.start()
        self.addCleanup(p.stop)
        self.state = serve.RunState("abc123", None, "claude", "main", "freeform", "Loan review",
                                    project_id="fixture", project_root=self.tmp.name)
        self.state.session_id = "claude-session"
        self.state.model = "claude-opus-5-5"
        self.state.execution_profile = serve.model_routing.resolve(self.state.model, "claude")
        self.state.execution_profile["driver"] = "stream-json"
        self.state.permission_mode = "bypassPermissions"
        self.state.tier, self.state.prototype = "scoped", "prototype"
        self.state.turn_done = True
        self.state.append("status", {"label": "spawned", "model": self.state.model,
                                     "tier": "scoped", "prototype": "prototype"})
        self.state.append("agent", {"type": "status", "label": "starting",
                                    "sessionId": self.state.session_id, "model": self.state.model})
        self.state.append("user_message", {"text": "Keep the fee check out of scope."})
        self.state.append("agent", {"type": "text", "text": "The existing loan flow has been reviewed."})
        p = patch.object(serve, "RUNS", {self.state.run_id: self.state})
        p.start()
        self.addCleanup(p.stop)
        self.proc = Mock(stdin=io.BytesIO(), poll=Mock(return_value=None))
        p = patch.object(serve, "_spawn_runtime_process", return_value=self.proc)
        self.spawn = p.start()
        self.addCleanup(p.stop)
        self.handler = object.__new__(serve.H)
        self.handler.path = "/__run/abc123/resume?project=fixture"
        self.handler._reply = lambda status, body: (status, body)

    def reply(self, runtime, model, endpoint="resume"):
        self.handler._read_json_body = lambda **kw: {
            "text": "Continue with my correction.", "execution": {"runtime": runtime, "model": model}}
        return getattr(self.handler, "_run_" + endpoint)(self.state.run_id)

    def test_claude_to_codex_keeps_thread_and_context_but_drops_foreign_session(self):
        code, _ = self.reply("codex", "gpt-6-astra")
        self.assertEqual(code, 200)
        args, kwargs = self.spawn.call_args
        self.assertEqual(args[0], "codex")
        self.assertIn("gpt-6-astra", args[1])
        self.assertNotIn("claude-session", args[1])
        self.assertIn("Keep the fee check out of scope.", args[1][-1])
        self.assertIn("PROJECT RULES", args[1][-1])
        self.assertEqual(kwargs["cwd"], self.tmp.name)
        self.assertEqual(self.state.run_id, "abc123")
        self.assertIsNone(self.state.session_id)
        self.assertEqual(self.state.prototype, "prototype")

    def test_same_cli_model_change_resumes_recorded_session(self):
        code, _ = self.reply("claude", "claude-sonnet-4-6")
        self.assertEqual(code, 200)
        argv = self.spawn.call_args.args[1]
        self.assertEqual(argv[argv.index("--resume") + 1], "claude-session")
        self.assertEqual(argv[argv.index("--model") + 1], "claude-sonnet-4-6")

    def test_codex_to_claude_rebuilds_context_with_permissions(self):
        self.state.agent_id, self.state.model = "codex", "gpt-6-astra"
        self.state.session_id, self.state.permission_mode = "codex-session", None
        code, _ = self.reply("claude", "claude-sonnet-4-6")
        self.assertEqual(code, 200)
        argv = self.spawn.call_args.args[1]
        self.assertNotIn("--resume", argv)
        self.assertIn("--dangerously-skip-permissions", argv)
        sent = self.proc.stdin.getvalue().decode()
        self.assertIn("Keep the fee check out of scope.", sent)
        self.assertIn("Continue with my correction.", sent)

    def test_idle_live_process_is_reaped_before_switch_spawn(self):
        old = Mock(stdin=io.BytesIO(), poll=Mock(return_value=None))
        self.state.proc = old
        def stop(state):
            self.assertIs(state.proc, old)
            old.poll.return_value = 0
        with patch.object(serve, "_kill_run_tree", side_effect=stop) as kill:
            code, _ = self.reply("codex", "gpt-6-astra", "user_message")
        self.assertEqual(code, 200)
        kill.assert_called_once()
        old.wait.assert_called_once_with(timeout=8)
        self.assertEqual(old.stdin.getvalue(), b"")

    def test_busy_turn_and_background_jobs_cannot_be_interrupted_by_switch(self):
        self.state.proc = Mock(poll=Mock(return_value=None))
        self.state.turn_done = False
        with patch.object(serve, "_kill_run_tree") as kill:
            code, _ = self.reply("codex", "gpt-6-astra")
            self.assertEqual(code, 409)
            self.state.turn_done = True
            with patch.object(serve, "_pending_run_jobs", return_value=[{"jobId": "working"}]):
                code, _ = self.reply("codex", "gpt-6-astra")
                self.assertEqual(code, 409)
            kill.assert_not_called()
        self.assertEqual(self.state.agent_id, "claude")
        self.spawn.assert_not_called()

    def test_invalid_or_missing_cli_leaves_existing_session_intact(self):
        for runtime, model in [("unknown", "x"), ("codex", "bad model")]:
            self.assertEqual(self.reply(runtime, model)[0], 400)
        with patch.object(serve, "detect_agent_bin", return_value=None):
            self.assertEqual(self.reply("codex", "gpt-6-astra")[0], 400)
        self.assertEqual((self.state.agent_id, self.state.session_id), ("claude", "claude-session"))
        self.spawn.assert_not_called()

    def test_same_selection_keeps_live_process(self):
        self.state.proc = self.proc
        self.assertEqual(self.reply("claude", self.state.model, "user_message")[0], 200)
        self.spawn.assert_not_called()
        self.assertIn("Continue with my correction.", self.proc.stdin.getvalue().decode())

    def test_cli_default_clears_old_model_flag(self):
        self.assertEqual(self.reply("codex", "codex-default")[0], 200)
        self.assertNotIn("--model", self.spawn.call_args.args[1])
        self.assertIsNone(self.state.model)

    def test_restart_restores_new_runtime_model_and_session(self):
        self.assertEqual(self.reply("codex", "gpt-6-astra")[0], 200)
        self.state.append("agent", {"type": "status", "label": "starting",
                                    "sessionId": "new-codex-session", "model": "gpt-6-astra"})
        with patch.dict(serve.RUNS, {}, clear=True):
            restored = serve._rehydrate_run_from_jsonl("abc123", self.tmp.name)
        self.assertEqual((restored.agent_id, restored.model, restored.session_id),
                         ("codex", "gpt-6-astra", "new-codex-session"))
        self.assertEqual(restored.execution_profile["runtime"], "codex")

    def test_restart_after_failed_switch_spawn_never_restores_foreign_session(self):
        self.spawn.side_effect = RuntimeError("fixture spawn failed")
        self.assertEqual(self.reply("codex", "gpt-6-astra")[0], 500)
        with patch.dict(serve.RUNS, {}, clear=True):
            restored = serve._rehydrate_run_from_jsonl("abc123", self.tmp.name)
        self.assertIsNotNone(restored)
        self.assertEqual(restored.agent_id, "codex")
        self.assertIsNone(restored.session_id)

    def test_queued_choice_survives_restart_and_is_sent_with_the_message(self):
        choice = {"runtime": "codex", "model": "gpt-6-astra"}
        self.handler._read_json_body = lambda **kw: {"text": "Later", "execution": choice}
        with patch.object(serve, "_queue_drain_maybe"):
            self.assertEqual(self.handler._run_enqueue(self.state.run_id)[0], 200)
        self.state.msg_queue = []
        serve._queue_restore(self.state)
        self.assertEqual(self.state.msg_queue[0]["execution"], choice)
        with patch("urllib.request.urlopen") as opened:
            opened.return_value.__enter__.return_value.status = 200
            self.assertTrue(serve._queue_deliver_via_resume(
                self.state, "Later", execution=choice, live=True))
        request = opened.call_args.args[0]
        self.assertIn("/user-message?project=fixture", request.full_url)
        self.assertEqual(json.loads(request.data)["execution"], choice)

    def test_queue_worker_routes_selected_model_through_switch_handler(self):
        choice = {"runtime": "codex", "model": "gpt-6-astra"}
        self.state.proc = self.proc
        self.state.msg_queue = [{"id": "q1", "text": "Later", "execution": choice}]
        with patch.object(serve, "_queue_deliver_via_resume", return_value=True) as deliver:
            serve._queue_drain_maybe(self.state, "stdin")
            work = serve.threading.Thread.call_args.kwargs["target"]
            work()
        self.assertEqual(deliver.call_args.kwargs["execution"], choice)
        self.assertTrue(deliver.call_args.kwargs["live"])
        self.assertEqual(self.state.msg_queue, [])
        self.assertEqual(self.proc.stdin.getvalue(), b"")

    def test_unsafely_unsettled_reader_blocks_new_process(self):
        self.state.exit_settled = Mock(wait=Mock(return_value=False))
        self.assertEqual(self.reply("codex", "gpt-6-astra")[0], 409)
        self.spawn.assert_not_called()
        self.assertEqual(self.state.agent_id, "claude")

    def test_historical_runs_list_uses_latest_runtime(self):
        self.assertEqual(self.reply("codex", "gpt-6-astra")[0], 200)
        rows = serve._chat_jsonl_scan_historical(self.tmp.name)
        self.assertEqual(rows["abc123"]["agentId"], "codex")


if __name__ == "__main__":
    unittest.main()

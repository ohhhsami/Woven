"""Regression cases from the CLI/model portability audit. No paid model calls."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model_routing as models
import mcp_routing as mcp
import run_jobs
import runtime_drivers as drivers
import serve
import review_evidence
import contract_writer
import helper_jobs
from concurrent.futures import ThreadPoolExecutor


class ModelRoutingTests(unittest.TestCase):
    def test_api_string_results_are_not_discarded(self):
        with patch.object(serve, "_resolve_provider_key", return_value="fixture"), patch.object(serve, "_openai_chat", return_value="expected response"):
            self.assertEqual(serve.H._llm_dispatch(None, {"provider": "openai", "model": "gpt-6-astra"}, "hello"), "expected response")

    def test_exact_ids_and_future_models_are_preserved(self):
        for runtime, model in [("claude", "claude-opus-4-6"), ("claude", "claude-fable-5"),
                               ("codex", "gpt-6-astra"), ("opencode", "google/future-model")]:
            self.assertEqual(models.spawn_model(runtime, model), ["--model", model])

    def test_economy_and_registered_models_do_not_depend_on_prefixes(self):
        cfg = {"economyModels": {"codex": "small"}, "modelCatalog": [
            {"id": "small", "runtime": "codex", "model": "my-new-model", "efforts": ["low"]}]}
        result = models.resolve("fast", "codex", "gpt-6-astra", cfg, role="summary")
        self.assertEqual((result["runtime"], result["model"], result["isolation"]), ("codex", "my-new-model", "text-only"))
        self.assertEqual(models.resolve("opencode:local/cheaper", "claude")["runtime"], "opencode")

    def test_inheritance_preserves_default_and_runtime(self):
        result = models.resolve("inherit", "opencode", None)
        self.assertEqual((result["runtime"], result["model"]), ("opencode", None))
        self.assertEqual(models.resolve("fast", "opencode")["runtime"], "opencode")
        with self.assertRaises(ValueError):
            models.spawn_model("claude", "gpt-6-astra")
        changed_catalog = {"modelCatalog": [{"id": "native-id", "runtime": "claude", "model": "other"}]}
        self.assertEqual(models.resolve("inherit", "codex", "native-id", changed_catalog)["model"], "native-id")
        self.assertEqual(models.resolve("inherit", "codex", "native-id", changed_catalog)["runtime"], "codex")
        with patch.object(serve, "_compact_config", return_value=changed_catalog):
            self.assertEqual(serve._agent_model_spawn_args("codex", {}, "native-id", resolved=True), ["--model", "native-id"])

    def test_catalog_rejects_bad_shapes_not_unknown_models(self):
        self.assertTrue(models.valid_model("vendor/custom-model-v9"))
        for value in ("--model", "hi\n--tools", "$(cmd)", ""):
            self.assertFalse(models.valid_model(value))
        with self.assertRaises(ValueError):
            models.validate_catalog([{"id": "new", "model": "new", "runtime": "made-up"}])


class JobTests(unittest.TestCase):
    def test_launch_ack_does_not_complete_background_worker(self):
        jobs = {}
        for event in [run_jobs.observe({}, {"type": "tool_use", "name": "Agent", "id": "tool", "input": {}}, "claude"),
                      run_jobs.claude_job({"subtype": "task_started", "task_id": "task", "tool_use_id": "tool"})]:
            run_jobs.reduce_job(jobs, event)
        ack = run_jobs.observe(jobs, {"type": "tool_result", "toolUseId": "tool", "content": "Launched agent"}, "claude")
        run_jobs.reduce_job(jobs, ack)
        self.assertEqual(len(run_jobs.pending(jobs)), 1)
        run_jobs.reduce_job(jobs, run_jobs.claude_job({"subtype": "task_notification", "task_id": "task", "status": "completed"}))
        self.assertFalse(run_jobs.pending(jobs))
        run_jobs.reduce_job(jobs, run_jobs.claude_job({"subtype": "task_progress", "task_id": "task"}))
        self.assertFalse(run_jobs.pending(jobs))

    def test_multiple_receivers_of_one_tool_remain_distinct(self):
        jobs = {}
        for identity in ("child-a", "child-b"):
            run_jobs.reduce_job(jobs, {"type": "job", "jobId": identity, "toolUseId": "wait-call", "status": "running"})
        self.assertEqual(len(jobs), 2)

    def test_foreground_claude_result_finishes_even_with_agent_id(self):
        jobs = {}
        run_jobs.reduce_job(jobs, run_jobs.observe(jobs, {"type": "tool_use", "id": "call", "name": "Agent", "input": {}}, "claude"))
        run_jobs.reduce_job(jobs, run_jobs.claude_job({"subtype": "task_started", "task_id": "child", "tool_use_id": "call"}))
        run_jobs.reduce_job(jobs, run_jobs.observe(jobs, {"type": "tool_result", "toolUseId": "call", "content": "Finished the review. agentId: child"}, "claude"))
        self.assertFalse(run_jobs.pending(jobs))

    def test_new_turn_reopens_child_but_old_completion_does_not_finish_it(self):
        jobs = {}
        for event in [
            {"type": "job", "jobId": "child", "attemptId": "one", "status": "completed"},
            {"type": "job", "jobId": "child", "attemptId": "two", "status": "running", "restart": True},
            {"type": "job", "jobId": "child", "attemptId": "one", "status": "completed"},
        ]:
            run_jobs.reduce_job(jobs, event)
        self.assertEqual(jobs["child"]["status"], "running")
        self.assertEqual(jobs["child"]["attemptId"], "two")
        run_jobs.reduce_job(jobs, {"type": "job", "jobId": "child", "attemptId": "two", "status": "completed"})
        run_jobs.reduce_job(jobs, {"type": "job", "jobId": "child", "status": "stopped", "resourceClosed": True})
        self.assertEqual(jobs["child"]["status"], "completed")

    def test_late_tool_identity_keeps_completed_child_state(self):
        jobs = {"child": {"jobId": "child", "status": "completed"},
                "call": {"jobId": "call", "toolUseId": "call", "status": "pending"}}
        run_jobs.reduce_job(jobs, {"type": "job", "jobId": "child", "toolUseId": "call", "status": "running"})
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs["child"]["status"], "completed")

    def test_opencode_metadata_arrives_before_tool_result(self):
        events = serve._OpenCodeStreamParser().feed({"type": "tool", "part": {"type": "tool", "tool": "task", "callID": "call",
            "state": {"status": "completed", "output": "Acknowledged", "metadata": {"background": True, "sessionId": "child"}}}})
        jobs = {}
        for event in events:
            derived = run_jobs.observe(jobs, event, "opencode")
            run_jobs.reduce_job(jobs, event)
            if derived:
                run_jobs.reduce_job(jobs, derived)
        self.assertEqual(jobs["child"]["status"], "running")

    def test_late_child_completion_settles_parent_once(self):
        with tempfile.TemporaryDirectory() as root:
            state = serve.RunState("p", Mock(poll=Mock(return_value=None)), "codex", "main", "node-agent", "test", project_root=root)
            state.workflow_node_id, state.turn_done = "node", True
            state.events = [{"type": "agent", "data": {"type": "status", "label": "done"}}]
            state.jobs["c"] = {"jobId": "c", "status": "running"}
            with patch.object(serve, "RUNS", {"p": state}), patch.object(serve, "_kill_run_tree") as kill, patch.object(serve, "_fire_node_completion_hook") as complete, patch.object(serve, "_chat_jsonl_append"):
                serve._settle_run_jobs(state)
                complete.assert_not_called()
                state.append("agent", {"type": "job", "jobId": "c", "status": "completed"})
                state.append("agent", {"type": "job", "jobId": "c", "status": "completed"})
                complete.assert_called_once_with(state, exit_code=0, error_detail=None)
                kill.assert_called_once_with(state)

    def test_native_frames_and_child_attribution_survive(self):
        for subtype in ("task_started", "task_updated", "task_notification"):
            result = serve._normalize_frame("claude", {"type": "system", "subtype": subtype, "task_id": "child"})
            self.assertEqual(result[0]["type"], "job")
        events = serve._normalize_frame("claude", {"type": "assistant", "parent_tool_use_id": "parent",
            "message": {"content": [{"type": "text", "text": "child text"}]}})
        self.assertEqual(events[0]["parentToolUseId"], "parent")

    def test_compaction_waits_for_native_children_after_parent_done(self):
        with tempfile.TemporaryDirectory() as root:
            state = serve.RunState("test", Mock(poll=Mock(return_value=None)), "claude", "main", "freeform", "test", project_root=root)
            state.turn_done = True
            state.jobs["child"] = {"jobId": "child", "status": "running"}
            with patch.object(serve, "RUNS", {}), patch.object(serve, "_kill_run_tree") as kill:
                result = serve._compact_commit(state, "summary", 100000, "manual", 2)
                self.assertTrue(result["deferred"])
                kill.assert_not_called()

    def test_stop_signals_process_without_stdin_and_logical_children(self):
        with tempfile.TemporaryDirectory() as root:
            proc = Mock(stdin=None, poll=Mock(return_value=None))
            parent = serve.RunState("p", proc, "codex", "main", "freeform", "test", project_root=root)
            child = serve.RunState("c", proc, "codex", "main", "node-agent", "test", project_root=root)
            child.parent_run_id = "p"
            handler = SimpleNamespace(_reply=lambda code, body: (code, body))
            with patch.object(serve, "RUNS", {"p": parent, "c": child}), patch.object(serve, "_kill_run_tree") as kill, patch.object(serve, "_chat_jsonl_append"):
                code, result = serve.H._run_stop(handler, "p")
                self.assertEqual(code, 200)
                self.assertNotIn("wasGhost", result)
                self.assertIn(child, [c.args[0] for c in kill.call_args_list])


class QaCancelTests(unittest.TestCase):
    def _tool_use(self, subagent, prompt="", **extra):
        return {"type": "tool_use", "id": "call", "name": "Agent",
                "input": {"subagent_type": subagent, "prompt": prompt}, **extra}

    def test_only_the_threads_own_checks_are_classified(self):
        self.assertEqual(run_jobs.observe({}, self._tool_use("woven:visual-verifier"), "claude")["qaCheck"], "visual verification")
        self.assertEqual(run_jobs.observe({}, self._tool_use("general-purpose", "Read /x/docs/agents/requirement-qa.md and execute it."), "claude")["qaCheck"], "requirement QA")
        self.assertNotIn("qaCheck", run_jobs.observe({}, self._tool_use("general-purpose", "Build the hero."), "claude"))
        # A lens a subagent dispatched belongs to that subagent's loop.
        self.assertNotIn("qaCheck", run_jobs.observe({}, self._tool_use("craft-lens", sidechain=True), "claude"))
        self.assertEqual(run_jobs.qa_check("ds-guardian"), "DS guard")
        # The screenshot QA and the DS compare are checks too, like their siblings.
        self.assertEqual(run_jobs.observe({}, self._tool_use("woven:visual-qa"), "claude")["qaCheck"], "visual QA")
        self.assertEqual(run_jobs.qa_check("woven:ds-compare"), "DS compare")

    def test_waived_stop_is_not_a_failed_worker(self):
        jobs = {}
        run_jobs.reduce_job(jobs, run_jobs.observe(jobs, self._tool_use("visual-verifier"), "claude"))
        run_jobs.reduce_job(jobs, run_jobs.claude_job({"subtype": "task_started", "task_id": "task", "tool_use_id": "call"}))
        run_jobs.reduce_job(jobs, {"type": "job", "jobId": "task", "toolUseId": "call", "waived": True})
        run_jobs.reduce_job(jobs, run_jobs.claude_job({"subtype": "task_notification", "task_id": "task", "tool_use_id": "call", "status": "stopped"}))
        self.assertEqual(jobs["task"]["qaCheck"], "visual verification")
        self.assertTrue(jobs["task"]["waived"])
        self.assertFalse(run_jobs.failed(jobs))
        self.assertFalse(run_jobs.pending(jobs))

    def _live_claude(self, root):
        proc = Mock(poll=Mock(return_value=None), stdin=io.BytesIO())
        return serve.RunState("p", proc, "claude", "main", "freeform", "test", project_root=root), proc

    def _running_check(self, root):
        state, proc = self._live_claude(root)
        state.append("agent", self._tool_use("woven:visual-verifier"))
        state.append("agent", run_jobs.claude_job({"subtype": "task_started", "task_id": "task", "tool_use_id": "call"}))
        return state, proc

    def _reply(self, state, steer):
        body = {"text": "make it blue", **({"steer": True} if steer else {})}
        handler = SimpleNamespace(_read_json_body=lambda max_bytes=0: body,
                                  _reply=lambda code, body: (code, body))
        with patch.object(serve, "RUNS", {"p": state}):
            return serve.H._run_user_message(handler, "p")[0]

    def test_steer_stops_a_running_check_before_the_message_lands(self):
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"):
            state, proc = self._running_check(root)
            self.assertEqual(self._reply(state, steer=True), 200)
            frames = [json.loads(line) for line in proc.stdin.getvalue().decode().splitlines()]
            self.assertEqual(frames[0]["request"], {"subtype": "stop_task", "task_id": "task"})
            sent = frames[1]["message"]["content"][0]["text"]
            self.assertTrue(sent.startswith("[Woven: your visual verification check was cancelled"))
            self.assertTrue(sent.endswith("make it blue"))
            self.assertTrue(state.jobs["task"]["waived"])
            echo = [e["data"] for e in state.events if e["type"] == "user_message"]
            self.assertEqual(echo, [{"text": "make it blue", "mode": "normal", "steer": True}])

    def test_plain_reply_leaves_a_running_check_alone(self):
        # The incident: a background check outlived its turn, the run looked
        # idle, and the user's QUEUED message was delivered and killed it.
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"):
            state, proc = self._running_check(root)
            self.assertEqual(self._reply(state, steer=False), 200)
            frames = [json.loads(line) for line in proc.stdin.getvalue().decode().splitlines()]
            self.assertEqual([f["type"] for f in frames], ["user"])
            self.assertEqual(frames[0]["message"]["content"][0]["text"], "make it blue")
            self.assertNotIn("waived", state.jobs["task"])

    def test_queue_delivery_leaves_a_running_check_alone(self):
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"), \
             patch.object(serve, "_queue_persist"):
            state, proc = self._running_check(root)
            state.turn_done = True
            state.msg_queue = [{"id": "q1", "text": "make it blue", "send": "make it blue"}]
            serve._queue_drain_maybe(state, mode="stdin")
            for t in threading.enumerate():
                if t.name == "queue-drain-p":
                    t.join(5)
            frames = [json.loads(line) for line in proc.stdin.getvalue().decode().splitlines()]
            self.assertEqual([f["type"] for f in frames], ["user"])
            self.assertNotIn("waived", state.jobs["task"])
            self.assertFalse(state.msg_queue)

    def test_steer_without_a_running_check_is_untouched(self):
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"):
            state, proc = self._live_claude(root)
            state.append("agent", self._tool_use("general-purpose", "Build the hero."))
            state.append("agent", run_jobs.claude_job({"subtype": "task_started", "task_id": "task", "tool_use_id": "call"}))
            self._reply(state, steer=True)
            frames = [json.loads(line) for line in proc.stdin.getvalue().decode().splitlines()]
            self.assertEqual(len(frames), 1)
            self.assertEqual(frames[0]["message"]["content"][0]["text"], "make it blue")

    def test_steer_stops_a_planner_dispatched_check(self):
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"):
            parent, _ = self._live_claude(root)
            child = serve.RunState("c", Mock(poll=Mock(return_value=None)), "codex", "planner", "planner:visual-verifier", "test", project_root=root)
            child.parent_run_id, child.qa_check = "p", run_jobs.qa_check("visual-verifier", "")
            other = serve.RunState("o", Mock(poll=Mock(return_value=None)), "codex", "planner", "planner:3d", "test", project_root=root)
            other.parent_run_id = "p"
            with patch.object(serve, "RUNS", {"p": parent, "c": child, "o": other}), patch.object(serve, "_kill_run_tree") as kill:
                self.assertEqual(serve._cancel_qa_checks(parent), ["visual verification"])
            self.assertEqual([c.args[0] for c in kill.call_args_list], [child])
            self.assertEqual(child.stop_reason, "user-stop")
            self.assertTrue(parent.jobs["c"]["waived"])
            self.assertTrue(child.qa_cancelled)
            self.assertFalse(other.qa_cancelled)

    def _enqueue(self, parent, child, text="make it blue"):
        handler = SimpleNamespace(_read_json_body=lambda max_bytes=0: {"text": text},
                                  _reply=lambda code, body: (code, body))
        handler._run_queue_state = lambda run_id: serve.H._run_queue_state(handler, run_id)
        with patch.object(serve, "RUNS", {parent.run_id: parent, child.run_id: child}), \
             patch.object(serve, "_kill_run_tree") as kill, patch.object(serve, "_queue_persist"), \
             patch.object(serve, "_queue_drain_maybe"):
            code, _ = serve.H._run_enqueue(handler, parent.run_id)
        return code, kill

    def _check_child(self, root, parent_id):
        child = serve.RunState("c", Mock(poll=Mock(return_value=None)), "codex", "planner", "planner:visual-verifier", "test", project_root=root)
        child.parent_run_id, child.qa_check = parent_id, "visual verification"
        return child

    def test_queueing_never_cancels_a_check(self):
        for runtime in ("claude", "codex", "opencode"):
            with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"):
                parent = serve.RunState("p", Mock(stdin=None, poll=Mock(return_value=None)), runtime, "main", "freeform", "test", project_root=root)
                child = self._check_child(root, "p")
                code, kill = self._enqueue(parent, child)
                self.assertEqual(code, 200)
                kill.assert_not_called()
                self.assertFalse(child.qa_cancelled, runtime)

    def test_cancelled_check_returns_a_notice_not_its_partial_verdict(self):
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"):
            child = self._check_child(root, "p")
            child.append("agent", {"type": "text_delta", "delta": "Looks fine so far"})
            self.assertEqual(serve._planner_done_payload(child, "c", "visual-verifier", "codex")["output"], "Looks fine so far")
            child.qa_cancelled = True
            payload = serve._planner_done_payload(child, "c", "visual-verifier", "codex")
            self.assertTrue(payload["cancelled"])
            self.assertTrue(payload["output"].startswith("CANCELLED, NO VERDICT"))
            self.assertIsNone(payload["error"])


class QueueEchoTests(unittest.TestCase):
    """A sent queue entry is named on its echo, so the composer can drop the
    chip even when an older queue read lands after the fresh one."""

    def test_stdin_delivery_echo_names_the_entry(self):
        with tempfile.TemporaryDirectory() as root, patch.object(serve, "_chat_jsonl_append"), \
             patch.object(serve, "_queue_persist"):
            proc = Mock(poll=Mock(return_value=None), stdin=io.BytesIO())
            state = serve.RunState("p", proc, "claude", "main", "freeform", "test", project_root=root)
            state.turn_done = True
            state.msg_queue = [{"id": "q1", "text": "make it blue", "send": "make it blue"}]
            serve._queue_drain_maybe(state, mode="stdin")
            for t in threading.enumerate():
                if t.name == "queue-drain-p":
                    t.join(5)
            echo = [e["data"] for e in state.events if e["type"] == "user_message"]
            self.assertEqual(echo, [{"text": "make it blue", "queued": True, "queueId": "q1", "mode": "normal"}])
            self.assertFalse(state.msg_queue)

    def test_resume_delivery_carries_the_entry_to_its_echo(self):
        sent = {}
        def fake_urlopen(req, timeout=0):
            sent.update(json.loads(req.data))
            return Mock(__enter__=lambda self: Mock(status=200), __exit__=lambda *a: False)
        with patch("urllib.request.urlopen", fake_urlopen):
            self.assertTrue(serve._queue_deliver_via_resume(SimpleNamespace(run_id="p"), "make it blue", queue_id="q1"))
        self.assertEqual(sent, {"text": "make it blue", "queueId": "q1"})
        self.assertEqual(serve._user_echo("go on", auto="compact-continue"), {"text": "go on", "auto": "compact-continue"})

    def test_single_shot_codex_queue_waits_for_process_exit(self):
        proc = Mock(stdin=None, poll=Mock(return_value=None))
        state = serve.RunState("p", proc, "codex", "main", "freeform", "test")
        state.msg_queue = [{"id": "q1", "text": "Later"}]
        state.turn_done = True
        self.assertFalse(serve._queue_deliverable(state, "stdin"))
        self.assertFalse(serve._queue_deliverable(state, "resume"))
        proc.poll.return_value = 0
        self.assertTrue(serve._queue_deliverable(state, "resume"))


class MCPTests(unittest.TestCase):
    def test_remote_and_timeout_units(self):
        spec = {"url": "https://example.test/mcp", "headers": {"X-Test": "value"}, "startupTimeoutMs": 15000}
        self.assertEqual(mcp.translate(spec, "codex")["startup_timeout_sec"], 15)
        self.assertEqual(mcp.translate(spec, "opencode")["timeout"], 15000)
        self.assertEqual(mcp.translate(spec, "codex")["http_headers"], {"X-Test": "value"})
        secret_spec = {"url": "https://example.test/mcp", "envHeaders": {"X-Key": "MY_KEY"}, "bearerTokenEnvVar": "MY_TOKEN"}
        translated = mcp.translate(secret_spec, "opencode")
        self.assertEqual(translated["headers"], {"X-Key": "{env:MY_KEY}", "Authorization": "Bearer {env:MY_TOKEN}"})
        self.assertFalse(translated["oauth"])

    def test_jsonc_keeps_url_strings_and_removes_comments(self):
        value = mcp.jsonc_loads('{// comment\n"url":"https://host/a//b", /* x */ "items":[1,],}')
        self.assertEqual(value, {"url": "https://host/a//b", "items": [1]})

    def test_unsupported_transport_is_explicit(self):
        with self.assertRaises(ValueError):
            mcp.translate({"url": "https://example.test/sse", "type": "sse"}, "codex")


class DriverReplayTests(unittest.TestCase):
    def codex(self):
        driver = drivers.CodexDriver.__new__(drivers.CodexDriver)
        drivers.ProcessDriver.__init__(driver)
        driver.session_id, driver.model = "root", "gpt-6-astra"
        driver.completed_turns = set()
        driver.refresh_lock = threading.Lock()
        driver.refresh_timeout = threading.Event()
        driver.refresh_running = False
        driver.emit = Mock()
        return driver

    model_timeout = "\033[31mERROR\033[0m codex_models_manager::manager\033[2m:\033[0m failed to refresh available models: request timed out"

    def test_refresh_retries_only_listing_and_preserves_stderr(self):
        driver = self.codex()
        driver.poll = Mock(return_value=None)
        driver.request = Mock(side_effect=[TimeoutError(), {"data": ["model"]}])
        driver.stderr = io.BytesIO((self.model_timeout + "\nother error\n").encode())
        state = SimpleNamespace(agent_id="codex", proc=driver, append=Mock())
        with patch.object(drivers.threading, "Thread") as worker:
            serve._drain_stderr_body(state)
            worker.assert_called_once()
            self.assertEqual(state.append.call_args_list[0].args[1]["modelRefresh"], "timeout")
            state.append.assert_called_with("stderr", {"text": "other error"})
        with patch.object(drivers.time, "sleep") as sleep:
            worker.call_args.kwargs["target"]()
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2])
        self.assertEqual([c.args[0] for c in driver.request.call_args_list], ["model/list"] * 2)
        driver.emit.assert_not_called()
        self.assertFalse(driver.refresh_running)

    def test_refresh_cached_fallback_does_not_spawn_more_retries(self):
        driver = self.codex()
        driver.poll = Mock(return_value=None)
        def cached(method, params):
            self.assertTrue(driver.handle_model_timeout(self.model_timeout))
            return {"data": ["cached"]}
        driver.request = Mock(side_effect=cached)
        with patch.object(drivers.threading, "Thread") as worker, patch.object(drivers.time, "sleep") as sleep:
            driver.handle_model_timeout(self.model_timeout)
            worker.call_args.kwargs["target"]()
            worker.assert_called_once()
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2, 4])
        self.assertEqual(driver.request.call_count, 3)
        self.assertEqual(driver.emit.call_args.args[0]["modelRefresh"], "unavailable")
        self.assertFalse(driver.refresh_running)

    def test_codex_turn_steering_and_ambiguous_delivery(self):
        driver = self.codex()
        driver.turn_id = "turn1"
        driver.request = Mock(side_effect=TimeoutError("unknown"))
        with self.assertRaises(TimeoutError):
            driver.send_user("adjust")
        self.assertEqual(driver.request.call_count, 1)
        self.assertEqual(driver.request.call_args.args[0], "turn/steer")
        self.assertEqual(driver.request.call_args.args[1]["expectedTurnId"], "turn1")

    def test_codex_queue_starts_one_follow_up_per_completed_turn(self):
        driver = self.codex()
        driver.poll = Mock(return_value=None)
        driver.turn_id = "first"
        driver.request = Mock(side_effect=[
            {"turn": {"id": turn, "status": "inProgress"}} for turn in ("second", "third")
        ])
        with tempfile.TemporaryDirectory() as root, patch.object(serve.threading, "Thread") as worker:
            state = serve.RunState("p", driver, "codex", "main", "freeform", "test", project_root=root)
            state.msg_queue = [{"id": "q1", "text": "Blue"}, {"id": "q2", "text": "Green"}]
            for turn, text in (("first", "Blue"), ("second", "Green")):
                worker.reset_mock()
                serve._queue_drain_maybe(state, "stdin")
                serve._queue_drain_maybe(state, "resume")
                worker.assert_not_called()

                driver.notification("turn/completed", {"turn": {"id": turn, "status": "completed"}})
                state.turn_done = True
                serve._queue_drain_maybe(state, "stdin")
                worker.assert_called_once()
                worker.call_args.kwargs["target"]()
                self.assertFalse(state.turn_done)
                method, params = driver.request.call_args.args
                self.assertEqual(method, "turn/start")
                self.assertEqual(params["input"][0]["text"], text)

            self.assertEqual(driver.request.call_count, 2)
            self.assertEqual([e["data"]["queueId"] for e in state.events if e["type"] == "user_message"],
                             ["q1", "q2"])
            self.assertFalse(state.msg_queue)

    def test_codex_queue_worker_holds_message_if_stopped_or_busy_again(self):
        driver = self.codex()
        driver.poll = Mock(return_value=None)
        driver.request = Mock()
        with tempfile.TemporaryDirectory() as root, patch.object(serve.threading, "Thread") as worker:
            state = serve.RunState("p", driver, "codex", "main", "freeform", "test", project_root=root)
            state.msg_queue = [{"id": "q1", "text": "Later"}]
            for stopped in (False, True):
                worker.reset_mock()
                driver.turn_id = None
                state.turn_done = True
                serve._queue_drain_maybe(state, "stdin")
                worker.assert_called_once()
                if stopped:
                    state.stop_reason = "user-stop"
                else:
                    state.turn_done = False
                    driver.turn_id = "other-reply"
                worker.call_args.kwargs["target"]()
                driver.request.assert_not_called()
                self.assertEqual([m["id"] for m in state.msg_queue], ["q1"])

    def test_codex_turn_finishes_while_previous_queue_save_is_pending(self):
        driver = self.codex()
        driver.poll = Mock(return_value=None)
        driver.request = Mock(return_value={"turn": {"id": "fast", "status": "completed"}})

        def save(state):
            if state.msg_queue:
                state.turn_done = True
                serve._queue_drain_maybe(state, "stdin")

        with tempfile.TemporaryDirectory() as root, patch.object(serve.threading, "Thread") as worker, \
             patch.object(serve, "_queue_persist", side_effect=save):
            state = serve.RunState("p", driver, "codex", "main", "freeform", "test", project_root=root)
            state.turn_done = True
            state.msg_queue = [{"id": "q1", "text": "Blue"}, {"id": "q2", "text": "Green"}]
            serve._queue_drain_maybe(state, "stdin")
            worker.call_args.kwargs["target"]()
            self.assertEqual(worker.call_count, 2)
            worker.call_args.kwargs["target"]()
            self.assertEqual(driver.request.call_count, 2)
            self.assertFalse(state.msg_queue)

    def test_codex_parent_done_does_not_finish_native_child(self):
        driver = self.codex()
        driver.notification("item/completed", {"threadId": "root", "item": {"type": "collabAgentToolCall", "id": "spawn",
            "tool": "spawnAgent", "receiverThreadIds": ["child"], "agentsStates": {"child": {"status": "running"}}}})
        driver.notification("turn/completed", {"threadId": "root", "turn": {"id": "parent-turn", "status": "completed"}})
        self.assertEqual(driver.children, {"child": "spawn"})
        driver.notification("turn/completed", {"threadId": "child", "turn": {"status": "completed"}})
        self.assertEqual(driver.emit.call_args.args[0]["jobId"], "child")

    def test_codex_text_publishes_only_complete_messages(self):
        driver = self.codex()
        driver.notification("item/agentMessage/delta", {"threadId": "root", "itemId": "m", "delta": "search\n"})
        driver.notification("item/agentMessage/delta", {"threadId": "root", "itemId": "m", "delta": "exec\n"})
        driver.emit.assert_not_called()
        message = "search\nexec\ncodex"
        driver.notification("item/completed", {"threadId": "root", "item": {"type": "agentMessage", "id": "m", "text": message}})
        driver.emit.assert_called_once_with({"type": "text_delta", "delta": message, "complete": True})

    def test_opencode_busy_is_queue_not_steer(self):
        driver = drivers.OpenCodeDriver.__new__(drivers.OpenCodeDriver)
        drivers.ProcessDriver.__init__(driver)
        driver.turn_id = "busy"
        driver.request = Mock()
        with self.assertRaisesRegex(RuntimeError, "queue"):
            driver.send_user("later")
        driver.request.assert_not_called()

    def test_opencode_initial_idle_is_not_completion(self):
        driver = drivers.OpenCodeDriver.__new__(drivers.OpenCodeDriver)
        drivers.ProcessDriver.__init__(driver)
        driver.session_id, driver.busy_sessions = "root", set()
        driver.emit = Mock()
        driver.notification({"type": "session.status", "properties": {"sessionID": "root", "status": {"type": "idle"}}})
        driver.emit.assert_not_called()
        driver.notification({"type": "session.status", "properties": {"sessionID": "root", "status": {"type": "busy"}}})
        driver.notification({"type": "session.status", "properties": {"sessionID": "root", "status": {"type": "idle"}}})
        self.assertEqual(driver.emit.call_args.args[0]["label"], "done")


class EvidenceTests(unittest.TestCase):
    def test_missing_vision_is_not_visual_pass(self):
        report = review_evidence.attach({"verdict": "pass", "judge": {"available": False}}, "red sphere")
        self.assertEqual(report["renderVerdict"], "pass")
        self.assertEqual(report["verdict"], "inconclusive")
        self.assertEqual(report["visualReview"]["status"], "unavailable")

    def test_passed_review_keeps_render_verdict(self):
        # A source change during the run is no verdict any more: the QA takes a
        # screen again when a file its page loaded changed under it.
        report = review_evidence.attach({"verdict": "pass", "judge": {"available": True, "ok": True}}, "red sphere")
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["visualReview"]["status"], "passed")

    def test_concurrent_writer_prepare_calls_share_one_completion(self):
        with tempfile.TemporaryDirectory() as root:
            body = {"orchestrator": "simulation-orchestrator", "draft": {"description": "Quiet paper"},
                    "outputPath": "workflow/contract.json", "prosePaths": ["/description"]}
            complete = Mock(return_value='{"edits":[]}')
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: contract_writer.prepare(root, body, "gpt-6-astra", complete), range(2)))
            self.assertEqual(complete.call_count, 1)
            self.assertEqual(sum(r["reused"] for r in results), 1)


class HelperTests(unittest.TestCase):
    def test_tracked_and_untracked_helpers_receive_large_input_intact(self):
        import hashlib
        payload = "A long conversation with approved decisions.\n" * 30000
        expected = hashlib.sha256(payload.encode()).hexdigest()
        args = [sys.executable, "-c",
                "import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())"]
        result = helper_jobs.run(args, input=payload, timeout=10)
        self.assertEqual(result.stdout.strip(), expected)
        with helper_jobs.execution("large-input", "parent", "claude"):
            result = helper_jobs.run(args, input=payload, timeout=10)
        self.assertEqual(result.stdout.strip(), expected)
        self.assertFalse(helper_jobs._JOBS)

    def test_stop_before_registration_cannot_launch_helper(self):
        with patch.object(helper_jobs.subprocess, "Popen") as spawn:
            with self.assertRaises(helper_jobs.Cancelled):
                with helper_jobs.execution("late", "parent", "codex", cancelled=lambda: True):
                    helper_jobs.run(["should-not-run"])
            spawn.assert_not_called()

    def test_queued_helper_cancellation_releases_registration(self):
        with helper_jobs.execution("active", "one", "codex", limit=1):
            ready = threading.Event()
            def cancellation():
                ready.set()
                return False
            def queued():
                with self.assertRaises(helper_jobs.Cancelled):
                    with helper_jobs.execution("queued", "two", "codex", limit=1, cancelled=cancellation):
                        self.fail("queued helper acquired the occupied slot")
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(queued)
                self.assertTrue(ready.wait(2))
                helper_jobs.cancel("two")
                future.result(timeout=2)
        self.assertFalse(helper_jobs._JOBS)
        self.assertEqual(helper_jobs._ACTIVE["codex"], 0)


if __name__ == "__main__":
    unittest.main()

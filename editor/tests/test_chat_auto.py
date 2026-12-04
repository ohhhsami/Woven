"""Auto routing with local HTTP handlers, synthetic quota windows, and fake CLIs."""
import http.server
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_quota
import serve


class FixtureHandler(serve.H):
    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/__run":
            return self._run_create({})
        _, _, run_id, action = path.split("/")
        return {"resume": self._run_resume, "user-message": self._run_user_message}[action](run_id)

    def log_message(self, *args):
        pass


class AutoChatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.cli = {}
        self.launched = []
        self.processes = []
        self.cache = {"rows": [], "at": time.time(), "refreshing": False}
        self.auth = dict(claude=True, codex=True, opencode=False, gemini=True)
        self.resets = {}
        self.defaults = {}
        for name, value in {
            "RUNS": {}, "_quota_resets": self.resets, "_usage_cache": self.cache,
            "_DEFAULT_PROVIDERS": self.defaults, "MEDIA_CONFIG_DIR": tmp.name,
            "_QUOTA_PATH": str(Path(tmp.name) / "quota.json"),
        }.items():
            self.replace(name, value)
        for name, value in {
            "resolve_project_root": tmp.name, "_build_child_env": {}, "_compact_config": {},
            "_ensure_harness_settings": None, "_history_run_snapshot_before": (None, [], [], None),
            "_history_open_for_respawn": None, "_mcp_config_spawn_args": [], "_agents_plugin_spawn_args": [],
            "_codex_mcp_spawn_args": [], "_chat_system_prompt": "fixture", "_codex_chat_preamble": "fixture",
            "_preamble_pick_for": None, "_refs_send": ("Fixture request", None),
            "_media_config_load": {}, "_model_policy_pick": {}, "_ctx_usage_request": None,
        }.items():
            self.mock(name, return_value=value)
        self.mock("_mode_send", side_effect=lambda s, msg, *args: (msg, {}))
        self.mock("_compute_subscription_rows", side_effect=AssertionError("unexpected usage probe"))
        self.mock("detect_agent_bin", return_value="/fake/cli")
        self.mock("_agent_logged_in", side_effect=self.auth.get)
        self.mock("_spawn_runtime_process", side_effect=self.spawn)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.cleanup_processes)
        self.port = server.server_address[1]
        self.replace("PORT", self.port)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def replace(self, name, value):
        p = patch.object(serve, name, value)
        p.start()
        self.addCleanup(p.stop)

    def mock(self, name, **kwargs):
        p = patch.object(serve, name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def cleanup_processes(self):
        for _, state in list(serve.RUNS.items()):
            state.stop_reason = "user-stop"
        for proc in self.processes:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=3)
        for state in list(serve.RUNS.values()):
            state.exit_settled.wait(3)
            state.stderr_settled.wait(3)

    def spawn(self, runtime, argv, **kwargs):
        self.launched.append((runtime, argv))
        code = self.cli.get(runtime, "pass")
        proc = subprocess.Popen([sys.executable, "-I", "-S", "-uc", code], cwd=self.root,
                                stdin=subprocess.PIPE if runtime == "claude" else None,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.processes.append(proc)
        return proc

    def post(self, path="/__run", **data):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}?project=fixture",
                                     data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def wait_for(self, pred):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if pred():
                return
            time.sleep(.02)
        self.fail(f"timed out after launches {[r for r, _ in self.launched]}")

    def start_chat(self, runtime="auto", **fields):
        status, result = self.post(agentId=runtime, prompt="Fix the header", **fields)
        self.assertEqual(status, 200, result)
        return serve.RUNS[result["runId"]]

    def window(self, runtime, key="session", reset=None):
        self.cache["rows"].append({"runtime": runtime, "windows": [
            {"key": key, "usedPct": 100, "resetsAt": (reset or time.time() + 3600) * 1000}]})

    def preview(self):
        handler = object.__new__(serve.H)
        handler._reply = lambda code, body: body
        return handler._media_config_get()["auto_chat_runtime"]

    def test_plan_click_opens_the_saved_worker_once_after_restart(self):
        state = self.start_chat("claude", mode="plan", tier="scoped", prototype="atlas")
        self.wait_for(lambda: state.done and state.exit_settled.is_set())
        root = Path(self.root)
        manifest = root / "plan-splits" / (state.run_id + ".json")
        manifest.parent.mkdir(exist_ok=True)
        item = {"title": "Layout", "brief": "Resize the title", "owns": ["source/atlas.html"]}
        manifest.write_text(json.dumps({"items": [item]}))
        state.append("agent", {"type": "text", "text": 'Resize title. <decision-request id="plan-next-1">Execute</decision-request>'})
        manifest.write_text(json.dumps({"items": [dict(item, brief="Remove the title")]}))
        state.append("user_message", {"text": "Show alternative", "mode": "plan"})
        state.append("agent", {"type": "text", "text": 'Remove title. <decision-request id="plan-next-2">Execute</decision-request>'})
        body = dict(parent=state.run_id, agentId="claude", prompt=item["brief"],
                    split={"id": "group1", "index": 0, "items": [item], "card": "plan-next-1"})
        code, response = self.post(**body)
        self.assertEqual(code, 200, response)
        child = serve.RUNS[response["runId"]]
        self.wait_for(lambda: child.done and child.exit_settled.is_set())
        self.assertIn("Resize title.", child.split["snapshot"]["plan"])
        self.assertNotIn("Remove title.", child.split["snapshot"]["plan"])
        self.assertEqual(child.tier, "scoped")
        with serve.RUNS_LOCK:
            serve.RUNS.pop(child.run_id)
            serve.RUNS.pop(state.run_id)
        launches = len(self.launched)
        code, retry = self.post(**body)
        self.assertEqual((code, retry["runId"], retry["alreadyOpened"]), (200, child.run_id, True))
        self.assertEqual(len(self.launched), launches)
        code, _ = self.post(**dict(body, prompt="Remove the title"))
        self.assertEqual(code, 409)

    def test_capacity_at_create_and_next_message_matches_settings_and_daemon(self):
        self.window("claude", "weekly_sonnet")
        self.window("codex", reset=time.time() - 1)
        self.assertEqual(self.preview(), "claude")
        state = self.start_chat()
        self.wait_for(lambda: state.done and state.exit_settled.is_set())
        self.assertEqual(state.agent_id, "claude")
        self.cache["rows"][0]["windows"][0]["key"] = "weekly"
        self.assertEqual(self.preview(), "codex")
        self.assertEqual(serve._agent_default_runtime(), "codex")
        code, _ = self.post(f"/__run/{state.run_id}/user-message", text="Next")
        self.assertEqual(code, 200)
        self.assertEqual(state.agent_id, "codex")
        self.assertEqual(self.start_chat().agent_id, "codex")

    def test_reopened_auto_chat_rechecks_capacity_without_resubmitting_history(self):
        state = self.start_chat()
        self.wait_for(lambda: state.done and state.exit_settled.is_set())
        self.window("claude")
        with serve.RUNS_LOCK:
            del serve.RUNS[state.run_id]
        reopened = serve._rehydrate_run_from_jsonl(state.run_id, self.root)
        self.assertIsNotNone(reopened)
        self.assertEqual(reopened.auto_attempts, {"claude"})
        self.assertEqual(len(self.launched), 1)
        status, result = self.post(f"/__run/{state.run_id}/resume", text="Next")
        self.assertEqual(status, 200, result)
        self.assertEqual([r for r, _ in self.launched], ["claude", "codex"])

    def test_new_chat_with_a_model_specific_tier_skips_only_its_applicable_window(self):
        self.window("claude", "weekly_sonnet")
        self.mock("_model_policy_pick", return_value={"tier": "mid", "setting": "sonnet", "why": "fixture"})
        self.mock("_compact_config", return_value={"midModels": {"codex": "gpt-fixture"}})
        state = self.start_chat()
        self.assertEqual((state.agent_id, state.model), ("codex", "gpt-fixture"))
        self.assertEqual(self.preview(), "claude")

    def test_live_throttle_is_left_on_its_cli(self):
        frame = {"type": "result", "subtype": "success", "is_error": True,
                 "result": "API Error: 429 Server is temporarily limiting requests (not your usage limit)"}
        self.cli["claude"] = ("import sys\nsys.stdin.readline()\n" + f"print({json.dumps(frame)!r})\n"
                              + "for line in sys.stdin: pass")
        state = self.start_chat()
        self.wait_for(lambda: state.turn_done)
        self.assertIsNone(state.quota_pending)
        self.assertEqual(self.resets, {})
        self.assertEqual(serve._agent_default_runtime(), "claude")
        self.assertEqual(len(self.launched), 1)

    def test_quota_rejected_by_live_send_continues_the_new_message_once(self):
        first = {"type": "result", "subtype": "success", "result": "Ready"}
        self.cli["claude"] = ("import sys\nsys.stdin.readline()\n" + f"print({json.dumps(first)!r})\n"
                              + "for line in sys.stdin: pass")
        state = self.start_chat()
        self.wait_for(lambda: state.turn_done)
        with patch.object(state.proc.stdin, "write", side_effect=RuntimeError("You've hit your session limit")):
            status, result = self.post(f"/__run/{state.run_id}/user-message",
                                       text="Correct the second paragraph", execution={"runtime": "auto"})
        self.assertEqual(status, 200, result)
        self.wait_for(lambda: len(self.processes) == 2 and state.proc is self.processes[1]
                      and state.done and state.exit_settled.is_set())
        self.assertIn("Correct the second paragraph", self.launched[-1][1][-1])
        self.assertEqual(len(self.launched), 2)

    def test_known_clock_relative_and_undated_resets(self):
        now = dt.datetime(2026, 11, 27, 8, 0, tzinfo=dt.timezone.utc).timestamp()
        for msg, delta in (("resets 5:20pm (Asia/Singapore)", 4800),
                           ("resets Nov 28 at 4am (Asia/Singapore)", 43200),
                           ("Your quota will reset after 1h29m", 5340),
                           ("You've hit your usage limit", serve._USAGE_TTL_S)):
            with self.subTest(msg=msg):
                self.assertEqual(chat_quota.reset_time(msg, None, now, serve._USAGE_TTL_S), now + delta)

    def test_terminal_limits_continue_once_each_then_prefer_claude_after_reset(self):
        reset = int(time.time()) + 600
        limited = {"type": "result", "subtype": "success", "is_error": True,
                   "result": "You've hit your session limit · resets 5pm"}
        quota = {"type": "rate_limit_event", "rate_limit_info": {
            "rateLimitType": "five_hour", "status": "rejected", "resetsAt": reset}}
        self.cli["claude"] = ("import sys\nsys.stdin.readline()\n"
                              f"print({json.dumps(quota)!r})\nprint({json.dumps(limited)!r})\n"
                              "for line in sys.stdin: pass")
        self.cli["codex"] = "import sys\nprint(\"ERROR: You've hit your usage limit.\", file=sys.stderr)\nsys.exit(1)"
        state = self.start_chat()
        self.wait_for(lambda: state.agent_id == "gemini" and state.done and state.quota_pending is None)
        self.assertEqual([r for r, _ in self.launched], ["claude", "codex", "gemini"])
        self.assertIn("Fix the header", self.launched[-1][1][-1])
        self.assertEqual(len(serve.RUNS), 1)
        self.assertEqual(self.defaults, {})
        self.assertEqual(serve._persist_json_load(serve._QUOTA_PATH)["claude"], reset)
        self.assertEqual(serve._agent_default_runtime(), "gemini")
        seq = next(e["seq"] for e in state.events if e["type"] == "user_message")
        code, _ = self.post(f"/__run/{state.run_id}/resume", text="Duplicate",
                            execution={"runtime": "auto", "afterLimit": seq})
        self.assertEqual(code, 409)
        self.assertEqual(len(self.launched), 3)
        with patch.object(serve.time, "time", return_value=reset + 1):
            self.cache["at"] = reset
            self.assertEqual(serve._agent_default_runtime(), "claude")

    def test_exhausted_all_stops_and_explicit_choice_still_runs(self):
        for runtime in ("claude", "codex", "gemini"):
            self.window(runtime)
        self.assertIsNone(self.preview())
        self.assertEqual(self.post(agentId="auto", prompt="test")[0], 409)
        self.assertEqual(self.launched, [])
        self.defaults["agent"] = {"provider": "anthropic", "model": "sonnet"}
        self.assertEqual(serve._agent_default_runtime(), "claude")
        self.cli["claude"] = "import sys\nsys.stdin.readline()\nprint(" + repr(json.dumps({
            "type": "result", "subtype": "success", "is_error": True, "result": "You've hit your weekly limit"})) + ")"
        state = self.start_chat("claude", model="sonnet", modelChosen=True)
        self.wait_for(lambda: state.done)
        self.assertEqual(state.model, "sonnet")
        self.assertEqual(self.resets.keys(), {"claude"})
        self.assertEqual(len(self.launched), 1)
        self.cache["rows"].clear()
        self.resets.clear()
        self.auth.update(codex=False, gemini=None)
        state = self.start_chat()
        self.wait_for(lambda: state.done and state.quota_pending is None)
        self.assertTrue(any(e["data"].get("detail") == serve._AUTO_UNAVAILABLE for e in state.events))
        self.assertEqual(len(self.launched), 2)

    def test_temporary_failures_and_recovered_turns_do_not_trigger_a_handoff(self):
        user = {"seq": 0, "type": "user_message", "data": {"text": "Fix the header"}}
        def agent(**data):
            return {"type": "agent", "data": data}
        for msg in ("RESOURCE_EXHAUSTED", "429 Too Many Requests", "You've hit your rate limit",
                    "Quota exceeded for requests per minute", "temporarily exceeded your current quota"):
            with self.subTest(msg=msg):
                self.assertIsNone(chat_quota.terminal_limit([user, agent(type="error", message=msg)]))
        limit = agent(type="error", message="You've hit your session limit")
        self.assertIsNone(chat_quota.terminal_limit([user, limit, agent(type="tool_use")]))
        self.assertIsNone(chat_quota.terminal_limit([user, limit, agent(type="status", label="done", result="Fixed")]))
        self.assertIsNone(chat_quota.terminal_limit([user, agent(type="error", sidechain=True, message=limit["data"]["message"])]))
        rejected = agent(type="status", quotaWindow="five_hour", quotaReset=12345)
        failed = agent(type="status", label="error", result="Request failed")
        self.assertEqual(chat_quota.terminal_limit([user, rejected, failed]), (0, "Session limit reached", 12345))


if __name__ == "__main__":
    unittest.main()

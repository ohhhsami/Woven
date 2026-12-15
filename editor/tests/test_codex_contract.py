"""Codex spawns are held to the same agent contract Claude Code enforces.

An agent without Task in its `tools:` line cannot start agents; one without a
write tool cannot edit; the harness hooks run for codex through a generated
CODEX_HOME config (codex_hooks.py) and the gate (.claude/hooks/cli-gate.py).
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
ROOT = EDITOR.parent
sys.path.insert(0, str(EDITOR))
import agent_catalog
import codex_hooks
import serve

GATE = ROOT / ".claude" / "hooks" / "cli-gate.py"


def agent(name):
    return (ROOT / ".claude" / "agents" / (name + ".md")).read_text(encoding="utf-8")


class ToolsLine(unittest.TestCase):
    def test_leaf_and_dispatcher(self):
        self.assertFalse(agent_catalog.can_dispatch(agent("visual-verifier")))
        self.assertTrue(agent_catalog.report_only(agent("visual-verifier")))
        self.assertTrue(agent_catalog.can_dispatch(agent("visual-orchestrator")))
        self.assertFalse(agent_catalog.report_only(agent("visual-orchestrator")))

    def test_no_tools_line_means_every_tool(self):
        text = "---\nname: x\n---\nbody"
        self.assertTrue(agent_catalog.can_dispatch(text))
        self.assertFalse(agent_catalog.report_only(text))


class NestedDispatch(unittest.TestCase):
    def state(self, run_id, kind, parent=None):
        s = serve.RunState(run_id, None, "codex", "main", kind, run_id, project_root="/tmp")
        s.parent_run_id = parent
        return s

    def runs(self, *states):
        return patch.dict(serve.RUNS, {s.run_id: s for s in states}, clear=True)

    def test_leaf_cannot_dispatch(self):
        with self.runs(self.state("chat", "freeform"),
                       self.state("vv", "planner:visual-verifier", "chat")):
            reason = serve._nested_dispatch_refusal("vv", "visual-verifier")
        self.assertIn("cannot start other agents", reason)

    def test_node_run_naming_a_worker_cannot_dispatch(self):
        node = self.state("n1", "node-agent")
        node.agent_type = "photography-style-enricher"
        free = self.state("n2", "node-agent")   # a user's own agent node: no type
        with self.runs(node, free):
            self.assertIn("cannot start other agents",
                          serve._nested_dispatch_refusal("n1", "visual-verifier"))
            self.assertIsNone(serve._nested_dispatch_refusal("n2", "visual-verifier"))

    def test_contract_env_unknown_type_keeps_rights(self):
        self.assertEqual(serve._contract_env({}, "not-an-agent"), {})
        self.assertEqual(serve._contract_env({}, None), {})
        self.assertEqual(serve._contract_env({}, "../x"), {})

    def test_main_chat_and_orchestrator_can(self):
        with self.runs(self.state("chat", "freeform"),
                       self.state("vo", "planner:visual-orchestrator", "chat")):
            self.assertIsNone(serve._nested_dispatch_refusal("chat", "visual-verifier"))
            self.assertIsNone(serve._nested_dispatch_refusal("vo", "raster-foreground"))
            self.assertIsNone(serve._nested_dispatch_refusal(None, "visual-verifier"))

    def test_type_cannot_repeat_in_its_chain(self):
        with self.runs(self.state("vo", "planner:visual-orchestrator"),
                       self.state("cv", "planner:woven:creative-visual-orchestrator", "vo")):
            reason = serve._nested_dispatch_refusal("cv", "visual-orchestrator")
        self.assertIn("would loop", reason)

    def test_depth_cap(self):
        names = ["visual-orchestrator", "creative-visual-orchestrator", "scene-3d-orchestrator",
                 "illustration-orchestrator"]
        states, parent = [], None
        for i, name in enumerate(names):
            states.append(self.state("p%d" % i, "planner:" + name, parent))
            parent = "p%d" % i
        with self.runs(*states):
            reason = serve._nested_dispatch_refusal(parent, "shader-orchestrator")
        self.assertIn("levels deep", reason)


class GeneratedConfig(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.real = Path(d.name) / "real"
        self.home = Path(d.name) / "home"
        self.real.mkdir()
        self.home.mkdir()
        (self.real / "config.toml").write_text('model = "x"\n[features]\nmemories = false\n')
        os.symlink(self.real / "config.toml", self.home / "config.toml")
        self.calls = []

    def prober(self, codex_bin, home, cwd, gate):
        self.calls.append(home)
        return [(str(Path(home) / "config.toml") + ":pre_tool_use:0:0", "sha256:aa")]

    def ensure(self):
        return codex_hooks.ensure_config(str(self.home), str(self.real), "/g/cli-gate.py",
                                         "codex", "/w", prober=self.prober)

    def test_user_config_kept_hooks_added_link_replaced(self):
        self.assertTrue(self.ensure())
        dst = self.home / "config.toml"
        self.assertFalse(dst.is_symlink())
        text = dst.read_text()
        self.assertTrue(text.startswith('model = "x"'))
        self.assertIn('command = "/g/cli-gate.py"', text)
        self.assertIn('trusted_hash = "sha256:aa"', text)
        # The user's own file is untouched.
        self.assertNotIn("cli-gate", (self.real / "config.toml").read_text())

    def test_codex_model_changes_do_not_change_woven_default(self):
        self.ensure()
        self.ensure()
        self.assertEqual(len(self.calls), 1)
        (self.real / "config.toml").write_text('model = "y"\n')
        self.ensure()
        self.assertEqual(len(self.calls), 2)
        self.assertIn('model = "x"', (self.home / "config.toml").read_text())
        self.assertIn('model = "y"', (self.real / "config.toml").read_text())

    def test_only_codex_model_changes_do_not_reprobe(self):
        self.ensure()
        path = self.real / "config.toml"
        path.write_text(path.read_text().replace('"x"', '"y"'))
        self.ensure()
        self.assertEqual(len(self.calls), 1)

    def test_woven_model_and_effort_edits_survive_shared_config_sync(self):
        self.ensure()
        dst = self.home / "config.toml"
        dst.write_text(dst.read_text().replace('model = "x"',
                       'model = "woven-model"\nmodel_reasoning_effort = "low"'))
        shared = 'model = "codex-model"\nmodel_reasoning_effort = "high"\n[features]\nmemories = true\n'
        (self.real / "config.toml").write_text(shared)
        self.ensure()
        text = dst.read_text()
        self.assertIn('model = "woven-model"', text)
        self.assertIn('model_reasoning_effort = "low"', text)
        self.assertIn('memories = true', text)
        self.assertNotIn('codex-model', text)
        self.assertEqual((self.real / "config.toml").read_text(), shared)
        self.ensure()
        self.assertEqual(len(self.calls), 2)

    def test_absent_woven_defaults_stay_absent(self):
        self.ensure()
        dst = self.home / "config.toml"
        dst.write_text(dst.read_text().replace('model = "x"\n', ''))
        self.ensure()
        self.assertNotIn('model =', dst.read_text())

    def test_model_defaults_preserve_quoted_keys_and_nested_models(self):
        defaults, rest = codex_hooks.split_model_defaults(
            '\"model\" = \'woven\' # keep\n\'model_reasoning_effort\' = "low"\n'
            '[profiles.other]\nmodel = "nested"\n')
        self.assertIn('\"model\" = \'woven\' # keep', defaults)
        self.assertIn("'model_reasoning_effort'", defaults)
        self.assertEqual(rest, '[profiles.other]\nmodel = "nested"\n')

    def test_failed_probe_is_not_retried_and_fails_open(self):
        def broken(*a):
            self.calls.append(1)
            raise RuntimeError("no codex")
        for _ in range(2):
            ok = codex_hooks.ensure_config(str(self.home), str(self.real), "/g", "codex", "/w", prober=broken)
            self.assertFalse(ok)
        self.assertEqual(len(self.calls), 1)

    def test_toml_string_survives_emoji_and_quotes(self):
        value = serve._toml_basic_string('a "q" \\ \n tab\t \U0001F600 \x7f')
        self.assertNotIn("\\ud83d", value)
        self.assertIn("\\u007f", value)


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The same registrations serve.py:_ensure_harness_settings writes,
        # pointed at this checkout's hooks.
        hooks = ROOT / ".claude" / "hooks"
        cls.settings = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"hooks": {"PreToolUse": [
            {"matcher": "Read|mcp__claude_preview__preview_screenshot",
             "hooks": [{"type": "command", "command": str(hooks / "require-visual-delegation.py")}]},
            {"matcher": "Bash", "hooks": [{"type": "command", "command": str(hooks / "guard-shared-tree.py")}]},
            {"matcher": "Bash", "hooks": [{"type": "command", "command": str(hooks / "guard-task-wait.py")}]},
        ]}}, cls.settings)
        cls.settings.close()

    @classmethod
    def tearDownClass(cls):
        os.unlink(cls.settings.name)

    def run_gate(self, payload, **env):
        full = dict(os.environ, WOVEN_HARNESS_SETTINGS=self.settings.name)
        for key in ("TH_CAN_DISPATCH", "TH_REPORT_ONLY", "TH_SPAWN_KIND", "TH_PLANNER_TYPE", "TH_VISUAL_GUARD"):
            full.pop(key, None)
        full.update(env)
        payload = dict({"hook_event_name": "PreToolUse", "cwd": str(ROOT), "session_id": "t"}, **payload)
        proc = subprocess.run([sys.executable, str(GATE)], input=json.dumps(payload),
                              capture_output=True, text=True, env=full, timeout=60)
        return proc.returncode, proc.stdout, proc.stderr

    def bash(self, command, **env):
        return self.run_gate({"tool_name": "Bash", "tool_input": {"command": command}}, **env)

    def test_leaf_cannot_post_dispatch(self):
        cmd = "curl -s -X POST \"$TH_DAEMON_URL/__dispatch_planner?project=p\" -d '{}'"
        self.assertEqual(self.bash(cmd, TH_CAN_DISPATCH="0", TH_SPAWN_KIND="planner")[0], 2)
        self.assertEqual(self.bash(cmd, TH_CAN_DISPATCH="1", TH_SPAWN_KIND="planner")[0], 0)
        # Polling a result is not a dispatch.
        poll = "curl -s \"$TH_DAEMON_URL/__dispatch_planner/result?project=p&runId=x\""
        self.assertEqual(self.bash(poll, TH_CAN_DISPATCH="0")[0], 0)

    def test_helper_counts_as_dispatch(self):
        cmd = "python3 /x/editor/tools/woven_dispatch.py --project p visual-qa <<'BRIEF'\nx\nBRIEF"
        self.assertEqual(self.bash(cmd, TH_CAN_DISPATCH="0")[0], 2)
        self.assertEqual(self.bash(cmd, TH_CAN_DISPATCH="1")[0], 0)

    def test_report_only_cannot_patch(self):
        patch_text = "*** Begin Patch\n*** Update File: source/x.html\n@@\n-a\n+b\n*** End Patch\n"
        code, _, err = self.run_gate({"tool_name": "apply_patch", "tool_input": {"command": patch_text}},
                                     TH_REPORT_ONLY="1", TH_SPAWN_KIND="planner")
        self.assertEqual(code, 2)
        self.assertIn("report-only", err)

    def test_claude_hooks_run_for_codex(self):
        # guard-shared-tree.py blocks discarding the shared tree.
        self.assertEqual(self.bash("git checkout -- .")[0], 2)
        self.assertEqual(self.bash("git status")[0], 0)

    def test_visual_delegation_main_vs_worker(self):
        shot = {"tool_name": "view_image", "tool_input": {"path": "/tmp/shot.png"}}
        self.assertEqual(self.run_gate(shot)[0], 2)
        self.assertEqual(self.run_gate(shot, TH_SPAWN_KIND="planner", TH_PLANNER_TYPE="visual-verifier")[0], 0)
        # A node run is a thread of its own on Claude: it delegates looking too.
        self.assertEqual(self.run_gate(shot, TH_SPAWN_KIND="node-agent")[0], 2)

    def test_unknown_tool_and_bad_input_pass(self):
        self.assertEqual(self.run_gate({"tool_name": "update_plan", "tool_input": {}})[0], 0)
        proc = subprocess.run([sys.executable, str(GATE)], input="not json", capture_output=True, text=True,
                              env=dict(os.environ, WOVEN_HARNESS_SETTINGS=self.settings.name))
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()


class DispatchHelper(unittest.TestCase):
    """tools/woven_dispatch.py against a fake daemon."""

    def serve(self, handler_cls):
        import http.server, threading
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:%d" % server.server_address[1]

    def helper(self, daemon, brief, kind="visual-qa"):
        proc = subprocess.run([sys.executable, str(EDITOR / "tools" / "woven_dispatch.py"), "--daemon", daemon,
                               "--project", "p", "--parent", "r1", kind], input=brief,
                              capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout

    def test_brief_with_quotes_reaches_daemon_and_result_prints(self):
        import http.server
        seen = {}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                seen["query"] = self.path
                seen["body"] = json.loads(self.rfile.read(int(self.headers["content-length"])))
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'event: planner-dispatched\ndata: {"runId": "c1"}\n\n')
                self.wfile.write(b'event: agent\ndata: {"type": "text_delta"}\n\n')
                self.wfile.write(b'event: planner-done\ndata: {"output": "VISUAL-QA: pass", "exitCode": 0}\n\n')

        code, out = self.helper(self.serve(H), "Check the user's \"Award\" column; it's new.")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "VISUAL-QA: pass")
        self.assertEqual(seen["body"], {"type": "visual-qa", "brief": "Check the user's \"Award\" column; it's new."})
        self.assertIn("parent=r1", seen["query"])

    def test_refusal_is_reported_not_retried(self):
        import http.server
        posts = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                posts.append(1)
                body = json.dumps({"error": "visual-verifier is a worker that does its job itself"}).encode()
                self.send_response(409)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        code, out = self.helper(self.serve(H), "brief")
        self.assertEqual(code, 1)
        self.assertIn("worker that does its job itself", out)
        self.assertEqual(len(posts), 1)

    def test_dropped_stream_polls_result_once_dispatched(self):
        import http.server
        posts = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                posts.append(1)
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'event: planner-dispatched\ndata: {"runId": "c2"}\n\n')
                # connection closes before planner-done

            def do_GET(self):
                body = json.dumps({"runId": "c2", "done": True, "output": "late verdict"}).encode()
                self.send_response(200)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        code, out = self.helper(self.serve(H), "brief")
        self.assertEqual((code, out.strip(), len(posts)), (0, "late verdict", 1))


class CodexSpawnShape(unittest.TestCase):
    """What every codex spawn gets from _spawn_runtime_process."""

    def spawn(self, prompt, mode="exec"):
        with patch.object(serve, "_mcp_servers_for_spawn", return_value={}), \
             patch.object(serve.subprocess, "Popen") as popen:
            serve._spawn_runtime_process("codex", ["/bin/codex", "exec", "--sandbox", "danger-full-access", prompt],
                                         driver_mode=mode, env={}, cwd="/w")
        return popen.call_args.args[0]

    def test_preamble_becomes_developer_instructions(self):
        argv = self.spawn(serve.HARNESS_PREAMBLE_OPEN + "RULES \"x\"" + serve.HARNESS_PREAMBLE_CLOSE
                          + "===== USER REQUEST =====\nfix it")
        self.assertEqual(argv[-1], "===== USER REQUEST =====\nfix it")
        i = argv.index("developer_instructions=" + serve._toml_basic_string('RULES "x"'))
        self.assertEqual(argv[i - 1], "-c")

    def test_plain_prompt_untouched_and_user_extras_off(self):
        argv = self.spawn("just the new message")
        self.assertEqual(argv[-1], "just the new message")
        self.assertFalse(any(a.startswith("developer_instructions=") for a in argv))
        for flag in ("features.plugins=false", "features.apps=false", "features.computer_use=false"):
            self.assertIn(flag, argv)

    def test_split_needs_both_markers(self):
        self.assertEqual(serve._split_harness_preamble(serve.HARNESS_PREAMBLE_OPEN + "no end"),
                         (None, serve.HARNESS_PREAMBLE_OPEN + "no end"))

    def test_economy_effort_only_on_codex(self):
        fast = {"reasoning": "low"}
        self.assertEqual(serve._codex_effort_args("codex", fast), ["-c", 'model_reasoning_effort="low"'])
        self.assertEqual(serve._codex_effort_args("claude", fast), [])
        self.assertEqual(serve._codex_effort_args("codex", {"reasoning": None}), [])
        self.assertEqual(serve._codex_effort_args("codex", None), [])

    def test_planner_contract_env(self):
        env = serve._planner_contract_env({}, "visual-verifier")
        self.assertEqual((env["TH_SPAWN_KIND"], env["TH_CAN_DISPATCH"], env["TH_REPORT_ONLY"]), ("planner", "0", "1"))
        env = serve._planner_contract_env({}, "visual-orchestrator")
        self.assertEqual((env["TH_CAN_DISPATCH"], env["TH_REPORT_ONLY"]), ("1", "0"))


class CodexTurnResult(unittest.TestCase):
    """A finished codex turn reports its final answer, as Claude's result does."""

    def driver(self):
        import runtime_drivers
        d = runtime_drivers.CodexDriver.__new__(runtime_drivers.CodexDriver)
        runtime_drivers.ProcessDriver.__init__(d)
        d.session_id, d.completed_turns = "t", set()
        return d

    def statuses(self, d):
        out = []
        while not d.stdout.queue.empty():
            ev = json.loads(d.stdout.queue.get())["event"]
            if ev.get("type") == "status":
                out.append(ev)
        return out

    def test_done_carries_last_message_and_error_stays_error(self):
        d = self.driver()
        d.notification("turn/started", {"threadId": "t", "turn": {"id": "u1"}})
        d.notification("item/completed", {"threadId": "t", "item": {"type": "agentMessage", "id": "a", "text": "first"}})
        d.notification("item/completed", {"threadId": "t", "item": {"type": "agentMessage", "id": "b", "text": "final answer"}})
        d.notification("turn/completed", {"threadId": "t", "turn": {"id": "u1", "status": "completed"}})
        done = self.statuses(d)[-1]
        self.assertEqual((done["label"], done["result"]), ("done", "final answer"))
        d.notification("turn/started", {"threadId": "t", "turn": {"id": "u2"}})
        d.notification("turn/completed", {"threadId": "t", "turn": {"id": "u2", "status": "failed", "error": {"message": "x"}}})
        failed = self.statuses(d)[-1]
        self.assertEqual((failed["label"], failed["result"]), ("error", {"message": "x"}))


class ClaudePlannerHooks(unittest.TestCase):
    def test_claude_planner_spawn_loads_harness_settings(self):
        from types import SimpleNamespace
        handler = SimpleNamespace(
            _read_json_body=lambda **kwargs: {"type": "visual-verifier", "brief": "Check atlas"},
            _reply=lambda status, body: (status, body))
        with patch.object(serve, "resolve_project_root", return_value="/fixture"), \
             patch.object(serve, "detect_agent_bin", side_effect=lambda name: "/mock/claude" if name == "claude" else None), \
             patch.object(serve, "_agent_default_runtime", return_value="claude"), \
             patch.object(serve, "_ensure_harness_settings", return_value="/fixture/settings-harness.json"), \
             patch.object(serve, "_mcp_config_spawn_args", return_value=[]), \
             patch.object(serve, "_agents_plugin_spawn_args", return_value=[]), \
             patch.object(serve, "_build_child_env", return_value={}), \
             patch.object(serve.subprocess, "Popen", side_effect=RuntimeError("captured, no spawn")) as spawn:
            serve.H._dispatch_planner(handler, {})
        argv = spawn.call_args.args[0]
        self.assertEqual(argv[argv.index("--settings") + 1], "/fixture/settings-harness.json")
        self.assertEqual(spawn.call_args.kwargs["env"]["TH_SPAWN_KIND"], "planner")


class CodexNodeRun(unittest.TestCase):
    def spawn(self, agent_type):
        from types import SimpleNamespace
        handler = SimpleNamespace(_parent_run_id=None)
        with patch.object(serve, "detect_agent_bin", side_effect=lambda name: "/mock/codex" if name == "codex" else None), \
             patch.object(serve, "_agent_default_runtime", return_value="codex"), \
             patch.object(serve, "_codex_mcp_spawn_args", return_value=[]), \
             patch.object(serve, "_mcp_servers_for_spawn", return_value={}), \
             patch.object(serve, "_build_child_env", return_value={"WOVEN_CODEX_DRIVER": "exec"}), \
             patch.object(serve, "_preamble_pick_for", return_value=None), \
             patch.object(serve.subprocess, "Popen", side_effect=RuntimeError("captured, no spawn")) as popen:
            try:
                serve.H._spawn_node_agent(handler, project_root="/fixture", project_id="p", branch="main",
                                          node_id="pe_photo_x", system_prompt="Do the slot.", prompt_text="go",
                                          title="t", bare=True, agent_type=agent_type)
            except Exception:
                pass
        return popen.call_args.args[0], popen.call_args.kwargs["env"]

    def test_worker_node_gets_worker_contract(self):
        argv, env = self.spawn("photography-style-enricher")
        joined = "\n".join(argv)
        self.assertIn("You are a worker subagent", joined)
        self.assertNotIn("woven_dispatch.py", joined)
        self.assertIn("features.multi_agent=false", argv)
        self.assertEqual((env["TH_SPAWN_KIND"], env["TH_CAN_DISPATCH"]), ("node-agent", "0"))

    def test_untyped_node_keeps_dispatch(self):
        argv, env = self.spawn(None)
        joined = "\n".join(argv)
        self.assertIn("woven_dispatch.py", joined)
        self.assertNotIn("features.multi_agent=false", argv)
        self.assertNotIn("TH_CAN_DISPATCH", env)


class CodexHelperCompletion(unittest.TestCase):
    def run_helper(self, extra=None, guest_env=None):
        from types import SimpleNamespace
        with patch.object(serve, "detect_agent_bin", return_value="/mock/codex"), \
             patch.object(serve, "_guest_cli_env", return_value=guest_env), \
             patch.object(serve, "_ensure_sanitised_codex_home", return_value="/woven/.codex-home"), \
             patch.object(serve.helper_jobs, "run", return_value=SimpleNamespace(returncode=0, stdout="ok\n", stderr="")) as run:
            serve._codex_cli_complete([{"role": "system", "content": "Be a tester."},
                                       {"role": "user", "content": "Open the page."}], extra_args=extra)
        return run.call_args.args[0], run.call_args.kwargs["env"]

    def test_tool_helper_isolated_like_its_claude_twin(self):
        argv, env = self.run_helper()
        self.assertIn("developer_instructions=" + serve._toml_basic_string("Be a tester."), argv)
        self.assertEqual(argv[-1], "[USER]\nOpen the page.")
        for flag in ("features.hooks=false", "features.plugins=false", "features.apps=false",
                     "features.computer_use=false"):
            self.assertIn(flag, argv)
        self.assertEqual(env["CODEX_HOME"], "/woven/.codex-home")

    def test_guest_keeps_its_own_home(self):
        _, env = self.run_helper(guest_env={"CODEX_HOME": "/tmp/guest", "OPENAI_API_KEY": "k"})
        self.assertEqual(env["CODEX_HOME"], "/tmp/guest")

    def test_text_only_helper_unchanged(self):
        argv, env = self.run_helper(extra=["--ignore-user-config"])
        self.assertNotIn("features.hooks=false", argv)
        self.assertIsNone(env)


class GeminiAndOpenCodeGate(unittest.TestCase):
    """cli-gate.py with Gemini's and OpenCode's tool names and events."""

    def setUp(self):
        Gate.setUpClass()
        self.addCleanup(Gate.tearDownClass)
        self.g = Gate()

    def test_gemini_shell_dispatch_and_report_only(self):
        cmd = {"command": "curl -X POST http://127.0.0.1:1/__dispatch_planner -d '{}'"}
        self.assertEqual(self.g.run_gate({"hook_event_name": "BeforeTool", "tool_name": "run_shell_command",
                                          "tool_input": cmd}, TH_CAN_DISPATCH="0")[0], 2)
        write = {"hook_event_name": "BeforeTool", "tool_name": "write_file",
                 "tool_input": {"file_path": "source/x.html", "content": "x"}}
        self.assertEqual(self.g.run_gate(write, TH_REPORT_ONLY="1")[0], 2)
        self.assertEqual(self.g.run_gate(write)[0], 0)

    def test_native_subagent_tools_blocked_for_workers_only(self):
        for tool in ("task", "invoke_agent", "codebase_investigator"):
            call = {"tool_name": tool, "tool_input": {"prompt": "x"}}
            self.assertEqual(self.g.run_gate(call, TH_CAN_DISPATCH="0")[0], 2, tool)
            self.assertEqual(self.g.run_gate(call, TH_CAN_DISPATCH="1")[0], 0, tool)

    def test_shared_hooks_run_for_each_cli(self):
        for tool in ("run_shell_command", "bash"):
            self.assertEqual(self.g.run_gate({"tool_name": tool, "tool_input": {"command": "git checkout -- ."}})[0], 2)
        for tool, key in (("read_file", "file_path"), ("read", "filePath")):
            shot = {"tool_name": tool, "tool_input": {key: "/tmp/shot.png"}}
            self.assertEqual(self.g.run_gate(shot)[0], 2, tool)
            self.assertEqual(self.g.run_gate(shot, TH_SPAWN_KIND="planner")[0], 0, tool)


class GeminiAndOpenCodeSpawn(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        shared = self.root / "shared" / ".gemini"
        shared.mkdir(parents=True)
        (shared / "settings.json").write_text("{}")
        (shared / "GEMINI.md").write_text("my own global note")
        patch.object(serve, "CLI_RUNS_DIR", str(self.root / "runs")).start()
        self.addCleanup(patch.stopall)

    def prompt(self):
        return serve.HARNESS_PREAMBLE_OPEN + "WOVEN RULES" + serve.HARNESS_PREAMBLE_CLOSE + "===== USER REQUEST =====\nhi"

    def spawn(self, runtime, argv):
        with patch.object(serve, "_mcp_servers_for_spawn", return_value={}), \
             patch.object(serve, "_ensure_gemini_home", return_value=str(self.root / "shared")), \
             patch.object(serve, "_opencode_run_supports_auto", return_value=True), \
             patch.object(serve.subprocess, "Popen") as popen:
            serve._spawn_runtime_process(runtime, argv, driver_mode="headless" if runtime == "gemini" else "run",
                                         env={"TH_RUN_ID": "run1"}, cwd="/w")
        return popen.call_args.args[0], popen.call_args.kwargs["env"]

    def test_gemini_instructions_become_a_run_context_file(self):
        argv, env = self.spawn("gemini", ["/bin/gemini", "--output-format", "stream-json", self.prompt()])
        self.assertTrue(argv[-1].startswith("--prompt="))
        self.assertTrue(argv[-1].endswith("===== USER REQUEST =====\nhi"))
        self.assertNotIn("WOVEN RULES", argv[-1])
        home = Path(env["GEMINI_CLI_HOME"])
        memory = (home / ".gemini" / "GEMINI.md").read_text()
        self.assertTrue(memory.startswith("WOVEN RULES"))
        self.assertIn("my own global note", memory)
        self.assertTrue((home / ".gemini" / "settings.json").is_symlink())
        # A same-session resume sends only the message; the run's file stays.
        argv, env = self.spawn("gemini", ["/bin/gemini", "--output-format", "stream-json", "next"])
        self.assertEqual(Path(env["GEMINI_CLI_HOME"]), home)

    def test_opencode_plugin_env(self):
        argv, env = self.spawn("opencode", ["/bin/opencode", "run", "--format", "json", self.prompt()])
        self.assertEqual(argv[-1], "===== USER REQUEST =====\nhi")
        self.assertEqual(Path(env["WOVEN_SYSTEM_FILE"]).read_text(), "WOVEN RULES")
        self.assertEqual(env["WOVEN_CLI_GATE"], serve.CLI_GATE_HOOK)
        self.assertEqual(env["OPENCODE_DISABLE_CLAUDE_CODE"], "1")
        self.assertIn("WOVEN_TRANSCRIPT_FILE", env)

    def test_gemini_hooks_merge_once(self):
        user = {"BeforeTool": [{"matcher": "x", "hooks": [{"type": "command", "command": "/mine"}]}]}
        once = serve._gemini_hooks(user)
        twice = serve._gemini_hooks(once)
        self.assertEqual(once, twice)
        self.assertEqual(once["BeforeTool"][0]["hooks"][0]["command"], "/mine")
        self.assertEqual(once["BeforeTool"][-1]["hooks"][0]["command"], serve.CLI_GATE_HOOK)
        self.assertIn("AfterTool", once)

    def test_opencode_variants_only_when_the_model_has_them(self):
        with patch.dict(serve._OPENCODE_VARIANTS, {"rows": {"p/m": ["high", "low"]}}, clear=True):
            self.assertEqual(serve._codex_effort_args("opencode", {"reasoning": "low", "model": "p/m"}),
                             ["--variant", "low"])
            self.assertEqual(serve._codex_effort_args("opencode", {"reasoning": "low", "model": "p/other"}), [])
            self.assertEqual(serve._codex_effort_args("opencode", {"reasoning": "low", "model": None}), [])


class SingleShotTurnClose(unittest.TestCase):
    def state(self, *events):
        s = serve.RunState("r", None, "gemini", "main", "freeform", "t", project_root="/tmp")
        for kind, data in events:
            s.append(kind, data)
        return s

    def last_status(self, s):
        return [e["data"] for e in s.events if e["type"] == "agent" and e["data"].get("type") == "status"][-1]

    def test_done_carries_the_turn_text(self):
        s = self.state(("user_message", {"text": "q"}), ("agent", {"type": "status", "label": "starting"}),
                       ("agent", {"type": "text_delta", "delta": "the "}),
                       ("agent", {"type": "text_delta", "delta": "answer"}))
        serve._close_single_shot_turn(s, 0)
        self.assertEqual((self.last_status(s)["label"], self.last_status(s)["result"]), ("done", "the answer"))

    def test_failure_and_existing_close_and_stop(self):
        s = self.state(("user_message", {"text": "q"}), ("agent", {"type": "status", "label": "starting"}))
        serve._close_single_shot_turn(s, 1)
        self.assertEqual(self.last_status(s)["label"], "error")
        n = len(s.events)
        serve._close_single_shot_turn(s, 0)
        self.assertEqual(len(s.events), n, "a closed turn is not closed twice")
        s = self.state(("user_message", {"text": "q"}))
        s.stop_reason = "user-stop"
        serve._close_single_shot_turn(s, 143)
        self.assertEqual(len([e for e in s.events if e["type"] == "agent"]), 0)


class OpenCodeManagedConfig(unittest.TestCase):
    def test_plugin_is_loaded(self):
        with patch.object(serve, "_mcp_servers_for_spawn", return_value={}), \
             patch.object(serve, "_opencode_anthropic_models", return_value=[]), \
             patch.object(serve, "INSTALL_ROOT", tempfile.mkdtemp()):
            path = serve._ensure_opencode_mcp_config()
        with open(path) as f:
            cfg = json.load(f)
        self.assertEqual(cfg["plugin"], ["file://" + serve.OPENCODE_WOVEN_PLUGIN])
        self.assertTrue(os.path.isfile(serve.OPENCODE_WOVEN_PLUGIN))

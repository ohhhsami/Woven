"""Codex spawns are held to the same agent contract Claude Code enforces.

An agent without Task in its `tools:` line cannot start agents; one without a
write tool cannot edit; the harness hooks run for codex through a generated
CODEX_HOME config (codex_hooks.py) and the gate (.claude/hooks/codex-gate.py).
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

GATE = ROOT / ".claude" / "hooks" / "codex-gate.py"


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
        return codex_hooks.ensure_config(str(self.home), str(self.real), "/g/codex-gate.py",
                                         "codex", "/w", prober=self.prober)

    def test_user_config_kept_hooks_added_link_replaced(self):
        self.assertTrue(self.ensure())
        dst = self.home / "config.toml"
        self.assertFalse(dst.is_symlink())
        text = dst.read_text()
        self.assertTrue(text.startswith('model = "x"'))
        self.assertIn('command = "/g/codex-gate.py"', text)
        self.assertIn('trusted_hash = "sha256:aa"', text)
        # The user's own file is untouched.
        self.assertNotIn("codex-gate", (self.real / "config.toml").read_text())

    def test_probes_once_until_user_config_changes(self):
        self.ensure()
        self.ensure()
        self.assertEqual(len(self.calls), 1)
        (self.real / "config.toml").write_text('model = "y"\n')
        self.ensure()
        self.assertEqual(len(self.calls), 2)
        self.assertIn('model = "y"', (self.home / "config.toml").read_text())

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

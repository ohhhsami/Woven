"""The Caretaker on every agent CLI: it follows the user's agent CLI, its
workers and image checker start there with only the Woven browser (read only)
and none of the CLI's own subagents, browser or image tools, and its thread
keeps its rules and limits when it resumes. No CLI or model calls."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_caretaker_research import ResearchWorkspace  # noqa: E402
from test_taste import serve  # noqa: E402

import agent_browser  # noqa: E402
import caretaker  # noqa: E402

BROWSER = agent_browser.SERVER_ID
OTHER = {"chrome": {"command": "npx", "args": ["chrome-devtools-mcp"]}}


def restrict(off, servers=None, rid="caretaker"):
    return {"id": rid, "servers": dict(servers or {}), "off": list(off)}


def browser_servers():
    spec = agent_browser.mcp_server_spec("woven")
    spec["args"] += ["--no-category-input"]
    return {BROWSER: spec}


class RestrictedSpawnTests(unittest.TestCase):
    """serve.py's restricted spawn on codex, opencode and gemini."""

    def setUp(self):
        self.install = tempfile.mkdtemp(prefix="rs-install-")
        self.home = tempfile.mkdtemp(prefix="rs-home-")
        self.patches = [patch.object(serve, "INSTALL_ROOT", self.install),
                        patch.object(serve, "_mcp_servers_from_config", return_value=dict(OTHER)),
                        patch.object(serve, "_compact_config", return_value={"runtimeDrivers": {}}),
                        patch.dict(os.environ, {"HOME": self.home, "GEMINI_CLI_HOME": self.home})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        import shutil
        shutil.rmtree(self.install, ignore_errors=True)
        shutil.rmtree(self.home, ignore_errors=True)

    def spawn(self, runtime, argv, r, env=None):
        with patch.object(serve.subprocess, "Popen") as popen, \
             patch.object(serve, "_opencode_run_supports_auto", return_value=True):
            serve._spawn_runtime_process(runtime, list(argv), restrict=r, env=dict(env or {"TH_RUN_ID": "r1"}),
                                         cwd=self.install)
        return popen.call_args.args[0], popen.call_args.kwargs["env"]

    def test_codex_gets_only_its_servers_and_the_features_off(self):
        codex_home = os.path.join(self.home, "codex")
        os.makedirs(codex_home)
        with open(os.path.join(codex_home, "config.toml"), "w") as f:
            f.write('model = "x"\n[mcp_servers.paper]\nurl = "http://x"\n[mcp_servers.node_repl]\ncommand = "n"\n'
                    '[mcp_servers.node_repl.env]\nA = "1"\n[plugins."chrome@openai-bundled"]\nenabled = true\n')
        argv, _ = self.spawn("codex", ["/bin/codex", "exec", "--sandbox", "danger-full-access", "the prompt"],
                             restrict(caretaker.MANAGER_OFF, browser_servers()),
                             env={"TH_RUN_ID": "r1", "CODEX_HOME": codex_home})
        self.assertEqual(argv[-1], "the prompt")
        self.assertIn("--skip-git-repo-check", argv)
        joined = " ".join(argv)
        for feature in ("plugins", "apps", "multi_agent", "browser_use", "browser_use_external", "in_app_browser",
                        "computer_use", "image_generation"):
            self.assertIn("features.%s=false" % feature, joined)
        self.assertIn('web_search="disabled"', argv)
        # bare ids: codex keeps quote marks in a -c key, and a quoted name's tools never reach the model
        self.assertIn('mcp_servers.%s.command="npx"' % BROWSER, argv)
        self.assertFalse(any('mcp_servers."' in a for a in argv))
        args = next(a for a in argv if a.startswith('mcp_servers.%s.args=' % BROWSER))
        self.assertIn("--no-category-input", args)
        env = next(a for a in argv if a.startswith('mcp_servers.%s.env=' % BROWSER))
        self.assertIn('"TH_RUN_ID" = "r1"', env)
        for own in ("paper", "node_repl"):   # the user's own codex servers are switched off
            self.assertIn("mcp_servers.%s.enabled=false" % own, argv)
        self.assertNotIn("chrome", joined.replace("chrome-devtools-mcp", ""), "never the other servers")

    def test_codex_worker_keeps_web_search(self):
        argv, _ = self.spawn("codex", ["/bin/codex", "exec", "p"], restrict(caretaker.WORKER_OFF))
        self.assertNotIn('web_search="disabled"', argv)
        self.assertNotIn("mcp_servers", " ".join(argv), "no servers given, none defined (codex refuses half ones)")

    def test_opencode_variant_switches_the_users_servers_off_and_denies(self):
        cfg_dir = os.path.join(self.home, ".config", "opencode")
        os.makedirs(cfg_dir)
        with open(os.path.join(cfg_dir, "opencode.json"), "w") as f:
            json.dump({"mcp": {"mine": {"type": "local", "command": ["mine"]}}, "model": "zai/glm"}, f)
        with patch.object(serve, "_opencode_anthropic_models", return_value=[]):
            argv, env = self.spawn("opencode", ["/bin/opencode", "run", "--format", "json", "p"],
                                   restrict(caretaker.MANAGER_OFF, rid="caretaker"))
        self.assertEqual(argv[:3], ["/bin/opencode", "run", "--auto"])
        path = env["OPENCODE_CONFIG"]
        self.assertEqual(os.path.basename(path), ".opencode-config-caretaker.json")
        with open(path) as f:
            cfg = json.load(f)
        self.assertEqual(cfg["model"], "zai/glm", "the user's own config is kept")
        self.assertEqual(cfg["mcp"], {"mine": {"type": "local", "command": ["mine"], "enabled": False}})
        for perm in ("edit", "websearch", "task"):
            self.assertEqual(cfg["permission"][perm], "deny")
        self.assertEqual(json.loads(env["OPENCODE_CONFIG_CONTENT"])["mcp"], {}, "no Woven servers either")

    def test_opencode_worker_gets_the_browser(self):
        with patch.object(serve, "_opencode_anthropic_models", return_value=[]):
            _, env = self.spawn("opencode", ["/bin/opencode", "run", "p"],
                                restrict(caretaker.WORKER_OFF, browser_servers(), "caretaker-worker"))
        with open(env["OPENCODE_CONFIG"]) as f:
            cfg = json.load(f)
        self.assertEqual(list(cfg["mcp"]), [BROWSER])
        self.assertIn("--no-category-input", cfg["mcp"][BROWSER]["command"])
        self.assertNotIn("edit", cfg["permission"], "a worker writes its scratch files")
        self.assertEqual(cfg["permission"]["task"], "deny")

    def test_gemini_gets_a_home_of_its_own(self):
        real = os.path.join(self.home, ".gemini")
        os.makedirs(real)
        with open(os.path.join(real, "settings.json"), "w") as f:
            json.dump({"mcpServers": {"mine": {"command": "mine"}}, "tools": {"exclude": ["x"]}}, f)
        argv, env = self.spawn("gemini", ["/bin/gemini", "--output-format", "stream-json", "p"],
                               restrict(caretaker.MANAGER_OFF, rid="caretaker"))
        i = argv.index("--allowed-mcp-server-names")
        self.assertEqual(argv[i + 1], "woven_no_mcp", "names no server")
        self.assertEqual(argv[argv.index("--extensions") + 1], "none", "no extension brings its own")
        self.assertTrue(argv[-1].startswith("--prompt="))
        worker, _ = self.spawn("gemini", ["/bin/gemini", "p"], restrict(caretaker.WORKER_OFF, browser_servers(), "w"))
        self.assertEqual(worker[worker.index("--allowed-mcp-server-names") + 1], BROWSER)
        root = env["GEMINI_CLI_HOME"]
        self.assertEqual(os.path.basename(root), ".gemini-home-caretaker")
        with open(os.path.join(root, ".gemini", "settings.json")) as f:
            cfg = json.load(f)
        self.assertEqual(cfg["mcpServers"], {}, "neither the user's servers nor Woven's")
        self.assertEqual(cfg["tools"]["exclude"], ["x", "write_file", "replace", "google_web_search"])
        shared = serve._ensure_gemini_home()
        with open(os.path.join(shared, ".gemini", "settings.json")) as f:
            self.assertIn("mine", json.load(f)["mcpServers"], "the shared home is untouched")

    def test_unrestricted_spawns_are_unchanged(self):
        argv, _ = self.spawn("codex", ["/bin/codex", "exec", "p"], None,
                             env={"TH_RUN_ID": "r1", "WOVEN_CODEX_DRIVER": "exec"})
        self.assertNotIn("--skip-git-repo-check", argv)
        self.assertIn('mcp_servers.chrome.env.TH_RUN_ID="r1"', argv)
        # None of the restricted limits. The user's own plugins and apps are
        # off on every Woven codex spawn (serve._spawn_runtime_process).
        self.assertNotIn('web_search="disabled"', " ".join(argv))
        self.assertNotIn("features.multi_agent=false", " ".join(argv))
        self.assertIn("features.plugins=false", argv)


class CodexOutputTests(unittest.TestCase):
    """codex 0.166 stderr as Woven's spawns get it (stdin not a terminal)."""
    SAMPLE = ("Reading additional input from stdin...\nOpenAI Codex v0.166.0\n--------\nworkdir: /w\nmodel: m\n"
              "approval: never\nsession id: 01a1a0c2-292a-7560-900e-4f8ec6016a98\n--------\nuser\nthe prompt\n"
              "codex\nI will check.\nexec\n/bin/zsh -lc 'ls' in /w\nsucceeded in 3ms:\na.png\ncodex\n"
              "a.png: PASS, a squashed button.\ntokens used\n6,649\n")

    def parse(self, text):
        parser, events = serve._CodexStderrParser(), []
        for line in text.splitlines():
            evs, raw = parser.feed(line)
            events += evs + [{"type": "text_delta", "delta": r + "\n"} for r in raw]
        events += parser.finish() or []
        return parser, events

    def test_banner_and_usage_footer_stay_out_of_the_reply(self):
        parser, events = self.parse(self.SAMPLE)
        text = "".join(e.get("delta", "") for e in events if e.get("type") == "text_delta")
        self.assertEqual(text, "I will check.\na.png: PASS, a squashed button.\n")
        self.assertEqual(parser.session_id, "01a1a0c2-292a-7560-900e-4f8ec6016a98")
        self.assertEqual([e["name"] for e in events if e.get("type") == "tool_use"], ["exec"])

    def test_browser_calls_and_web_searches_are_steps_of_their_own(self):
        _, events = self.parse(
            "OpenAI Codex v0.166.0\n--------\nworkdir: /w\n--------\nuser\np\ncodex\nLooking.\nexec\n"
            "/bin/zsh -lc 'ls' in /w\nsucceeded in 0ms:\na.png\nweb search: pixel buttons itch.io\n"
            "mcp: reference_browser/new_page started\nmcp: reference_browser/new_page (completed)\n"
            "web search: \nmcp: reference_browser/navigate_page started\nmcp: reference_browser/navigate_page (failed)\n"
            "codex\nDone.\n")
        steps = [(e["type"], e.get("name"), e.get("is_error")) for e in events if e["type"] in ("tool_use", "tool_result")]
        self.assertEqual(steps, [
            ("tool_use", "exec", None), ("tool_result", None, False),
            ("tool_use", "web_search", None), ("tool_result", None, False),
            ("tool_use", "mcp__reference_browser__new_page", None), ("tool_result", None, False),
            ("tool_use", "mcp__reference_browser__navigate_page", None), ("tool_result", None, True)])
        exec_out = next(e for e in events if e["type"] == "tool_result")["content"][0]["text"]
        self.assertNotIn("mcp:", exec_out, "no longer folded into the shell call's output")
        self.assertEqual(caretaker._tool_line({"name": "mcp__reference_browser__new_page", "input": {}}),
                         "Reading in the browser")
        self.assertEqual(caretaker._tool_line({"name": "reference_browser_navigate_page",
                                               "input": {"url": "https://60fps.design/x"}}), "Browsing 60fps.design")

    def test_the_report_is_what_follows_the_last_step(self):
        st = serve.RunState("w1", None, "codex", "main", "freeform", "x", project_id="__system", project_root="/w")
        st.append("user_message", {"text": "go"})
        for ev in self.parse(self.SAMPLE)[1]:
            st.append("agent", ev)
        self.assertEqual(caretaker._worker_report(st), ("a.png: PASS, a squashed button.", ""))


class FakeProc:
    def __init__(self):
        self.stdin = None

    def poll(self):
        return None


class CaretakerOnCodexTests(ResearchWorkspace):
    def setUp(self):
        super().setUp()
        self.spawned = []

        def fake_spawn(rt, argv, restrict=None, **kw):
            self.spawned.append({"runtime": rt, "argv": argv, "restrict": restrict, "stdin": kw.get("stdin")})
            return FakeProc()

        for p in (patch.object(serve, "_agent_default_runtime", return_value="codex"),
                  patch.object(serve, "_agent_default_model", return_value=""),
                  patch.object(serve, "detect_agent_bin", side_effect=lambda a: "/bin/" + a),
                  patch.object(serve, "_spawn_runtime_process", side_effect=fake_spawn),
                  patch.object(serve, "_build_child_env", return_value={}),
                  patch.object(serve, "_drain_stdout", lambda st: None),
                  patch.object(serve, "_drain_stderr", lambda st: None),
                  patch.dict(serve.RUNS, {}, clear=True)):
            p.start()
            self.patches.append(p)

    def test_follows_the_agent_cli(self):
        self.assertEqual(caretaker.runtime(), "codex")
        with patch.object(serve, "_agent_default_runtime", return_value="gemini"):
            self.assertEqual(caretaker.runtime(), "gemini")

    def test_worker_starts_on_codex_with_the_browser(self):
        agent_browser.save_mode("woven")
        run_id, st = caretaker._spawn_agent("MUSE SPEC", "Run key: k. Fetch your brief.", "Muse, run k")
        sp = self.spawned[-1]
        self.assertEqual(sp["runtime"], "codex")
        self.assertEqual(sp["stdin"], serve.subprocess.DEVNULL)
        prompt = sp["argv"][-1]
        self.assertTrue(prompt.startswith("===== HARNESS PREAMBLE =====\nMUSE SPEC"))
        self.assertIn("## Your tools on this CLI", prompt)
        self.assertTrue(prompt.endswith("===== YOUR TASK =====\nRun key: k. Fetch your brief."))
        self.assertEqual(sp["restrict"]["off"], list(caretaker.WORKER_OFF))
        self.assertEqual(list(sp["restrict"]["servers"]), [BROWSER])
        self.assertIn("--no-category-input", sp["restrict"]["servers"][BROWSER]["args"])
        self.assertEqual((st.agent_id, st.scope, st.section), ("codex", "system", caretaker.WORKER_SECTION))
        self.assertEqual(st.events[-1]["data"]["text"], "Run key: k. Fetch your brief.", "the chat shows the message")
        agent_browser.save_mode("off")
        caretaker._spawn_agent("S", "t", "x")
        self.assertEqual(self.spawned[-1]["restrict"]["servers"], {}, "no browser when it is off")

    def test_claude_is_unchanged(self):
        with patch.object(serve, "_agent_default_runtime", return_value="claude"), \
             patch.object(serve, "_claude_user_frame", return_value=b"{}\n"):
            proc = FakeProc()
            proc.stdin = SimpleNamespace(write=lambda b: None, flush=lambda: None)
            serve._spawn_runtime_process.side_effect = \
                lambda rt, argv, restrict=None, **kw: self.spawned.append(
                    {"runtime": rt, "argv": argv, "restrict": restrict, "stdin": kw.get("stdin")}) or proc
            caretaker._spawn_agent("SPEC", "go", "x")
        sp = self.spawned[-1]
        self.assertIsNone(sp["restrict"])
        self.assertEqual(sp["stdin"], serve.subprocess.PIPE)
        self.assertEqual(sp["argv"][sp["argv"].index("--append-system-prompt") + 1], "SPEC")

    def test_manager_rules_per_cli(self):
        argv = caretaker.argv_preamble("codex")
        self.assertIn("/__caretaker/look", argv)
        self.assertNotIn("visual-verifier", argv)
        self.assertIn("## Your tools on this CLI", argv)
        claude = caretaker.manager_prompt()
        self.assertIn("/__caretaker/look", claude)
        self.assertNotIn("visual-verifier", claude)
        self.assertNotIn("{images}", claude + argv)
        self.assertEqual(caretaker.spawn_restrict("caretaker")["off"], list(caretaker.MANAGER_OFF))
        self.assertIsNone(caretaker.spawn_restrict("orchestrators"))
        sig = caretaker._manager_signature()
        with patch.object(serve, "_agent_default_runtime", return_value="claude"):
            self.assertNotEqual(caretaker._manager_signature(), sig, "a new CLI is a fresh session")

    def test_thread_on_another_cli_is_set_aside(self):
        st = SimpleNamespace(agent_id="claude", proc=None, turn_done=True, msg_queue=None)
        with caretaker._LOCK:
            d = caretaker.load()
            d["state"]["threadRunId"] = "old"
            d["state"]["resumeQueue"] = ["chat"]
            caretaker.save(d)
        with patch.object(caretaker, "_state_for", return_value=st):
            busy = SimpleNamespace(agent_id="claude", proc=FakeProc(), turn_done=False, msg_queue=None)
            with patch.object(caretaker, "_state_for", return_value=busy):
                self.assertEqual(caretaker._thread()[0], "old", "a turn in progress finishes first")
            self.assertEqual(caretaker._thread(), (None, None))
        d = caretaker.load()["state"]
        self.assertIsNone(d["threadRunId"])
        self.assertEqual(d["resumeQueue"], [])
        mine = SimpleNamespace(agent_id="codex", proc=None, turn_done=True, msg_queue=None)
        with caretaker._LOCK:
            d = caretaker.load()
            d["state"]["threadRunId"] = "new"
            caretaker.save(d)
        with patch.object(caretaker, "_state_for", return_value=mine):
            self.assertEqual(caretaker._thread(), ("new", mine))

    def test_new_thread_starts_on_the_agent_cli(self):
        posted = []
        with patch.object(caretaker, "_self_post", side_effect=lambda path, body: posted.append(body) or (200, {"runId": "t1"})):
            self.assertEqual(caretaker._create_thread("hello"), ("t1", None))
        self.assertEqual(posted[0]["agentId"], "codex")

    def test_availability_names_the_cli(self):
        with patch.object(serve, "detect_agent_bin", return_value=None):
            av = caretaker.availability(fresh=True)
        self.assertFalse(av["muse"]["ok"])
        self.assertIn("Codex", av["muse"]["reason"])
        with patch.object(serve, "_agent_logged_in", return_value=False):
            self.assertIn("sign in to Codex", caretaker.availability(fresh=True)["caretaker"]["reason"])
        with patch.object(serve, "_agent_logged_in", return_value=True):
            self.assertTrue(caretaker.availability(fresh=True)["muse"]["ok"])

    def test_tool_lines_on_every_cli(self):
        codex = {"name": "exec", "input": {"text": '/bin/zsh -lc "curl -sS \\"$TH_DAEMON_URL/__caretaker/worker?run=k\\"" in /w'}}
        self.assertEqual(caretaker._tool_line(codex), "Reading its brief")
        self.assertEqual(caretaker._tool_line({"name": "bash", "input": {"command": "curl -X POST x/__caretaker/look"}}),
                         "Checking the images")
        self.assertEqual(caretaker._tool_line({"name": "run_shell_command", "input": {"command": "ls"}}),
                         "Running a command")
        self.assertEqual(caretaker._tool_line({"name": "read_file", "input": {"absolute_path": "/a/b.md"}}),
                         "Reading b.md")
        self.assertEqual(caretaker._tool_line({"name": "Bash", "input": {"command": "curl x/__caretaker/drafts"}}),
                         "Reading the review packet")


class LookTests(CaretakerOnCodexTests):
    def setUp(self):
        super().setUp()
        caretaker._LOOK_RUNS.clear()
        # No judge unless a test turns one on, whatever this machine has set up.
        p = patch.object(caretaker, "_look_judge_ready", return_value=False)
        p.start()
        self.patches.append(p)

    def big_picture(self, name, size=(2000, 1000)):
        from PIL import Image
        d = os.path.join(caretaker._root(), "proposals", "p2")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name)
        Image.new("RGB", size, (200, 40, 40)).save(path, "PNG")
        return path

    def wait_done(self, job):
        for _ in range(100):
            out = caretaker.look_wait(job, 1)
            if out["done"] or caretaker._LOOKS[job].get("runId"):
                return out
        raise AssertionError("the check never finished")

    def test_pictures_are_shrunk_before_anything_looks_at_them(self):
        from PIL import Image
        path = self.big_picture("wide.png")
        copy = caretaker._look_copy(path, tempfile.mkdtemp(), 0)
        self.assertEqual(Image.open(copy).size, (caretaker.LOOK_EDGE, caretaker.LOOK_EDGE // 2))
        self.assertEqual(Image.open(path).size, (2000, 1000), "the original is untouched")

    def test_the_judge_answers_and_only_the_unsure_go_to_an_agent(self):
        agents = os.path.join(serve.INSTALL_ROOT, ".claude", "agents")
        os.makedirs(agents, exist_ok=True)
        with open(os.path.join(agents, "visual-verifier.md"), "w") as f:
            f.write("---\nname: visual-verifier\n---\nYOU LOOK.")
        a, b, c = (self.big_picture(n) for n in ("a.png", "b.png", "c.png"))
        seen = []

        def one(copy, question):
            seen.append(os.path.basename(copy))
            if "b.png" in copy:
                return None, "the judge was not sure"
            return ("FAIL", "garbled text, logo or watermark") if "c.png" in copy else ("PASS", "")

        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_one", side_effect=one):
            res = caretaker.start_look({"run": "muse-1", "paths": [a, b, c], "question": "a springy button"})
            self.wait_done(res["job"])
        self.assertEqual(len(seen), 3)
        self.assertEqual(len(self.spawned), 1, "one agent, for the one the judge could not decide")
        brief = self.spawned[-1]["argv"][-1]
        self.assertIn("b.png", brief)
        self.assertNotIn("a.png", brief)
        self.assertNotIn("c.png", brief)
        self.assertIn("EXACTLY ONCE", brief)
        self.assertNotIn(os.path.realpath(b), brief, "the agent opens the shrunk copy")
        st = serve.RUNS[caretaker._LOOKS[res["job"]]["runId"]]
        st.append("agent", {"type": "text_delta", "delta": "b.png PASS: fine"})
        st.done = True
        out = caretaker.look_wait(res["job"], 0)
        self.assertTrue(out["done"])
        self.assertIn("a.png: PASS", out["verdict"].replace(os.path.dirname(os.path.realpath(a)) + os.sep, ""))
        self.assertIn("FAIL: garbled text, logo or watermark", out["verdict"])
        self.assertIn("b.png PASS: fine", out["verdict"])

    def test_a_decided_check_starts_no_agent_and_an_unchanged_picture_is_not_asked_twice(self):
        a = self.big_picture("a.png")
        calls = []

        def one(copy, question):
            calls.append(copy)
            return "PASS", ""

        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_one", side_effect=one):
            first = caretaker.start_look({"run": "r1", "paths": [a, a], "question": "q"})
            out = self.wait_done(first["job"])
            self.assertTrue(out["done"])
            self.assertEqual(len(calls), 1, "a path listed twice is judged once")
            again = caretaker.start_look({"run": "r1", "paths": [a], "question": "q"})
            out2 = self.wait_done(again["job"])
            self.assertEqual(len(calls), 1, "unchanged and asked the same: answered from memory")
            self.assertIn("PASS", out2["verdict"])
            other = caretaker.start_look({"run": "r1", "paths": [a], "question": "something else"})
            self.wait_done(other["job"])
            self.assertEqual(len(calls), 1, "a different question does not look again either")
            self.assertTrue(os.path.isfile(caretaker._look_store_path()), "the verdict is kept on disk")
            forced = caretaker.start_look({"run": "r1", "paths": [a], "question": "q", "force": True})
            self.wait_done(forced["job"])
            self.assertEqual(len(calls), 2, "only force looks again")
            os.utime(a, (1, 1))
            changed = caretaker.start_look({"run": "r1", "paths": [a], "question": "q"})
            self.wait_done(changed["job"])
            self.assertEqual(len(calls), 3, "a picture that changed is looked at again")
        self.assertEqual(self.spawned, [])

    def clip(self, name, moving=True):
        import shutil
        import subprocess
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg missing")
        d = os.path.join(caretaker._root(), "proposals", "p3")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name + ".mp4")
        src = "testsrc=size=320x200:rate=10:duration=4" if moving else "color=c=red:size=320x200:rate=10:duration=4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", src, "-pix_fmt", "yuv420p", path],
                       check=True)
        from PIL import Image
        Image.new("RGB", (320, 200), (9, 9, 9)).save(os.path.join(d, name + ".poster.jpg"), "JPEG")
        return path, os.path.join(d, name + ".poster.jpg")

    def test_a_video_is_checked_across_its_frames(self):
        video, poster = self.clip("m1")
        seen = []

        def answers(copy, question):
            seen.append(copy)
            return {"shows": True, "clean": True}

        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_answers", side_effect=answers):
            res = caretaker.start_look({"run": "v1", "paths": [poster], "question": "moving test pattern"})
            out = self.wait_done(res["job"])
        self.assertEqual(len(seen), caretaker.LOOK_FRAMES, "its poster stands for the clip: 4 frames, not the still")
        self.assertTrue(all("f" in os.path.basename(f) for f in seen))
        self.assertIn("PASS", out["verdict"])
        self.assertEqual(self.spawned, [])

    def test_a_frame_with_chrome_fails_the_clip_and_a_still_clip_fails_too(self):
        video, poster = self.clip("m2")
        calls = []

        def answers(copy, question):
            calls.append(copy)
            return {"shows": True, "clean": len(calls) != 3}

        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_answers", side_effect=answers):
            out = self.wait_done(caretaker.start_look({"paths": [video], "question": "q"})["job"])
        self.assertIn("FAIL: frame 3 has", out["verdict"])
        still, still_poster = self.clip("m3", moving=False)
        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_answers", return_value={"shows": True, "clean": True}):
            out = self.wait_done(caretaker.start_look({"paths": [still_poster], "question": "q"})["job"])
        self.assertIn("FAIL: no movement", out["verdict"])

    def test_an_undecided_clip_goes_to_the_agent_as_one_contact_sheet(self):
        video, poster = self.clip("m4")
        agents = os.path.join(serve.INSTALL_ROOT, ".claude", "agents")
        os.makedirs(agents, exist_ok=True)
        with open(os.path.join(agents, "visual-verifier.md"), "w") as f:
            f.write("---\nname: visual-verifier\n---\nYOU LOOK.")
        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_answers", return_value={"shows": None, "clean": True}):
            res = caretaker.start_look({"paths": [poster], "question": "q"})
            self.wait_done(res["job"])
        brief = self.spawned[-1]["argv"][-1]
        self.assertEqual(brief.count("sheet-"), 2, "one sheet, named in the note and in the list")
        self.assertIn("contact sheet of 4 frames", brief)

    def test_the_agents_verdict_is_kept_so_it_is_not_asked_again(self):
        agents = os.path.join(serve.INSTALL_ROOT, ".claude", "agents")
        os.makedirs(agents, exist_ok=True)
        with open(os.path.join(agents, "visual-verifier.md"), "w") as f:
            f.write("---\nname: visual-verifier\n---\nYOU LOOK.")
        a = self.big_picture("a.png")
        res = caretaker.start_look({"run": "k1", "paths": [a], "question": "q"})
        copy = [x for x in self.spawned[-1]["argv"][-1].splitlines() if x.endswith(".jpg")][-1]
        st = serve.RUNS[caretaker._LOOKS[res["job"]]["runId"]]
        st.append("agent", {"type": "text_delta", "delta": "%s PASS: reads as a real screen" % copy})
        st.done = True
        out = caretaker.look_wait(res["job"], 0)
        self.assertIn(os.path.realpath(a), out["verdict"], "named by the picture the caller sent, not the copy")
        n = len(self.spawned)
        again = caretaker.start_look({"run": "k1", "paths": [a], "question": "q"})
        done = caretaker.look_wait(again["job"], 0)
        self.assertTrue(done["done"])
        self.assertIn("PASS", done["verdict"])
        self.assertEqual(len(self.spawned), n, "no second agent for the same picture")

    def test_a_run_gets_a_limited_number_of_checks(self):
        # Checks that needed a look count; one answered from memory does not.
        pics = [self.big_picture("n%d.png" % i) for i in range(caretaker.LOOK_MAX_PER_RUN + 2)]
        with patch.object(caretaker, "_look_judge_ready", return_value=True), \
             patch.object(caretaker, "_look_one", return_value=("PASS", "")):
            for p in pics[:caretaker.LOOK_MAX_PER_RUN]:
                caretaker.start_look({"run": "loopy", "paths": [p], "question": "q"})
            caretaker.start_look({"run": "loopy", "paths": [pics[0]], "question": "q"})   # from memory: free
            with self.assertRaises(ValueError):
                caretaker.start_look({"run": "loopy", "paths": [pics[-1]], "question": "q"})
            caretaker.start_look({"run": "another", "paths": [pics[-1]], "question": "q"})

    def test_no_more_than_a_few_pictures_ever_reach_an_agent(self):
        paths = [self.big_picture("p%d.png" % i, (900, 600)) for i in range(caretaker.LOOK_AGENT_MAX + 3)]
        agents = os.path.join(serve.INSTALL_ROOT, ".claude", "agents")
        os.makedirs(agents, exist_ok=True)
        with open(os.path.join(agents, "visual-verifier.md"), "w") as f:
            f.write("---\nname: visual-verifier\n---\nYOU LOOK.")
        res = caretaker.start_look({"paths": paths, "question": "q"})
        brief = self.spawned[-1]["argv"][-1]
        self.assertEqual(brief.count("woven-caretaker-look-"), caretaker.LOOK_AGENT_MAX)
        self.wait_done(res["job"])
        st = serve.RUNS[caretaker._LOOKS[res["job"]]["runId"]]
        st.done = True
        out = caretaker.look_wait(res["job"], 0)
        self.assertEqual(out["verdict"].count("UNCHECKED"), 3)

    def picture(self, name="a.png"):
        d = os.path.join(caretaker._root(), "proposals", "p1")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
        return path

    def test_checker_runs_on_the_cli_and_returns_text(self):
        agents = os.path.join(serve.INSTALL_ROOT, ".claude", "agents")
        os.makedirs(agents, exist_ok=True)
        with open(os.path.join(agents, "visual-verifier.md"), "w") as f:
            f.write("---\nname: visual-verifier\n---\nYOU LOOK.")
        path = self.picture()
        res = caretaker.start_look({"run": "muse-1", "paths": [path], "question": "a springy button"})
        self.assertFalse(res["done"])
        sp = self.spawned[-1]
        self.assertIn("YOU LOOK.", sp["argv"][-1])
        self.assertIn(os.path.realpath(path), sp["argv"][-1])
        self.assertIn("a springy button", sp["argv"][-1])
        self.assertEqual(sp["restrict"], {"id": "caretaker-checker", "servers": {}, "off": list(caretaker.MANAGER_OFF)})
        self.assertEqual(caretaker.look_wait(res["job"], 0)["done"], False)
        st = serve.RUNS[caretaker._LOOKS[res["job"]]["runId"]]
        st.append("agent", {"type": "text_delta", "delta": "a.png PASS: a squashed button"})
        st.done = True
        out = caretaker.look_wait(res["job"], 0)
        self.assertEqual((out["done"], out["verdict"], out["failed"]), (True, "a.png PASS: a squashed button", False))

    def test_only_pictures_the_caretaker_keeps(self):
        with self.assertRaises(ValueError):
            caretaker.start_look({"paths": ["/etc/hosts"]})
        with self.assertRaises(ValueError):
            caretaker.start_look({"paths": []})
        self.assertEqual(self.spawned, [])
        self.assertFalse(caretaker.look_wait("nope", 0)["ok"])


class SystemThreadTests(ResearchWorkspace):
    def fake(self):
        got = {}
        fake = SimpleNamespace(_reply=lambda code, body: got.update(code=code, **body))
        fake._run_create_system_argv = lambda body, a: serve.H._run_create_system_argv(fake, body, a)
        return fake, got

    def test_caretaker_thread_starts_on_codex(self):
        spawned = []
        fake, got = self.fake()
        with patch.object(serve, "detect_agent_bin", return_value="/bin/codex"), \
             patch.object(serve, "_build_child_env", return_value={}), \
             patch.object(serve, "_spawn_runtime_process",
                          side_effect=lambda rt, argv, restrict=None, **kw: spawned.append((rt, argv, restrict)) or FakeProc()), \
             patch.object(serve, "_drain_stdout", lambda st: None), \
             patch.object(serve, "_drain_stderr", lambda st: None), \
             patch.object(serve, "_agent_default_runtime", return_value="codex"), \
             patch.dict(serve.RUNS, {}, clear=True):
            serve.H._run_create_system(fake, {"scope": "system", "section": "caretaker", "agentId": "codex",
                                              "prompt": "Introduce yourself.", "auto": "caretaker"})
            st = serve.RUNS[got["runId"]]
        self.assertEqual((got["code"], got["agentId"]), (200, "codex"))
        rt, argv, restrict = spawned[0]
        self.assertEqual(restrict, caretaker.spawn_restrict("caretaker"))
        self.assertIn("/__caretaker/look", argv[-1])
        self.assertTrue(argv[-1].endswith("===== USER REQUEST =====\nIntroduce yourself."))
        self.assertEqual((st.agent_id, st.scope, st.section), ("codex", "system", "caretaker"))
        self.assertEqual(st.events[-1]["data"], {"text": "Introduce yourself.", "auto": "caretaker"})

    def test_other_system_threads_stay_claude_only(self):
        fake, got = self.fake()
        serve.H._run_create_system(fake, {"scope": "system", "section": "orchestrators", "agentId": "codex",
                                          "prompt": "x"})
        self.assertEqual(got["code"], 400)

    def test_a_resumed_thread_keeps_its_rules_and_limits(self):
        st = serve.RunState("t1", None, "codex", "main", "freeform", "Caretaker", project_id="__system",
                            project_root=serve.INSTALL_ROOT)
        st.scope, st.section = "system", "caretaker"
        st.append("user_message", {"text": "hi"})
        st.append("agent", {"type": "text_delta", "delta": "Hello."})
        with patch.object(serve, "_agent_default_runtime", return_value="codex"):
            prompt = serve._rebuild_resume_prompt(st, "what is waiting?")
        self.assertIn("/__caretaker/look", prompt)
        self.assertNotIn("Woven capabilities", prompt)
        self.assertTrue(prompt.endswith("USER (new message): what is waiting?"))
        spawned = []
        fake, got = self.fake()
        st.done, st.turn_done, st.bin_path = True, True, "/bin/codex"
        with patch.object(serve, "_build_child_env", return_value={}), \
             patch.object(serve, "_codex_exec_resume_supported", return_value=False), \
             patch.object(serve, "_codex_mcp_spawn_args", side_effect=AssertionError("no Woven servers")), \
             patch.object(serve, "_spawn_runtime_process",
                          side_effect=lambda rt, argv, restrict=None, **kw: spawned.append(restrict) or FakeProc()), \
             patch.object(serve, "_drain_stdout", lambda st: None), \
             patch.object(serve, "_drain_stderr", lambda st: None), \
             patch.object(serve, "_agent_default_runtime", return_value="codex"):
            serve.H._run_resume_codex(fake, st, "t1", "what is waiting?", auto="caretaker")
        self.assertEqual(spawned, [caretaker.spawn_restrict("caretaker")])


if __name__ == "__main__":
    unittest.main()

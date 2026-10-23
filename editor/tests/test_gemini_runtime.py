"""Gemini CLI runtime: stream parser, spawn shape, managed settings, auth,
resume precondition and the text helper. No CLI or model calls."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mcp_routing
import model_routing
import serve


def feed_all(frames):
    parser = serve._GeminiStreamParser()
    out = []
    for frame in frames:
        out += parser.feed(frame)
    return parser, out


class GeminiParserTests(unittest.TestCase):
    def test_init_text_and_tools(self):
        _, out = feed_all([
            {"type": "init", "session_id": "abc12345-0000", "model": "auto"},
            {"type": "message", "role": "user", "content": "the prompt echo"},
            {"type": "message", "role": "assistant", "content": "Hel", "delta": True},
            {"type": "message", "role": "assistant", "content": "lo", "delta": True},
            {"type": "tool_use", "tool_name": "write_file", "tool_id": "t1",
             "parameters": {"file_path": "/p/a.html", "content": "x"}},
            {"type": "tool_result", "tool_id": "t1", "status": "success", "output": "ok"},
            {"type": "tool_use", "tool_name": "mcp_preview_screenshot", "tool_id": "t2", "parameters": {}},
            {"type": "tool_result", "tool_id": "t2", "status": "error",
             "error": {"type": "X", "message": "boom"}},
        ])
        self.assertEqual(out[0], {"type": "status", "label": "starting", "model": "auto", "sessionId": "abc12345-0000"})
        self.assertEqual([e["delta"] for e in out if e["type"] == "text_delta"], ["Hel", "lo"])
        uses = [e for e in out if e["type"] == "tool_use"]
        self.assertEqual(uses[0]["name"], "Write")                 # drives the "modifying" lock
        self.assertEqual(uses[0]["input"]["file_path"], "/p/a.html")
        self.assertEqual(uses[1]["name"], "mcp_preview_screenshot")  # unknown names pass through
        results = [e for e in out if e["type"] == "tool_result"]
        self.assertEqual(results[0], {"type": "tool_result", "toolUseId": "t1", "content": "ok", "isError": False})
        self.assertEqual(results[1]["content"], "boom")
        self.assertTrue(results[1]["isError"])

    def test_usage_stays_out_of_the_context_gauge(self):
        _, out = feed_all([{"type": "result", "status": "success",
                            "stats": {"input_tokens": 9000, "output_tokens": 40, "cached": 100, "tool_calls": 2}}])
        self.assertEqual(out[0]["type"], "usage")
        self.assertEqual(out[0]["usage"]["gemini"]["inputTokens"], 9000)
        self.assertIsNone(serve._context_tokens_from_usage(out[0]["usage"]))

    def test_error_result_marks_the_turn_failed(self):
        parser, out = feed_all([{"type": "result", "status": "error",
                                 "error": {"type": "FatalAuth", "message": "quota exceeded"}}])
        self.assertEqual(parser.failed, "quota exceeded")
        self.assertEqual(out, [{"type": "error", "message": "quota exceeded"}])

    def test_invalid_stream_error_is_reported_once(self):
        parser, out = feed_all([
            {"type": "error", "severity": "error", "message": "Response was blocked for safety."},
            {"type": "result", "status": "error", "stats": {"input_tokens": 1}},
        ])
        self.assertEqual([e for e in out if e["type"] == "error"],
                         [{"type": "error", "message": "Response was blocked for safety."}])
        self.assertEqual(parser.failed, "Response was blocked for safety.")

    def test_warning_is_a_status_row(self):
        _, out = feed_all([{"type": "error", "severity": "warning", "message": "Loop detected, stopping execution"}])
        self.assertEqual(out[0]["type"], "status")
        self.assertIn("Loop detected", out[0]["label"])


class GeminiSpawnTests(unittest.TestCase):
    def spawn(self, argv, env=None, mode=None):
        with patch.object(serve, "_ensure_gemini_settings", return_value="/managed/defaults.json"), \
             patch.object(serve, "_resolve_provider_key", return_value=None), \
             patch.object(serve, "_gemini_selected_auth", return_value="oauth-personal"), \
             patch.object(serve, "_compact_config", return_value={"runtimeDrivers": {}}), \
             patch.object(serve.subprocess, "Popen") as popen:
            serve._spawn_runtime_process("gemini", list(argv), driver_mode=mode, env=dict(env or {}))
        return popen.call_args.args[0], popen.call_args.kwargs

    def test_prompt_becomes_the_prompt_flag(self):
        argv, kw = self.spawn(["/bin/gemini", "--output-format", "stream-json", "-m", "pro", "-rm -rf / please"])
        self.assertTrue(argv[-1].startswith("--prompt=[Gemini CLI runtime]"))
        self.assertTrue(argv[-1].endswith("-rm -rf / please"))
        self.assertIn("--include-directories", argv)
        self.assertLess(argv.index("--include-directories"), len(argv) - 1)
        self.assertNotIn(serve.INSTALL_ROOT, argv)              # never a writable workspace root
        self.assertEqual(kw["stdin"], serve.subprocess.DEVNULL)

    def test_env_trusts_the_folder_and_points_at_managed_settings(self):
        _, kw = self.spawn(["/bin/gemini", "hi"], env={"TH_VISUAL_GUARD": "0", "TH_VISUAL_DENY": "1"})
        env = kw["env"]
        self.assertEqual(env["GEMINI_CLI_TRUST_WORKSPACE"], "true")
        self.assertEqual(env["GEMINI_CLI_NO_RELAUNCH"], "true")
        self.assertEqual(env["GEMINI_CLI_SYSTEM_DEFAULTS_PATH"], "/managed/defaults.json")
        self.assertEqual(env["TH_VISUAL_DENY"], "0")             # guard opt-out reaches MCP children

    def test_a_server_driver_setting_never_routes_gemini_to_another_driver(self):
        argv, _ = self.spawn(["/bin/gemini", "hi"], mode="http")
        self.assertTrue(argv[-1].startswith("--prompt="))

    def test_existing_prompt_flag_is_kept(self):
        argv, _ = self.spawn(["/bin/gemini", "--prompt=already"])
        self.assertEqual(argv[-1], "--prompt=already")


class GeminiAcpSpawnTests(unittest.TestCase):
    """The opt-in persistent connection: runtimeDrivers.gemini = "acp", or
    WOVEN_GEMINI_DRIVER, routes a spawn to runtime_drivers.GeminiAcpDriver."""
    ARGV = ["/bin/gemini", "--output-format", "stream-json", "--approval-mode", "yolo", "--model", "pro", "fix the header"]

    def spawn(self, argv=None, mode=None, configured=None, env=None, selected="oauth-personal", key=None, resume_id=None):
        settings = Mock(return_value="/managed/defaults.json")
        with tempfile.TemporaryDirectory() as home, \
             patch.dict(os.environ, {"HOME": home}), \
             patch.object(serve, "_ensure_gemini_settings", settings), \
             patch.object(serve, "_resolve_provider_key", return_value=key), \
             patch.object(serve, "_gemini_selected_auth", return_value=selected), \
             patch.object(serve, "_compact_config", return_value={"runtimeDrivers": configured or {}}), \
             patch.object(serve, "_gemini_workspace_dirs", return_value=["/tmpdir"]), \
             patch.object(serve.runtime_drivers, "GeminiAcpDriver") as driver, \
             patch.object(serve.subprocess, "Popen") as popen:
            proc = serve._spawn_runtime_process("gemini", list(argv or self.ARGV), resume_id=resume_id, driver_mode=mode,
                                                cwd="/proj", env={"PATH": "/usr/bin", **(env or {})})
        return proc, driver, popen, settings

    def test_acp_setting_routes_to_the_driver(self):
        proc, driver, popen, _ = self.spawn(configured={"gemini": "acp"})
        popen.assert_not_called()
        self.assertIs(proc, driver.return_value)
        binary, args, cwd, env, resume = driver.call_args.args
        self.assertEqual((binary, cwd, resume), ("/bin/gemini", "/proj", None))
        self.assertEqual(args, ["--approval-mode", "yolo", "--model", "pro", "--include-directories", "/tmpdir"])
        self.assertEqual(env["GEMINI_CLI_TRUST_WORKSPACE"], "true")
        self.assertEqual(env["GEMINI_CLI_NO_RELAUNCH"], "true")
        self.assertEqual(env["GEMINI_CLI_SYSTEM_DEFAULTS_PATH"], "/managed/defaults.json")
        text = driver.return_value.start.call_args.args[0]
        self.assertTrue(text.startswith("[Gemini CLI runtime]"))
        self.assertTrue(text.endswith("fix the header"))

    def test_env_kill_switch_forces_headless(self):
        _, driver, popen, _ = self.spawn(configured={"gemini": "acp"}, env={"WOVEN_GEMINI_DRIVER": "headless"})
        driver.assert_not_called()
        self.assertTrue(popen.call_args.args[0][-1].startswith("--prompt="))

    def test_headless_is_the_default_and_env_opts_in(self):
        _, driver, popen, _ = self.spawn()
        driver.assert_not_called()
        popen.assert_called_once()
        _, driver, popen, _ = self.spawn(env={"WOVEN_GEMINI_DRIVER": "acp"})
        driver.assert_called_once()
        popen.assert_not_called()

    def test_resume_loads_the_session_and_sends_only_the_message(self):
        argv = ["/bin/gemini", "--output-format", "stream-json", "--resume", "sess-1", "next message"]
        _, driver, _, _ = self.spawn(argv, mode="acp")
        self.assertEqual(driver.call_args.args[4], "sess-1")
        self.assertEqual(driver.call_args.args[1], ["--approval-mode", "yolo", "--include-directories", "/tmpdir"])
        driver.return_value.start.assert_called_once_with("next message")
        _, driver, _, _ = self.spawn(["/bin/gemini", "again"], mode="acp", resume_id="sess-2")
        self.assertEqual(driver.call_args.args[4], "sess-2")

    def test_woven_key_names_the_auth_method_for_acp_only(self):
        _, driver, _, settings = self.spawn(mode="acp", selected="", key="woven-key")
        settings.assert_called_once_with("gemini-api-key")
        self.assertEqual(driver.call_args.args[3]["GEMINI_API_KEY"], "woven-key")
        _, _, _, settings = self.spawn(mode="headless", selected="", key="woven-key")
        settings.assert_called_once_with(None)
        _, _, _, settings = self.spawn(mode="acp", env={"GEMINI_API_KEY": "own"})
        settings.assert_called_once_with(None)                     # the user's own key needs no help

    def test_runtime_driver_precedence(self):
        with patch.object(serve, "_compact_config", return_value={"runtimeDrivers": {"gemini": "acp"}}):
            with patch.dict(os.environ, {"WOVEN_GEMINI_DRIVER": ""}):
                self.assertEqual(serve._runtime_driver("gemini"), "acp")
            with patch.dict(os.environ, {"WOVEN_GEMINI_DRIVER": "headless"}):
                self.assertEqual(serve._runtime_driver("gemini"), "headless")
            with patch.dict(os.environ, {"WOVEN_GEMINI_DRIVER": "bogus"}):
                self.assertEqual(serve._runtime_driver("gemini"), "acp")
        with patch.object(serve, "_compact_config", return_value={"runtimeDrivers": {}}), \
             patch.dict(os.environ, {"WOVEN_GEMINI_DRIVER": ""}):
            self.assertEqual(serve._runtime_driver("gemini"), "headless")
            self.assertIsNone(serve._runtime_driver("claude"))

    def test_saved_setting_accepts_acp_and_ignores_unknown(self):
        with patch.object(serve, "_persist_json_load", return_value={"runtimeDrivers": {"gemini": "acp"}}):
            self.assertEqual(serve._compact_config()["runtimeDrivers"]["gemini"], "acp")
        with patch.object(serve, "_persist_json_load", return_value={"runtimeDrivers": {"gemini": "app-server"}}):
            self.assertEqual(serve._compact_config()["runtimeDrivers"]["gemini"], "headless")


class GeminiSettingsTests(unittest.TestCase):
    def test_managed_file_carries_servers_redaction_allowance_and_shell_timeout(self):
        servers = {
            "chrome": {"command": "npx", "args": ["chrome-devtools-mcp"], "env": {"A": "1"}},
            "remote": {"url": "https://mcp.example/x", "envHeaders": {"X-Key": "REMOTE_TOKEN"}},
            "off": {"command": "x", "enabled": False},
        }
        with tempfile.TemporaryDirectory() as root, \
             patch.object(serve, "INSTALL_ROOT", root), \
             patch.object(serve, "_mcp_servers_for_spawn", return_value=servers):
            path = serve._ensure_gemini_settings()
            with open(path, encoding="utf-8") as f:
                cfg = json.load(f)
        mcp = cfg["mcpServers"]
        self.assertEqual(set(mcp), {"chrome", "remote"})
        self.assertEqual(mcp["chrome"]["command"], "npx")
        self.assertTrue(mcp["chrome"]["trust"])
        self.assertEqual(mcp["chrome"]["env"]["A"], "1")
        self.assertNotIn("TH_VISUAL_DENY", mcp["chrome"]["env"])  # inherited per spawn instead
        self.assertEqual(mcp["remote"], {"url": "https://mcp.example/x", "type": "http",
                                         "headers": {"X-Key": "${REMOTE_TOKEN}"}})
        self.assertEqual(cfg["security"]["environmentVariableRedaction"]["allowed"], ["REMOTE_TOKEN"])
        self.assertEqual(cfg["tools"]["shell"]["inactivityTimeout"], 1800)

    def test_auth_variant_is_a_separate_file_and_never_overrides_a_chosen_method(self):
        with tempfile.TemporaryDirectory() as root, \
             patch.object(serve, "INSTALL_ROOT", root), \
             patch.object(serve, "_mcp_servers_for_spawn", return_value={}):
            plain = serve._ensure_gemini_settings()
            variant = serve._ensure_gemini_settings("gemini-api-key")
            self.assertNotEqual(plain, variant)
            with open(plain, encoding="utf-8") as f:
                self.assertNotIn("auth", json.load(f).get("security") or {})
            with open(variant, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["security"]["auth"]["selectedType"], "gemini-api-key")
            self.assertTrue(os.path.basename(variant).startswith(".gemini-system-defaults"))

    def test_translate_maps_filters_and_timeout(self):
        out = mcp_routing.translate({"url": "https://h/mcp", "type": "sse", "bearerTokenEnvVar": "TOK",
                                     "toolTimeoutMs": 5000, "enabledTools": ["a"]}, "gemini")
        self.assertEqual(out["type"], "sse")
        self.assertEqual(out["headers"]["Authorization"], "Bearer ${TOK}")
        self.assertEqual(out["timeout"], 5000)
        self.assertEqual(out["includeTools"], ["a"])


class GeminiRoutingTests(unittest.TestCase):
    def test_aliases_and_ids_select_the_gemini_runtime(self):
        self.assertEqual(model_routing.resolve("flash", runtime="claude")["runtime"], "gemini")
        self.assertEqual(model_routing.resolve("gemini-3.1-pro-preview", runtime="codex")["runtime"], "gemini")
        self.assertIsNone(model_routing.resolve("gemini-default", runtime="gemini")["model"])
        self.assertEqual(model_routing.resolve("fast", runtime="gemini")["model"], "flash")
        self.assertEqual(model_routing.spawn_model("gemini", "pro"), ["--model", "pro"])
        self.assertEqual(model_routing.spawn_model("gemini", "gemini-default"), [])
        # opencode keeps its own provider/model ids untouched
        self.assertEqual(model_routing.resolve("google/gemini-x", runtime="opencode")["runtime"], "opencode")

    def test_provider_maps(self):
        self.assertEqual(serve._PROVIDER_TO_AGENT["gemini"], "gemini")
        self.assertEqual(serve._provider_for_agent("gemini"), "gemini")
        self.assertIn("gemini-default", serve._CLI_DEFAULT_MODEL_SENTINELS)


class GeminiAuthTests(unittest.TestCase):
    def run_in_home(self, files=None, env=None, key=None):
        with tempfile.TemporaryDirectory() as home:
            for rel, text in (files or {}).items():
                p = os.path.join(home, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
            clean = {k: v for k, v in os.environ.items() if k not in serve._GEMINI_AUTH_ENV}
            clean.update(env or {})
            clean["HOME"] = home
            with patch.dict(os.environ, clean, clear=True), \
                 patch.object(serve, "_resolve_provider_key", return_value=key):
                return serve._agent_logged_in("gemini"), serve._gemini_cli_auth_env({})

    def test_nothing_configured(self):
        logged, env = self.run_in_home()
        self.assertFalse(logged)
        self.assertNotIn("GEMINI_API_KEY", env)

    def test_google_sign_in_file(self):
        logged, env = self.run_in_home({".gemini/oauth_creds.json": "{}"}, key="woven-key")
        self.assertTrue(logged)
        self.assertNotIn("GEMINI_API_KEY", env)                 # the CLI's own sign-in wins

    def test_chosen_auth_without_a_file_is_unknown(self):
        logged, env = self.run_in_home({".gemini/settings.json": '{"security":{"auth":{"selectedType":"oauth-personal"}}}'},
                                       key="woven-key")
        self.assertIsNone(logged)
        self.assertNotIn("GEMINI_API_KEY", env)

    def test_woven_gemini_key_is_the_fallback(self):
        logged, env = self.run_in_home(key="woven-key")
        self.assertTrue(logged)
        self.assertEqual(env["GEMINI_API_KEY"], "woven-key")

    def test_env_key(self):
        logged, _ = self.run_in_home(env={"GEMINI_API_KEY": "k"})
        self.assertTrue(logged)


class GeminiResumeTests(unittest.TestCase):
    def test_session_file_lookup(self):
        with tempfile.TemporaryDirectory() as home:
            chats = os.path.join(home, ".gemini", "tmp", "proj", "chats")
            os.makedirs(chats)
            open(os.path.join(chats, "session-2026-10-19T10-00-abcd1234.jsonl"), "w").close()
            with patch.dict(os.environ, {"GEMINI_CLI_HOME": home}):
                self.assertTrue(serve._gemini_session_file_exists("abcd1234-1111-2222"))
                self.assertFalse(serve._gemini_session_file_exists("ffff0000-1111-2222"))
                self.assertFalse(serve._gemini_session_file_exists("../etc"))


class GeminiTextHelperTests(unittest.TestCase):
    def test_isolated_one_shot_with_images(self):
        seen = {}

        def fake_run(args, **kw):
            seen["args"], seen["kw"] = args, kw
            env = kw["env"]
            with open(env["GEMINI_CLI_SYSTEM_SETTINGS_PATH"], encoding="utf-8") as f:
                seen["settings"] = json.load(f)
            with open(env["GEMINI_SYSTEM_MD"], encoding="utf-8") as f:
                seen["system"] = f.read()
            seen["copied"] = os.path.isfile(os.path.join(kw["cwd"], "woven-image-1.png"))
            out = "\n".join(json.dumps(f) for f in [
                {"type": "init", "session_id": "s", "model": "flash"},
                {"type": "message", "role": "assistant", "content": "Looks ", "delta": True},
                {"type": "message", "role": "assistant", "content": "fine.", "delta": True},
                {"type": "result", "status": "success"}])
            return type("R", (), {"stdout": out, "stderr": "", "returncode": 0})()

        with tempfile.TemporaryDirectory() as tmp:
            img = os.path.join(tmp, "shot.png")
            with open(img, "wb") as f:
                f.write(b"\x89PNG")
            work = os.path.join(tmp, "work")
            os.makedirs(work)
            with patch.object(serve, "detect_agent_bin", return_value="/bin/gemini"), \
                 patch.object(serve, "_guest_cli_env", return_value=None), \
                 patch.object(serve, "_gemini_cli_auth_env", side_effect=lambda e: e), \
                 patch.object(serve.helper_jobs, "run", side_effect=fake_run):
                text = serve._gemini_text_complete("You are a critic.", "Review this.", model="flash",
                                                   cwd=work, images=[img])
        self.assertEqual(text, "Looks fine.")
        args = seen["args"]
        self.assertEqual(args[args.index("--allowed-mcp-server-names") + 1], "woven_no_mcp")
        self.assertEqual(args[args.index("--model") + 1], "flash")
        self.assertEqual(args[args.index("--approval-mode") + 1], "default")
        self.assertEqual(seen["settings"]["tools"]["core"], ["woven_no_tools"])
        self.assertIn("You are a critic.", seen["system"])
        self.assertTrue(seen["copied"])
        self.assertIn("@woven-image-1.png", seen["kw"]["input"])

    def test_failed_turn_raises(self):
        out = json.dumps({"type": "result", "status": "error", "error": {"message": "nope"}})
        done = type("R", (), {"stdout": out, "stderr": "", "returncode": 0})()
        with patch.object(serve, "detect_agent_bin", return_value="/bin/gemini"), \
             patch.object(serve, "_guest_cli_env", return_value=None), \
             patch.object(serve, "_gemini_cli_auth_env", side_effect=lambda e: e), \
             patch.object(serve.helper_jobs, "run", return_value=done):
            with self.assertRaises(RuntimeError):
                serve._gemini_text_complete("", "hi")

    def test_browser_tools_are_refused(self):
        with self.assertRaises(ValueError):
            serve._gemini_text_complete("", "hi", tools="browser")


class GeminiLiveTokenTests(unittest.TestCase):
    def handler(self, body):
        h = object.__new__(serve.H)
        h._reply = lambda status, value: (status, value)
        h._read_json_body = lambda **kw: body
        return h

    def test_needs_the_gemini_key(self):
        with patch.object(serve, "_resolve_provider_key", return_value=None):
            status, reply = self.handler({})._voice_gemini_session({})
        self.assertEqual(status, 400)
        self.assertTrue(reply["needsKey"])

    def test_mints_on_v1beta_and_falls_back_to_v1alpha(self):
        import io
        import urllib.error
        calls = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            calls.append((req.full_url, req.headers.get("X-goog-api-key"), json.loads(req.data)))
            if "/v1beta/" in req.full_url:
                raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b"{}"))
            return Resp(json.dumps({"name": "auth_tokens/abc"}).encode())

        with patch.object(serve, "_resolve_provider_key", return_value="gk"), \
             patch.object(serve.urllib.request, "urlopen", side_effect=fake_urlopen):
            status, reply = self.handler({"voice": "Puck"})._voice_gemini_session({})
        self.assertEqual(status, 200)
        self.assertEqual(reply, {"ok": True, "value": "auth_tokens/abc", "apiVersion": "v1alpha",
                                 "model": "gemini-3.8-live", "voice": "Puck"})
        self.assertEqual([c[0].split("/")[3] for c in calls], ["v1beta", "v1alpha"])
        self.assertEqual(calls[0][1], "gk")
        self.assertEqual(calls[0][2]["uses"], 1)
        self.assertIn("newSessionExpireTime", calls[0][2])

    def test_rejects_odd_ids(self):
        with patch.object(serve, "_resolve_provider_key", return_value="gk"):
            self.assertEqual(self.handler({"model": "gpt-4o"})._voice_gemini_session({})[0], 400)
            self.assertEqual(self.handler({"voice": "kore; rm"})._voice_gemini_session({})[0], 400)


if __name__ == "__main__":
    unittest.main()

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import serve
from kinds.registry import KINDS


class NewChatRoutingTests(unittest.TestCase):
    def setUp(self):
        self.preference = {"agent": {"provider": "openai", "model": "gpt-custom"}}
        for attr, value in (("_default_providers_get", self.preference), ("_compact_config", {})):
            patcher = patch.object(serve, attr, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_new_chats_read_current_model_and_provider(self):
        for provider, runtime, model in (("openai", "codex", "gpt-custom"),
                                         ("gemini", "gemini", "pro"),
                                         ("opencode", "opencode", "opencode-default"),
                                         ("anthropic", "claude", "sonnet")):
            with self.subTest(provider=provider):
                self.preference["agent"].update(provider=provider, model=model)
                profile = serve._new_chat_profile({})
                self.assertEqual((profile["runtime"], profile["model"]),
                                 (runtime, None if model.endswith("-default") else model))

    def test_explicit_cli_avoids_the_saved_model_for_another_cli(self):
        profile = serve._new_chat_profile({"agentId": "gemini"})
        self.assertEqual((profile["runtime"], profile["model"]), ("gemini", None))
        with self.assertRaises(ValueError):
            serve._new_chat_profile({"agentId": "gemini", "model": "gpt-custom"})

    def test_handoff_launch_uses_the_exact_model_on_the_selected_cli(self):
        handler = Mock()
        handler._default_prototype_slug.return_value = "main"
        handler._read_json_body.return_value = {
            "prompt": "Summary and next request", "agentId": "gemini", "modelChosen": True,
            "model": "gemini:gemini-test", "handoffFrom": "previous-run",
        }
        with tempfile.TemporaryDirectory() as root, \
             patch.object(serve, "resolve_project_root", return_value=root), \
             patch.object(serve, "_model_policy_pick") as judge, \
             patch.object(serve, "detect_agent_bin",
                          side_effect=lambda runtime: "/fixture/gemini" if runtime == "gemini" else None), \
             patch.object(serve, "_spawn_runtime_process", side_effect=FileNotFoundError) as spawn:
            serve.H._run_create(handler, {})
        judge.assert_not_called()
        runtime, argv = spawn.call_args.args
        self.assertEqual(runtime, "gemini")
        self.assertEqual(argv[0], "/fixture/gemini")
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-test")

    def test_existing_parent_keeps_its_model_including_cli_default(self):
        for model in (None, "pro"):
            parent = SimpleNamespace(agent_id="gemini", model=model)
            profile = serve._new_chat_profile({}, parent)
            self.assertEqual((profile["runtime"], profile["model"]), ("gemini", model))

    def test_project_launch_checks_only_the_selected_binary(self):
        requests = [
            ({"prompt": "new"}, None, "codex"),
            ({"prompt": "check", "_splitId": "group"}, None, "codex"),
            ({"prompt": "build", "parent": "plan",
              "split": {"id": "group", "index": 0, "items": [{"title": "Build"}]}},
             SimpleNamespace(run_id="plan", agent_id="gemini", model="pro", lock=threading.Lock(), events=[]),
             "gemini"),
        ]
        with tempfile.TemporaryDirectory() as root:
            for body, parent, expected in requests:
                with self.subTest(body=body):
                    handler = Mock()
                    handler._default_prototype_slug.return_value = "main"
                    handler._read_json_body.return_value = body
                    with patch.object(serve, "resolve_project_root", return_value=root), \
                         patch.object(serve, "_delegating_parent", return_value=parent), \
                         patch.object(serve, "detect_agent_bin", return_value=None) as binary:
                        serve.H._run_create(handler, {})
                    binary.assert_called_once_with(expected)
                    self.assertEqual(handler._reply.call_args.args[0], 400)

    def test_picked_tier_skips_the_judge_and_maps_to_the_runtime_model(self):
        cfg = {"midModels": {"claude": "claude-sonnet-5-5"}, "economyModels": {"claude": "claude-haiku-5-5"}}
        with patch.object(serve, "_compact_config", return_value=cfg):
            base = serve._new_chat_profile({"agentId": "claude"})
            for tier, model in (("economy", "claude-haiku-5-5"), ("mid", "claude-sonnet-5-5"),
                                ("strong", base["model"])):
                with self.subTest(tier=tier):
                    _, got, pick = serve._picked_tier_profile(tier, "claude", base, base["model"])
                    self.assertEqual((got, pick["tier"], pick["choice"]), (model, tier, "picked"))
        with patch.object(serve, "_compact_config", return_value={}):
            _, got, pick = serve._picked_tier_profile("mid", "claude", base, base["model"])
            self.assertEqual((got, pick["tier"]), (base["model"], "strong"))
        handler = Mock()
        handler._default_prototype_slug.return_value = "main"
        handler._read_json_body.return_value = {"prompt": "go on", "agentId": "claude", "modelTier": "economy"}
        with tempfile.TemporaryDirectory() as root, \
             patch.object(serve, "_compact_config", return_value=cfg), \
             patch.object(serve, "resolve_project_root", return_value=root), \
             patch.object(serve, "_model_policy_pick") as judge, \
             patch.object(serve, "detect_agent_bin", return_value=None):
            serve.H._run_create(handler, {})
        judge.assert_not_called()

    def test_picked_effort_rides_the_profile_and_reaches_claude(self):
        self.assertEqual(serve._codex_effort_args("claude", {"reasoning": "low"}), [])
        self.assertEqual(serve._codex_effort_args("claude", {"reasoning": "high", "reasoningPicked": True}),
                         ["--effort", "high"])
        self.assertEqual(serve._codex_effort_args("gemini", {"reasoning": "high", "reasoningPicked": True}), [])
        seen = {}

        def capture(runtime):
            frame = sys._getframe(1)
            while frame.f_code.co_name != "_create_from_body":
                frame = frame.f_back
            seen.update(frame.f_locals["profile"])
            return None
        handler = Mock()
        handler._default_prototype_slug.return_value = "main"
        handler._read_json_body.return_value = {"prompt": "go on", "agentId": "claude",
                                                "model": "claude-opus-5-5", "effort": "xhigh"}
        with tempfile.TemporaryDirectory() as root, \
             patch.object(serve, "resolve_project_root", return_value=root), \
             patch.object(serve, "detect_agent_bin", side_effect=capture):
            serve.H._run_create(handler, {})
        self.assertEqual((seen.get("reasoning"), seen.get("reasoningPicked")), ("xhigh", True))

    def test_assistant_without_an_override_uses_the_configured_cli(self):
        with patch.object(serve, "_codex_cli_complete", return_value="done") as codex:
            self.assertEqual(serve._assistant_agent_complete("system", "request"), "done")
        self.assertEqual(codex.call_args.kwargs["model"], "gpt-custom")

    def test_canvas_assistants_leave_model_unset_for_runtime_resolution(self):
        for name in ("interview", "research", "testing", "deepresearch", "strategy", "strategy-orchestrator"):
            with self.subTest(name=name):
                self.assertEqual(KINDS["assistant-" + name]["inputs"]["model"]["default"], "")

    def test_settings_and_elevated_chats_honor_the_selected_cli(self):
        handler = Mock()
        with patch.object(serve, "_list_available_agents", return_value=[]):
            serve.H._agents_list(handler)
        self.assertEqual(handler._reply.call_args.args[1]["default"], "codex")
        with patch.object(serve, "detect_agent_bin") as binary:
            serve.H._run_create_system(handler, {"section": "orchestrators", "prompt": "test"})
            binary.assert_not_called()
            self.assertEqual(handler._reply.call_args.args[0], 400)

"""Project toggles that shape a spawn: switched-off orchestrator families leave
the agent catalog, switched-off MCP servers leave the MCP set, and the
context breakdown stops counting denied agents. No CLI or model calls."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mcp_toggles
import orchestrators
import serve


def _manifest(oid, research=(), components=(), drawers=(), lenses=(), collaborators=()):
    return {"id": oid, "label": oid.split("-")[0].title(),
            "dispatches": {"research": list(research), "components": list(components),
                           "drawers": list(drawers), "lenses": list(lenses),
                           "collaborators": list(collaborators)}}


class HiddenAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.agents = Path(self.temp.name) / "agents"
        self.agents.mkdir()
        self.project = Path(self.temp.name) / "project"
        self.project.mkdir()
        for m in [
            _manifest("visual-orchestrator", drawers=["raster-foreground", "shader"]),
            _manifest("game-orchestrator", research=["game-research"], components=["game-loop"],
                      lenses=["craft-lens"], collaborators=["visual-orchestrator"]),
            _manifest("sim-orchestrator", research=["sim-research"], components=["sim-loop"],
                      lenses=["craft-lens"], collaborators=["visual-orchestrator", "shader"]),
        ]:
            (self.agents / (m["id"] + ".manifest.json")).write_text(json.dumps(m))
        patcher = patch.object(orchestrators, "_AGENTS_DIR", str(self.agents))
        patcher.start()
        self.addCleanup(patcher.stop)

    def off(self, *ids):
        orchestrators.save_disabled(str(self.project), list(ids))

    def test_all_on_hides_nothing_and_no_project_hides_nothing(self):
        self.assertEqual(orchestrators.hidden_agents(str(self.project)), [])
        self.off("game-orchestrator")
        self.assertEqual(orchestrators.hidden_agents(None), [])

    def test_off_family_hides_what_it_owns_but_never_shared_lenses(self):
        self.off("game-orchestrator")
        self.assertEqual(orchestrators.hidden_agents(str(self.project)),
                         ["game-loop", "game-orchestrator", "game-research"])

    def test_collaborator_an_on_family_needs_stays_listed(self):
        self.off("visual-orchestrator", "sim-orchestrator")
        hidden = orchestrators.hidden_agents(str(self.project))
        self.assertEqual(hidden, ["sim-loop", "sim-orchestrator", "sim-research"])
        self.assertEqual(orchestrators.kept_for(str(self.project)),
                         {"visual-orchestrator": ["Game"]})

    def test_everything_off_hides_every_family_agent(self):
        self.off("visual-orchestrator", "sim-orchestrator", "game-orchestrator")
        hidden = orchestrators.hidden_agents(str(self.project))
        self.assertIn("raster-foreground", hidden)
        self.assertNotIn("craft-lens", hidden)
        self.assertEqual(orchestrators.kept_for(str(self.project)), {})

    def test_keep_names_the_family_a_node_or_planner_runs(self):
        self.off("visual-orchestrator", "sim-orchestrator", "game-orchestrator")
        by_drawer = orchestrators.hidden_agents(str(self.project), ["sim-loop"])
        self.assertNotIn("sim-orchestrator", by_drawer)
        self.assertNotIn("shader", by_drawer)           # sim's collaborator
        self.assertIn("game-loop", by_drawer)
        self.assertEqual(by_drawer, orchestrators.hidden_agents(str(self.project), ["sim-orchestrator"]))


class McpToggleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = self.temp.name

    def test_round_trip_rejects_rule_syntax(self):
        self.assertEqual(mcp_toggles.load_disabled(self.root), [])
        mcp_toggles.set_enabled(self.root, "chrome", False)
        mcp_toggles.set_enabled(self.root, "claude_ai_Files", False)
        mcp_toggles.set_enabled(self.root, "chrome", True)
        self.assertEqual(mcp_toggles.load_disabled(self.root), ["claude_ai_Files"])
        self.assertEqual(mcp_toggles.deny_rules(self.root), ["mcp__claude_ai_Files"])
        with self.assertRaises(ValueError):
            mcp_toggles.set_enabled(self.root, "x,Agent(*)", False)
        Path(self.root, ".mcp-disabled.json").write_text('{"disabled": ["ok", "bad name", 3]}')
        self.assertEqual(mcp_toggles.load_disabled(self.root), ["ok"])

    def test_seed_copies_default_or_applies_the_pick(self):
        default = os.path.join(self.root, "ws")
        os.mkdir(default)
        mcp_toggles.save_disabled(default, ["chrome"])
        for picked, want in [(None, ["chrome"]), ("all", []),
                             (["chrome"], ["claude_ai_Gmail"])]:
            with self.subTest(picked=picked):
                proj = tempfile.mkdtemp(dir=self.root)
                mcp_toggles.seed_project(proj, default, picked, ["chrome", "claude_ai_Gmail"])
                self.assertEqual(mcp_toggles.load_disabled(proj), want)

    def test_account_servers_reads_names_only(self):
        Path(self.root, ".claude.json").write_text(json.dumps({
            "claudeAiMcpEverConnected": ["claude.ai Files", "claude.ai Team Docs", 7],
            "mcpServers": {"tasks": {"command": "npx", "env": {"TOKEN": "secret"}}},
        }))
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.root}):
            rows = mcp_toggles.account_servers()
        self.assertEqual(rows, [
            {"id": "claude_ai_Files", "label": "Files", "source": "claude.ai"},
            {"id": "claude_ai_Team_Docs", "label": "Team Docs", "source": "claude.ai"},
            {"id": "tasks", "label": "tasks", "source": "user"},
        ])
        self.assertNotIn("secret", json.dumps(rows))

    def test_write_config_is_named_by_content(self):
        a = mcp_toggles.write_config({"chrome": {"command": "npx"}}, self.root)
        b = mcp_toggles.write_config({"chrome": {"command": "npx"}}, self.root)
        c = mcp_toggles.write_config({}, self.root)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(json.loads(Path(a).read_text()), {"mcpServers": {"chrome": {"command": "npx"}}})


class SpawnArgTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = self.temp.name
        servers = {"chrome": {"command": "npx"}, "claude_preview": {"command": "python3"}}
        for target, value in [("_mcp_servers_from_config", lambda: dict(servers)),
                              ("MEDIA_CONFIG_DIR", self.temp.name)]:
            p = patch.object(serve, target, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(serve._agent_browser, "mcp_server_spec", lambda: None)
        p.start()
        self.addCleanup(p.stop)

    def test_no_project_and_no_toggles_keep_the_shared_config(self):
        self.assertEqual(set(serve._mcp_servers_for_spawn(self.project)), {"chrome", "claude_preview"})
        self.assertNotIn("--disallowedTools", " ".join(serve._mcp_config_spawn_args(None)))

    def test_off_servers_leave_the_config_and_are_denied(self):
        mcp_toggles.save_disabled(self.project, ["chrome", "claude_ai_Gmail"])
        args = serve._mcp_config_spawn_args(self.project)
        self.assertEqual(args[0], "--mcp-config")
        self.assertEqual(json.loads(Path(args[1]).read_text())["mcpServers"].keys(), {"claude_preview"})
        self.assertEqual(args[2], "--disallowedTools=mcp__chrome,mcp__claude_ai_Gmail")

    def test_every_woven_server_off_drops_the_config_flag(self):
        mcp_toggles.save_disabled(self.project, ["chrome", "claude_preview"])
        self.assertEqual(serve._mcp_config_spawn_args(self.project),
                         ["--disallowedTools=mcp__chrome,mcp__claude_preview"])


class ContextBreakdownTests(unittest.TestCase):
    RESP = {
        "totalTokens": 1000, "maxTokens": 10000, "apiUsage": None,
        "agents": [{"agentType": "woven:a", "tokens": 100}, {"agentType": "woven:b", "tokens": 50},
                   {"agentType": "b", "tokens": 50}],
        "categories": [{"id": "custom_agents", "tokens": 200}, {"id": "messages", "tokens": 300},
                       {"id": "free_space", "tokens": 9000}],
    }

    def test_argv_rules_in_both_flag_spellings(self):
        argv = ["claude", "--disallowedTools", "AskUserQuestion", "--plugin-dir", "x",
                "--disallowedTools=Agent(b),Agent(woven:b),mcp__chrome"]
        self.assertEqual(serve._argv_denied_agents(argv), {"b", "woven:b"})
        self.assertEqual(serve._argv_denied_agents(None), set())

    def cats(self, out):
        return {c["id"]: c["tokens"] for c in out["categories"]}

    def test_denied_agents_go_back_to_free_space_without_api_usage(self):
        out = serve._ctx_usage_trim(dict(self.RESP), "/p", denied={"b", "woven:b"})
        self.assertEqual(out["agents"]["count"], 1)
        self.assertEqual(self.cats(out), {"custom_agents": 100, "messages": 300, "free_space": 9100})
        self.assertEqual(out["totalTokens"], 900)

    def test_denied_agents_move_to_messages_with_api_usage(self):
        out = serve._ctx_usage_trim(dict(self.RESP, apiUsage={"input_tokens": 1}), "/p",
                                    denied={"b", "woven:b"})
        self.assertEqual(self.cats(out), {"custom_agents": 100, "messages": 400, "free_space": 9000})
        self.assertEqual(out["totalTokens"], 1000)


class ReleaseIdleRunTests(unittest.TestCase):
    def run_state(self, run_id, project_root, **over):
        s = SimpleNamespace(
            run_id=run_id, agent_id="claude", proc=None, workflow_node_id=None,
            parent_run_id=None, kind="freeform", session_id="sess", done=False,
            turn_done=True, stop_reason=None, is_live=True, msg_queue=[],
            _queue_draining=False, _compact_inflight=False, _compact_pending=None,
            updated_at=time.time(), started_at=time.time(), title="t", lock=threading.Lock(),
            events=[], jobs={}, project_root=project_root)
        for k, v in over.items():
            setattr(s, k, v)
        return s

    def test_parks_only_resting_runs_of_that_project_whatever_their_idle_time(self):
        mine, busy, other = (self.run_state("a", "/w/p1"), self.run_state("b", "/w/p1", turn_done=False),
                             self.run_state("c", "/w/p2"))
        killed = []
        with patch.dict(serve.RUNS, {"a": mine, "b": busy, "c": other}, clear=True), \
                patch.object(serve, "_kill_run_tree", lambda s: killed.append(s.run_id)):
            self.assertEqual(serve._release_idle_runs("/w/p1"), 1)
        self.assertEqual(killed, ["a"])
        self.assertEqual(mine.stop_reason, "parked")
        self.assertIsNone(busy.stop_reason)
        self.assertIsNone(other.stop_reason)


if __name__ == "__main__":
    unittest.main()

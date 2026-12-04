"""Project references: the per-project store of sources of truth, and how the
list rides on chat messages.

The rule under test: a chat thread is told the current list with its first
message and again only when the list changes, except Plan and Triage, which
get it on every message. A list that empties is announced once. Node runs and
planners never get it.

Run: python3 -m unittest discover -s editor/tests -p test_references.py -v
"""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import agent_browser
import references
import serve

DASHES = ("—", "–")


def fake_state(root, kind="freeform"):
    state = SimpleNamespace(run_id="r1", session_id="fixture-session", lock=threading.Lock(), events=[], project_root=root, kind=kind,
                            guards={"visual": True, "dsGuard": True, "reqQa": False},
                            done=False, stop_reason=None, turn_done=True, msg_queue=[])

    def append(k, data):
        state.events.append({"seq": len(state.events), "type": k, "data": data})
    state.append = append
    return state


def say(state, text, mode="normal"):
    """One composer message: what the agent receives, echoed like the daemon does."""
    send, fields = serve._mode_send(state, text, mode)
    state.append("user_message", serve._user_echo(text, mode=fields))
    return send, fields


class Store(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="refs-test-")
        os.makedirs(os.path.join(self.root, "docs", "spec"))
        Path(self.root, "docs", "dictionary.csv").write_text("field,type\n")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_links_and_paths_classify(self):
        self.assertEqual(references.classify(self.root, "https://docs.google.com/x"), ("link", "https://docs.google.com/x"))
        # The user's own example: a link typed without its scheme.
        self.assertEqual(references.classify(self.root, "files.example.com/xxx/xx/data-dictionary"),
                         ("link", "https://files.example.com/xxx/xx/data-dictionary"))
        self.assertEqual(references.classify(self.root, "./docs/spec/"), ("path", "docs/spec"))
        # A file name looks like a host; it exists, so it is a path.
        self.assertEqual(references.classify(self.root, "docs/dictionary.csv"), ("path", "docs/dictionary.csv"))
        self.assertEqual(references.classify(self.root, os.path.join(self.root, "docs")), ("path", "docs"))
        for bad in ("", "../outside", "ftp://x/y", "/etc/passwd", "https://a b"):
            with self.assertRaises(ValueError, msg=bad):
                references.classify(self.root, bad)

    def test_upsert_delete_move(self):
        a, _ = references.upsert(self.root, {"name": " Data  dictionary ", "location": "docs/dictionary.csv",
                                             "note": "field names and types"})
        self.assertTrue(references.ID_RE.match(a["id"]))
        self.assertEqual(a["name"], "Data dictionary")
        b, rows = references.upsert(self.root, {"name": "Spec", "location": "https://docs.example.com/spec"})
        self.assertEqual([r["name"] for r in rows], ["Data dictionary", "Spec"])
        with self.assertRaises(ValueError):
            references.upsert(self.root, {"name": "data dictionary", "location": "docs/spec"})
        edited, rows = references.upsert(self.root, dict(a, location="docs/spec"))
        self.assertEqual(edited["createdAt"], a["createdAt"])
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["name"] for r in references.arrange(self.root, [b["id"], a["id"]])], ["Spec", "Data dictionary"])
        kinds = {r["name"]: r["kind"] for r in references.listing(self.root)}
        self.assertEqual(kinds, {"Spec": "link", "Data dictionary": "folder"})
        self.assertEqual([r["name"] for r in references.delete(self.root, b["id"])], ["Data dictionary"])

    def test_text_and_block_carry_no_dashes(self):
        references.upsert(self.root, {"name": "Dictionary", "location": "docs/dictionary.csv", "note": "fields"})
        references.upsert(self.root, {"name": "Gone", "location": "docs/later"})
        rows = references.load(self.root)
        text = references.text_listing(self.root) + references.agent_block(self.root, rows) + references.agent_block(self.root, [])
        self.assertIn("docs/dictionary.csv (project file) - source of truth for: fields", text)
        self.assertIn("docs/later (project path, NOT FOUND right now)", text)
        for d in DASHES:
            self.assertNotIn(d, text)


class _BrowserSandbox(unittest.TestCase):
    """Point the agent-browser state at a temp folder and never start Chrome."""
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="refs-home-")
        self._saved = (agent_browser.STATE_PATH, agent_browser.PROFILE_DIR,
                       agent_browser.SPAWN_CONFIG_PATH, agent_browser.launch)
        agent_browser.STATE_PATH = os.path.join(self.home, "agent-browser.json")
        agent_browser.PROFILE_DIR = os.path.join(self.home, "agent-browser", "profile")
        agent_browser.SPAWN_CONFIG_PATH = os.path.join(self.home, "agent-browser", "mcp-config.json")
        self.launches = []
        agent_browser.launch = lambda url=None, background=False: self.launches.append((url, background))
        agent_browser._last_launch["t"] = 0.0

    def tearDown(self):
        (agent_browser.STATE_PATH, agent_browser.PROFILE_DIR,
         agent_browser.SPAWN_CONFIG_PATH, agent_browser.launch) = self._saved
        shutil.rmtree(self.home, ignore_errors=True)


class Riding(_BrowserSandbox):
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp(prefix="refs-ride-")
        references.upsert(self.root, {"name": "Dictionary", "location": "https://files.example.com/d/1"})

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        super().tearDown()

    def test_told_once_then_on_change(self):
        st = fake_state(self.root)
        send, fields = say(st, "build the form")
        self.assertIn("Woven project REFERENCES", send)
        self.assertIn("https://files.example.com/d/1", send)
        self.assertEqual(fields["refs"], references.digest(references.load(self.root)))
        send, fields = say(st, "now the list")
        self.assertNotIn("REFERENCES", send)
        self.assertNotIn("refs", fields)
        references.upsert(self.root, {"name": "Spec", "location": "https://docs.example.com/spec"})
        send, _ = say(st, "and the detail page")
        self.assertIn("https://docs.example.com/spec", send)
        send, _ = say(st, "next")
        self.assertNotIn("REFERENCES", send)

    def test_plan_and_triage_repeat_only_in_the_same_session(self):
        st = fake_state(self.root)
        self.assertIn("Woven project REFERENCES", say(st, "x", "triage")[0])
        for mode in ("triage", "plan"):
            send, fields = say(st, "x", mode)
            self.assertIn("already supplied in this session", send)
            self.assertNotIn("https://", send)
        st.session_id = None
        self.assertIn("Woven project REFERENCES", say(st, "x", "plan")[0])

    def test_emptied_list_announced_once(self):
        st = fake_state(self.root)
        say(st, "first")
        for r in references.load(self.root):
            references.delete(self.root, r["id"])
        send, fields = say(st, "second")
        self.assertIn("removed every reference", send)
        self.assertEqual(fields["refs"], "")
        send, _ = say(st, "third", "triage")
        self.assertNotIn("reference", send.split("===== THE USER'S MESSAGE =====")[-1])

    def test_no_references_no_block(self):
        empty = tempfile.mkdtemp(prefix="refs-none-")
        try:
            send, fields = say(fake_state(empty), "hello", "triage")
            self.assertNotIn("Woven project", send)
            self.assertNotIn("refs", fields)
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def test_browser_mode_rides_with_the_list(self):
        st = fake_state(self.root)
        send, _ = say(st, "first")
        self.assertIn("no signed-in browser", send)
        self.assertNotIn("reference_browser", send)
        send, _ = say(st, "second")
        self.assertNotIn("REFERENCES", send)
        agent_browser.save_mode("woven")
        send, fields = say(st, "third")
        self.assertIn("mcp__reference_browser__", send)
        self.assertIn("Woven agent browser", send)
        self.assertIn("never type into", send)
        self.assertEqual(fields["refs"], references.digest(references.load(self.root), "woven"))
        agent_browser.save_mode("chrome")
        send, _ = say(st, "fourth")
        self.assertIn("own running Chrome", send)
        for d in DASHES:
            self.assertNotIn(d, send)

    def test_sign_in_claims_need_a_try(self):
        agent_browser.save_mode("woven")
        send, _ = say(fake_state(self.root), "check the spec", "triage")
        self.assertIn("unless you tried to open it in this turn", send)
        self.assertIn("sharepoint.com", send)
        self.assertIn("docs/agents/signed-in-references.md", send)
        self.assertIn("never by an id from an earlier one", send)
        doc = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "agents", "signed-in-references.md")
        self.assertTrue(os.path.isfile(doc))

    def test_rules_change_reaches_a_told_thread_once(self):
        st = fake_state(self.root)
        say(st, "first")
        self.assertNotIn("REFERENCES", say(st, "second")[0])
        saved = references._RULES
        references._RULES = saved + " One more rule."
        try:
            self.assertIn("One more rule.", say(st, "third")[0])
            self.assertNotIn("REFERENCES", say(st, "fourth")[0])
        finally:
            references._RULES = saved

    def test_node_runs_never_get_it(self):
        send, fields = say(fake_state(self.root, kind="node-agent"), "run it")
        self.assertNotIn("REFERENCES", send)
        self.assertNotIn("refs", fields)


class AgentBrowser(_BrowserSandbox):
    def test_mode_store(self):
        self.assertEqual(agent_browser.load_mode(), "off")
        agent_browser.save_mode("chrome")
        self.assertEqual(agent_browser.load_mode(), "chrome")
        with self.assertRaises(ValueError):
            agent_browser.save_mode("firefox")
        self.assertEqual(agent_browser.status()["mode"], "chrome")

    def test_server_spec_per_mode(self):
        self.assertIsNone(agent_browser.mcp_server_spec("off"))
        woven = agent_browser.mcp_server_spec("woven")["args"]
        self.assertIn("--autoConnect", woven)
        self.assertEqual(woven[woven.index("--userDataDir") + 1], agent_browser.PROFILE_DIR)
        mine = agent_browser.mcp_server_spec("chrome")["args"]
        self.assertIn("--autoConnect", mine)
        self.assertNotIn("--userDataDir", mine)
        self.assertNotIn("--isolated", mine)

    def test_spawn_gets_a_separate_server(self):
        base = serve._mcp_servers_from_config()
        self.assertNotIn(agent_browser.SERVER_ID, serve._mcp_servers_for_spawn())
        self.assertEqual(self.launches, [])
        agent_browser.save_mode("woven")
        servers = serve._mcp_servers_for_spawn()
        self.assertIn(agent_browser.SERVER_ID, servers)
        # The general chrome server is untouched: still isolated.
        for sid, spec in base.items():
            self.assertEqual(servers[sid], spec)
        self.assertEqual(self.launches, [(None, True)])      # started in the background, once
        serve._mcp_servers_for_spawn()
        self.assertEqual(len(self.launches), 1)               # rate-limited
        args = serve._mcp_config_spawn_args()
        self.assertEqual(args, ["--mcp-config", agent_browser.SPAWN_CONFIG_PATH])
        import json
        with open(agent_browser.SPAWN_CONFIG_PATH) as f:
            self.assertIn(agent_browser.SERVER_ID, json.load(f)["mcpServers"])
        agent_browser.save_mode("chrome")
        serve._mcp_servers_for_spawn()
        self.assertEqual(len(self.launches), 1)               # never launches the user's own Chrome

    def test_status_probe_needs_a_listener(self):
        os.makedirs(agent_browser.PROFILE_DIR)
        Path(agent_browser.PROFILE_DIR, "DevToolsActivePort").write_text("1\n/devtools/browser/x\n")
        self.assertFalse(agent_browser.status()["woven"]["running"])
        import socket
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        try:
            Path(agent_browser.PROFILE_DIR, "DevToolsActivePort").write_text("%d\n/devtools/browser/x\n" % srv.getsockname()[1])
            self.assertTrue(agent_browser.status()["woven"]["running"])
        finally:
            srv.close()


if __name__ == "__main__":
    unittest.main()

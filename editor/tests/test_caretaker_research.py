"""The Caretaker's research: its workers browse the user's sources in the
signed-in Woven browser (read only), and the brief says how."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_taste import Workspace, serve  # noqa: E402

import agent_browser  # noqa: E402
import caretaker  # noqa: E402


class ResearchWorkspace(Workspace):
    """A temp install and workspace, and the agent-browser state in a temp
    home that never starts Chrome."""

    def setUp(self):
        super().setUp()
        self.home = tempfile.mkdtemp(prefix="ck-home-")
        names = ("STATE_PATH", "PROFILE_DIR", "SPAWN_CONFIG_PATH", "CARETAKER_CONFIG_PATH")
        paths = ("agent-browser.json", "agent-browser/profile", "agent-browser/mcp-config.json",
                 "agent-browser/mcp-caretaker.json")
        for name, rel in zip(names, paths):
            p = patch.object(agent_browser, name, os.path.join(self.home, rel))
            p.start()
            self.patches.append(p)
        self.launches = []
        p = patch.object(agent_browser, "launch",
                         lambda url=None, background=False: self.launches.append((url, background)))
        p.start()
        self.patches.append(p)
        agent_browser._last_launch["t"] = 0.0

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.home, ignore_errors=True)


class BrowserTests(ResearchWorkspace):
    def test_workers_get_the_woven_browser_only_in_woven_mode(self):
        for mode in ("off", "chrome"):
            agent_browser.save_mode(mode)
            args = caretaker._worker_args("spec", "sonnet")
            self.assertNotIn("--mcp-config", args, mode)
            self.assertFalse(any("reference_browser" in a for a in args), mode)
        self.assertEqual(self.launches, [], "never starts a browser for chrome or off")
        agent_browser.save_mode("woven")
        args = caretaker._worker_args("spec", "sonnet")
        cfg = args[args.index("--mcp-config") + 1]
        self.assertEqual(cfg, agent_browser.CARETAKER_CONFIG_PATH)
        with open(cfg) as f:
            servers = json.load(f)["mcpServers"]
        self.assertEqual(list(servers), [agent_browser.SERVER_ID], "only the browser")
        self.assertIn("--no-category-input", servers[agent_browser.SERVER_ID]["args"], "no input tools at all")
        self.assertEqual(self.launches, [(None, True)], "started in the background when down")
        deny = args[args.index("--disallowedTools") + 1:]
        for tool in ("click", "fill", "fill_form", "upload_file", "press_key", "hover", "drag", "handle_dialog"):
            self.assertIn("mcp__reference_browser__" + tool, deny)
        self.assertIn("Task", deny)
        self.assertEqual(args.count("--disallowedTools"), 1, "one deny list")

    def test_brief_says_how_to_browse(self):
        agent_browser.save_mode("woven")
        block = caretaker._browsing_block("/tmp/scratch")
        for words in ("new_page", "evaluate_script", "Never type, post, like", "/tmp/scratch", "sign-in page"):
            self.assertIn(words, block)
        agent_browser.save_mode("chrome")
        self.assertIn("No signed-in browser", caretaker._browsing_block("/tmp/scratch"))


class SourcesTests(ResearchWorkspace):
    def _run(self, key="muse-test"):
        with caretaker._LOCK:
            d = caretaker.load()
            d["state"]["runs"][key] = {"key": key, "job": "muse", "status": "running", "startedAt": 1}
            caretaker.save(d)
        return key

    def test_seeded_until_the_user_edits(self):
        st = caretaker.status()
        urls = [x["url"] for x in st["sources"]]
        self.assertIn("https://60fps.design/", urls)
        sixty = next(x for x in st["sources"] if x["url"] == "https://60fps.design/")
        self.assertEqual(sixty["areas"], ["vibe", "layout"], "one site, several areas")
        self.assertTrue(next(x for x in st["sources"] if "x.com" in x["url"])["signIn"])
        self.assertEqual([a["id"] for a in st["sourceAreas"]], ["vibe", "layout", "brand"])
        caretaker.set_config({"sources": [{"url": "https://sample.example/gallery", "areas": ["brand", "nope"]},
                                          {"url": "https://sample.example/gallery"}]})
        rows = caretaker.status()["sources"]
        self.assertEqual([(x["label"], x["areas"], x["on"]) for x in rows], [("sample.example", ["brand"], True)],
                         "checked, deduped, no reseed")
        with self.assertRaises(ValueError):
            caretaker.set_config({"sources": [{"url": "not a link"}]})
        caretaker.set_config({"sources": []})
        self.assertEqual(caretaker.status()["sources"], [], "an empty list stays empty")

    def test_a_run_gets_a_few_sources_for_its_families_rotating(self):
        caretaker.set_config({"sources": [{"url": "https://a.example/%d" % i, "areas": ["vibe"]} for i in range(8)]
                             + [{"url": "https://shells.example/", "areas": ["layout"]},
                                {"url": "https://login.example/", "areas": ["vibe"], "signIn": True}]})
        agent_browser.save_mode("off")
        first = caretaker._run_sources(self._run("muse-1"), ["aesthetic"])
        self.assertEqual(len(first), caretaker.SOURCES_PER_RUN)
        self.assertFalse(any("shells" in x["url"] for x in first), "only sources for the run's families")
        self.assertFalse(any("login" in x["url"] for x in first), "no sign-in sites without the Woven browser")
        self.assertEqual(caretaker._run_sources("muse-1", ["aesthetic"]), first, "picked once per run")
        agent_browser.save_mode("woven")
        second = caretaker._run_sources(self._run("muse-2"), ["aesthetic"])
        unused = {"a-example-6", "a-example-7", "login-example"}
        self.assertEqual({x["id"] for x in second[:3]}, unused, "the ones not used yet come round first")
        block = caretaker._sources_block(second)
        self.assertIn("## Sources this run", block)
        self.assertIn("behind a sign-in: open it in the browser", block)
        self.assertIn("name the sources each draft came from", block)

    def test_the_muse_brief_carries_sources_and_browsing(self):
        agent_browser.save_mode("woven")
        text = caretaker.worker_text(self._run("muse-3"))
        self.assertIn("## Browsing", text)
        self.assertIn("## Sources this run", text)
        self.assertLess(text.index("## Sources this run"), text.index("## Procedure"))
        self.assertIn("starting from the sources above", text)

    def test_the_muse_brief_asks_for_moving_samples(self):
        text = caretaker.worker_text(self._run("muse-4"))
        steps = text.split("## Procedure")[1]
        self.assertIn("capture it as a video", steps)
        self.assertIn("never post both the still and the video of one piece", steps)
        self.assertIn("a draft in Motion scenes or Shaders must have one", " ".join(steps.split()))
        self.assertIn("up to 40 MB", steps)
        self.assertNotIn("%", steps.replace("100%", ""), "every placeholder of the brief is filled")


if __name__ == "__main__":
    unittest.main()

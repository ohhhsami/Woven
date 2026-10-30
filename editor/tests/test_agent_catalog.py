"""Agent catalog deduplication. No model calls or user configuration changes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_catalog import _with_procedure, declared_model, model_settings, plugin_spawn_args, with_models


class PluginFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plugin = self.root / "plugin"
        (self.plugin / ".claude-plugin").mkdir(parents=True)
        (self.plugin / ".claude-plugin/plugin.json").write_text(
            json.dumps({"name": "woven", "version": "1.0.0"}))
        self.agents = self.root / ".claude/agents"
        self.agents.mkdir(parents=True)
        (self.plugin / "agents").symlink_to(self.agents, target_is_directory=True)

    def agent(self, filename, name, description="Draw one asset."):
        path = self.agents / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: {name}\ndescription: {description}\ntools: Read\n---\nKeep the full playbook.\n")
        return path


class AgentCatalogTests(PluginFixture):
    def test_filters_only_bare_plugin_aliases_and_preserves_playbooks(self):
        path = self.agent("worker.md", "worker")
        before = path.read_bytes()
        unrelated = self.root / "user-agent.md"
        unrelated.write_text("---\nname: personal-agent\ndescription: Custom\n---\n")
        self.assertEqual(plugin_spawn_args(self.plugin), [
            "--plugin-dir", str(self.plugin), "--disallowedTools=Agent(worker)"])
        self.assertEqual(path.read_bytes(), before)

    def test_uses_declared_names_and_includes_nested_long_definitions(self):
        self.agent("different-filename.md", "'alpha'")
        self.agent("nested/beta.md", '"beta"', "Long description. " * 300)
        self.agent("duplicate.md", "alpha")
        self.assertEqual(plugin_spawn_args(self.plugin)[-1],
                         "--disallowedTools=Agent(alpha),Agent(beta)")

    def test_skips_malformed_and_rule_syntax_and_hides_docs(self):
        # Claude loads a frontmatter-less plugin file as an agent named after
        # the file, so a doc is denied under the plugin name only.
        (self.agents / "ORCHESTRATORS.md").write_text("# Documentation\nname: not-an-agent\n")
        (self.agents / "nested").mkdir()
        (self.agents / "nested/notes.md").write_text("# Nested notes\n")
        (self.agents / "missing-description.md").write_text("---\nname: incomplete\n---\n")
        self.agent("namespace.md", "woven:worker")
        self.agent("injection.md", "worker),Agent(*)")
        self.assertEqual(plugin_spawn_args(self.plugin), [
            "--plugin-dir", str(self.plugin), "--disallowedTools=Agent(woven:ORCHESTRATORS)"])

    def test_hidden_agents_are_denied_under_the_plugin_name(self):
        self.agent("worker.md", "worker")
        self.agent("drawer.md", "drawer")
        self.assertEqual(plugin_spawn_args(self.plugin, hidden=["drawer", "unknown", "x),Agent(*"])[-1],
                         "--disallowedTools=Agent(drawer),Agent(worker),Agent(woven:drawer)")
        self.assertEqual(plugin_spawn_args(self.plugin, hidden=None)[-1],
                         "--disallowedTools=Agent(drawer),Agent(worker)")

    def test_missing_plugin_never_denies_bare_agents(self):
        self.assertEqual(plugin_spawn_args(None), [])
        self.assertEqual(plugin_spawn_args(self.root / "missing"), [])

    def test_invalid_manifest_does_not_hide_fallback_agents(self):
        self.agent("worker.md", "worker")
        path = self.plugin / ".claude-plugin/plugin.json"
        for body in ["broken", "[]", "{}"]:
            with self.subTest(body=body):
                path.write_text(body)
                self.assertEqual(plugin_spawn_args(self.plugin), ["--plugin-dir", str(self.plugin)])

    def test_missing_agents_directory(self):
        (self.plugin / "agents").unlink()
        self.assertEqual(plugin_spawn_args(self.plugin), ["--plugin-dir", str(self.plugin)])


class WovenModelTests(PluginFixture):
    """`woven-model:` resolved into a derived plugin copy carrying `model:`."""

    def checker(self, model_line="woven-model: fast\n"):
        path = self.agents / "checker.md"
        path.write_text("---\nname: checker\ndescription: Check.\ntools: Read\n" + model_line + "---\nPlaybook.\n")
        return path

    def test_declared_model_reads_only_frontmatter(self):
        self.assertEqual(declared_model("---\nname: a\nwoven-model: 'fast'\n---\nbody"), "fast")
        self.assertEqual(declared_model("---\nname: a\n---\nwoven-model: fast\n"), "")
        self.assertEqual(declared_model(None), "")

    def test_model_settings_lists_declaring_agents(self):
        self.checker()
        self.agent("worker.md", "worker")
        self.assertEqual(model_settings(self.plugin), {"checker.md": "fast"})
        self.assertEqual(model_settings(None), {})

    def test_with_models_copies_only_listed_agents(self):
        source = self.checker("woven-model: fast\nmodel: opus\n")
        worker = self.agent("nested/worker.md", "worker")
        cache = self.root / "cache"
        derived = Path(with_models(self.plugin, {"checker.md": "claude-haiku-4-5"}, cache))
        self.assertEqual(derived.parent, cache)
        copy = (derived / "agents/checker.md").read_text()
        self.assertTrue(copy.startswith("---\nname: checker\n"))
        self.assertIn("\nmodel: claude-haiku-4-5\n---\nPlaybook.\n", copy)
        self.assertNotIn("model: opus", copy)
        self.assertEqual(source.read_text().count("model: opus"), 1)
        copied = derived / "agents/nested/worker.md"
        self.assertFalse(copied.is_symlink())
        self.assertEqual(copied.read_text(), worker.read_text())
        self.assertEqual(plugin_spawn_args(derived), [
            "--plugin-dir", str(derived), "--disallowedTools=Agent(checker),Agent(worker)"])

    def test_with_models_resyncs_edits_and_removed_agents(self):
        source = self.checker()
        gone = self.agent("gone.md", "gone")
        worker = self.agent("worker.md", "worker")
        derived = Path(with_models(self.plugin, {"checker.md": "m1"}, self.root / "cache"))
        source.write_text(source.read_text().replace("Playbook.", "Edited."))
        worker.write_text(worker.read_text() + "Worker edit.\n")
        gone.unlink()
        # A cache written by the old layout held symlinks, which Claude skips.
        stale = derived / "agents/worker.md"
        stale.unlink()
        stale.symlink_to(worker)
        again = Path(with_models(self.plugin, {"checker.md": "m1"}, self.root / "cache"))
        self.assertEqual(again, derived)
        self.assertIn("Edited.", (derived / "agents/checker.md").read_text())
        self.assertFalse(stale.is_symlink())
        self.assertIn("Worker edit.", stale.read_text())
        self.assertFalse((derived / "agents/gone.md").exists())
        other = with_models(self.plugin, {"checker.md": "m2"}, self.root / "cache")
        self.assertNotEqual(other, str(derived))

    def test_with_models_copies_in_the_procedure(self):
        path = self.agents / "checker.md"
        path.write_text("---\nname: checker\ndescription: Check.\nwoven-model: fast\n---\n"
                        "Read `$TH_PROTOCOL_ROOT/docs/agents/checker.md` and execute it verbatim. That\n"
                        "document is your complete operating procedure.\n")
        worker = self.agent("worker.md", "worker")
        worker.write_text(worker.read_text() + "Read `$TH_PROTOCOL_ROOT/docs/agents/worker.md` and execute it verbatim.\n")
        docs = self.root / "proto/docs/agents"
        docs.mkdir(parents=True)
        (docs / "checker.md").write_text("# Checker\n\nStep 1.\n")
        (docs / "worker.md").write_text("# Worker\n")
        derived = Path(with_models(self.plugin, {"checker.md": "m"}, self.root / "cache", self.root / "proto"))
        copy = (derived / "agents/checker.md").read_text()
        self.assertNotIn("$TH_PROTOCOL_ROOT", copy)
        self.assertIn("Execute the procedure below verbatim: it is `docs/agents/checker.md`", copy)
        self.assertIn(" That\ndocument is your complete operating procedure.\n\n---\n\n# Checker\n\nStep 1.\n", copy)
        # Agents left on the thread's model keep their pointer.
        self.assertEqual((derived / "agents/worker.md").read_text(), worker.read_text())
        # A procedure edit reaches the next spawn; a missing one keeps the pointer.
        (docs / "checker.md").write_text("# Checker\n\nStep 2.\n")
        with_models(self.plugin, {"checker.md": "m"}, self.root / "cache", self.root / "proto")
        self.assertIn("Step 2.", (derived / "agents/checker.md").read_text())
        (docs / "checker.md").unlink()
        with_models(self.plugin, {"checker.md": "m"}, self.root / "cache", self.root / "proto")
        self.assertIn("Read `$TH_PROTOCOL_ROOT/docs/agents/checker.md`", (derived / "agents/checker.md").read_text())

    def test_shipped_economy_agents_get_their_procedure(self):
        """visual-qa and ds-compare: the real files match the pointer."""
        repo = Path(__file__).resolve().parents[2]
        for name in ("visual-qa", "ds-compare"):
            with self.subTest(agent=name):
                body = (repo / (".claude/agents/%s.md" % name)).read_text()
                self.assertEqual(declared_model(body), "fast")
                doc = (repo / ("docs/agents/%s.md" % name)).read_text()
                out = _with_procedure(body, repo)
                self.assertNotIn("Read `$TH_PROTOCOL_ROOT/docs/agents/", out)
                self.assertTrue(out.endswith(doc))

    def test_no_models_or_unwritable_cache_keeps_the_plugin(self):
        self.checker()
        self.assertEqual(with_models(self.plugin, {}, self.root / "cache"), self.plugin)
        blocker = self.root / "blocked"
        blocker.write_text("a file, not a directory")
        self.assertEqual(with_models(self.plugin, {"checker.md": "m"}, blocker), self.plugin)


if __name__ == "__main__":
    unittest.main()

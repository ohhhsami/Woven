"""The game family is one builder + one gate + one reviewer. Every file the
pieces point at must exist, and the registry must know the node ids the
orchestrator scaffolds."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "editor"))
AGENTS = ROOT / ".claude" / "agents"
DASHES = re.compile("[–—]")

NEW_FILES = [
    AGENTS / "game-experience-orchestrator.md",
    AGENTS / "game-builder.md",
    AGENTS / "experience-reviewer.md",
    ROOT / "docs" / "agents" / "build-gate.md",
    ROOT / "docs" / "agents" / "game-reference.md",
]


class GameFamily(unittest.TestCase):
    def test_manifest_names_only_real_agents(self):
        m = json.loads((AGENTS / "game-experience-orchestrator.manifest.json").read_text())
        names = [a for group in m["dispatches"].values() for a in group]
        self.assertIn("game-builder", names)
        self.assertIn("experience-reviewer", names)
        for a in names:
            self.assertTrue((AGENTS / (a + ".md")).is_file(), a)

    def test_old_drawers_are_gone(self):
        for old in ("game-research-technique", "game-world-builder", "game-loop-author",
                    "game-runtime-composer", "game-feedback-author"):
            self.assertFalse((AGENTS / (old + ".md")).exists(), old)

    def test_referenced_docs_exist(self):
        for f in NEW_FILES:
            self.assertTrue(f.is_file(), f)
            for ref in re.findall(r"(docs/[\w./-]+\.md|editor/kinds/[\w.-]+\.js|\.claude/agents/[\w.-]+\.md)", f.read_text()):
                self.assertTrue((ROOT / ref).is_file(), "%s -> %s" % (f.name, ref))

    def test_reference_has_every_section_the_builder_cites(self):
        ref = (ROOT / "docs" / "agents" / "game-reference.md").read_text()
        heads = {int(n) for n in re.findall(r"(?m)^## (\d+)\b", ref)}
        cited = {int(n) for n in re.findall(r"reference §(\d+)", (AGENTS / "game-builder.md").read_text())}
        cited |= {int(n) for n in re.findall(r"\|\s*§(\d+)", (AGENTS / "game-builder.md").read_text())}
        self.assertTrue(cited, "builder cites no reference sections")
        self.assertLessEqual(cited, heads, "cited %s, reference has %s" % (sorted(cited), sorted(heads)))

    def test_registry_knows_the_scaffolded_ids(self):
        from kinds import registry
        overrides = registry.KINDS["agent"]["perIdOverrides"]
        for prefix in ("game_build_", "qa_gate_", "cp_game_gate_"):
            self.assertIn(prefix, overrides)
        for old in ("game_research_", "game_world_", "game_loop_", "game_runtime_"):
            self.assertNotIn(old, overrides)
        self.assertIn("game-experience", registry.KINDS)

    def test_no_dashes_in_the_new_files(self):
        for f in NEW_FILES:
            self.assertIsNone(DASHES.search(f.read_text()), f.name)


if __name__ == "__main__":
    unittest.main()

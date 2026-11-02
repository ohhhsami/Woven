"""The catalog (it was the design library): shared family table, the boot step
that folds an old design-library/ folder into catalog/, and the Caretaker's
restore of entries it accepted before the rename."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "editor"))
import catalog
import caretaker
import serve


class FamilyTableTests(unittest.TestCase):
    def test_every_family_is_a_vibe_or_a_pattern(self):
        kinds = {k["key"] for k in catalog.KINDS}
        self.assertEqual(kinds, {"vibe", "pattern"})
        for f in catalog.FAMILIES:
            self.assertIn(f["kind"], kinds, f["prefix"])

    def test_patterns_are_shell_recipe_motion(self):
        patterns = {f["prefix"] for f in catalog.FAMILIES if f["kind"] == "pattern"}
        self.assertEqual(patterns, {"shell", "recipe", "motion"})

    def test_every_folder_family_has_entries_on_disk(self):
        names = os.listdir(ROOT / "catalog")
        for f in catalog.folder_families():
            self.assertTrue(any(n.startswith(f["prefix"] + "-") and n.endswith(".md") for n in names),
                            f["prefix"])

    def test_index_specs_name_committed_indexes(self):
        specs = catalog.index_specs()
        self.assertEqual({s["prefix"] for s in specs},
                         {"photo", "illust", "material", "motion", "shader", "sound"})
        for s in specs:
            self.assertTrue((ROOT / s["out"]).is_file(), s["out"])
            data = json.loads((ROOT / s["out"]).read_text(encoding="utf-8"))
            for entry in data["entries"].values():
                self.assertTrue(entry["sourceFile"].startswith("catalog/"), entry["sourceFile"])

    def test_serve_groups_follow_the_table(self):
        self.assertEqual([k for k, _, _ in serve.H._PROTOTYPE_CATEGORIES],
                         [f["prefix"] for f in catalog.folder_families()])

    def test_caretaker_indexed_families_come_from_the_table(self):
        for fam in caretaker.FAMILIES:
            self.assertNotIn("indexed", caretaker.FAMILIES[fam])
        self.assertTrue(catalog.indexed("photo"))
        self.assertFalse(catalog.indexed("aesthetic"))


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "catalog").mkdir()
        (self.root / "catalog" / "aesthetic-shared.md").write_text("new", encoding="utf-8")
        (self.root / "PROTOTYPE.md").write_text(
            "- **x** → [`aesthetic-own.md`](./design-library/aesthetic-own.md)\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def migrate(self):
        with patch.object(serve, "INSTALL_ROOT", str(self.root)), \
             patch.object(serve._caretaker, "_rebuild_indexes", return_value="") as rebuild:
            serve._migrate_design_library_dir()
        return rebuild

    def test_old_folder_folds_into_catalog_and_becomes_a_link(self):
        old = self.root / "design-library"
        old.mkdir()
        (old / "aesthetic-own.md").write_text("accepted", encoding="utf-8")
        (old / "aesthetic-shared.md").write_text("old copy", encoding="utf-8")
        self.migrate()
        self.assertEqual((self.root / "catalog" / "aesthetic-own.md").read_text(encoding="utf-8"), "accepted")
        self.assertEqual((self.root / "catalog" / "aesthetic-shared.md").read_text(encoding="utf-8"), "new")
        self.assertTrue(old.is_symlink())
        self.assertEqual((old / "aesthetic-own.md").read_text(encoding="utf-8"), "accepted")
        self.assertTrue((self.root / "design-library.migrated" / "aesthetic-shared.md").is_file())
        self.assertIn("./catalog/aesthetic-own.md", (self.root / "PROTOTYPE.md").read_text(encoding="utf-8"))

    def test_moved_indexed_entry_rebuilds_indexes(self):
        old = self.root / "design-library"
        old.mkdir()
        (old / "photo-own.md").write_text("x", encoding="utf-8")
        self.assertTrue(self.migrate().called)

    def test_fresh_install_gets_the_link_and_a_second_boot_is_a_no_op(self):
        self.migrate()
        self.assertTrue((self.root / "design-library").is_symlink())
        self.migrate()
        self.assertFalse((self.root / "design-library.migrated").exists())


class ReinstallTests(unittest.TestCase):
    def test_entries_kept_before_the_rename_are_restored_with_catalog_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            install, work = Path(tmp) / "install", Path(tmp) / "work"
            (install / "catalog").mkdir(parents=True)
            (install / "PROTOTYPE.md").write_text(
                "**Loud:**\n- **a** → [`aesthetic-a.md`](./catalog/aesthetic-a.md)\n", encoding="utf-8")
            keep = work / ".caretaker" / "accepted" / "design-library"
            keep.mkdir(parents=True)
            (keep / "aesthetic-own.md").write_text("accepted", encoding="utf-8")
            (work / ".caretaker" / "accepted" / "roster.jsonl").write_text(json.dumps({
                "prefix": "aesthetic", "group": "Loud", "file": "aesthetic-own.md",
                "line": "- **own** → [`aesthetic-own.md`](./design-library/aesthetic-own.md)"}) + "\n",
                encoding="utf-8")
            with patch.object(serve, "INSTALL_ROOT", str(install)), \
                 patch.object(serve, "WORKSPACE_DIR", str(work)):
                caretaker.reinstall_accepted()
            self.assertTrue((install / "catalog" / "aesthetic-own.md").is_file())
            roster = (install / "PROTOTYPE.md").read_text(encoding="utf-8")
            self.assertIn("./catalog/aesthetic-own.md", roster)
            self.assertNotIn("./design-library/", roster)


if __name__ == "__main__":
    unittest.main()

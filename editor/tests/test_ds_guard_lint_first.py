"""The DS drift gate runs its lint in the thread first (capabilities.py
_ds_guard_stub, ds_lint.py --summary). The ds-guardian subagent starts only
when the one line shows drift, so that line must never read clean for a page
nobody linted."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "editor"))
sys.path.insert(0, str(ROOT / "editor" / "tools" / "qa"))

import ds_lint                             # noqa: E402
import kinds.capabilities as capabilities  # noqa: E402


class LintSummary(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ds = root / "design-systems" / "ds1"
        ds.mkdir(parents=True)
        (ds / "styles.css").write_text(
            ".card{display:grid;gap:8px;padding:12px;background:#fff}\n", encoding="utf-8")
        self.proto = root / "source" / "main"
        self.proto.mkdir(parents=True)
        (self.proto / "clean.html").write_text(
            "<html><body><div class='card'>x</div></body></html>", encoding="utf-8")
        (self.proto / "drift.html").write_text(
            "<html><head><style>.card{padding:40px;background:#f00}</style></head>"
            "<body><div class='card'>x</div></body></html>", encoding="utf-8")
        self.root = str(root)

    def _lint(self, pages):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ds_lint.main(["--project-root", self.root, "--prototype", "main",
                                 "--pages", pages, "--summary"])
        return code, buf.getvalue().strip().splitlines()

    def test_every_way_of_naming_a_page_lints_that_page(self):
        for name in ("clean.html", "source/main/clean.html", "main/clean.html",
                     "./clean.html", str(self.proto / "clean.html")):
            code, lines = self._lint(name)
            self.assertEqual(code, 0, name)
            self.assertEqual(len(lines), 1, name)
            self.assertIn("pages=clean.html ", lines[0], name)
            self.assertIn("errors=0 warns=0", lines[0], name)

    def test_a_missing_page_is_an_error_not_a_clean_lint(self):
        code, lines = self._lint("clean.html,gone.html")
        self.assertEqual(code, 3)
        self.assertEqual(lines, ["DS lint - error: page not found under source/main/: gone.html"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ds_lint.main(["--project-root", self.root, "--prototype", "main",
                                 "--pages", "source/other/clean.html", "--json"])
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(buf.getvalue())["status"], "error")

    def test_drift_shows_in_the_one_line(self):
        code, lines = self._lint("clean.html,drift.html")
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 1)
        self.assertIn("pages=clean.html,drift.html ", lines[0])
        self.assertNotIn("errors=0 warns=0", lines[0])


class GuardInstructions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        d = os.path.join(self.tmp, "design-systems", "doc")
        os.makedirs(d)
        open(os.path.join(d, "DESIGN.md"), "w").write("# Doc DS")
        json.dump({"id": "doc"}, open(os.path.join(d, "meta.json"), "w"))

    def test_the_thread_lints_first_and_the_guardian_fixes_drift(self):
        stub = capabilities._ds_guard_stub(self.tmp, "main")
        lint = stub.index("ds_lint.py\" --project-root \"$TH_PROJECT_ROOT\" --prototype main")
        self.assertIn("--summary", stub)
        passed = stub.index("`errors=0 warns=0`: the gate passed")
        guardian = stub.index("dispatch ONE `ds-guardian`")
        self.assertLess(lint, passed)
        self.assertLess(passed, guardian)
        self.assertIn("Lint: <the line>", stub)

    def test_closing_list_names_the_lint_and_a_conditional_guardian(self):
        rows = capabilities.end_checks_block("main", ds_subagents=True)
        self.assertIn("the DS lint you run yourself", rows)
        self.assertIn("`woven:ds-guardian` follows only when the lint line is not `errors=0 warns=0`", rows)


if __name__ == "__main__":
    unittest.main()

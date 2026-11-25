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
import subprocess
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

    def test_hand_written_timing_warns_only_when_the_ds_has_a_motion_scale(self):
        (self.proto / "timed.html").write_text(
            "<html><head><style>.pg-row{transition:opacity .3s ease}\n.pg-ok{transition:opacity var(--motion-state)}\n"
            "@media (prefers-reduced-motion:reduce){.pg-row{transition-duration:.01ms}}\n.pg-spin{animation:turn 1s linear infinite}</style></head>"
            "<body><div class='card'>x</div></body></html>", encoding="utf-8")
        code, lines = self._lint("timed.html")
        self.assertIn(" warns=0", lines[0])               # no scale in this DS: nothing to point at
        ds_css = Path(self.root) / "design-systems" / "ds1" / "styles.css"
        ds_css.write_text(":root{--duration-fast:120ms;--ease-standard:cubic-bezier(.3,0,.3,1);--motion-state:var(--duration-fast) var(--ease-standard)}\n"
                          + ds_css.read_text(encoding="utf-8"), encoding="utf-8")
        code, lines = self._lint("timed.html")
        self.assertIn("errors=0 warns=1", lines[0])
        self.assertEqual(ds_lint.motion_literal("transition:opacity .3s ease"), ".3s")
        for ok in ("transition:opacity var(--motion-state)", "animation:turn 1s linear infinite", "transition-duration:.01ms", "transition:none"):
            self.assertIsNone(ds_lint.motion_literal(ok), ok)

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


class LintScopes(unittest.TestCase):
    """--scope changes / pages / prototype / auto (ds_lint.py SCOPES)."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ds = root / "design-systems" / "ds1"
        ds.mkdir(parents=True)
        (ds / "styles.css").write_text(
            ".card{padding:12px;background:#fff}\n.btn{padding:6px;background:#111}\n", encoding="utf-8")
        self.proto = root / "source" / "main"
        self.proto.mkdir(parents=True)
        (self.proto / "old.html").write_text(
            "<html><head><style>.card{padding:40px;background:#f00}</style></head>"
            "<body><div class='card'>x</div><button class='btn'>b</button></body></html>",
            encoding="utf-8")
        (self.proto / "other.html").write_text(
            "<html><head><link rel='stylesheet' href='shared.css'></head>"
            "<body><div class='card'>y</div></body></html>", encoding="utf-8")
        (self.proto / "shared.css").write_text(".gap{margin:4px}\n", encoding="utf-8")
        self.root = str(root)
        git = ["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t"]
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(git + cmd, check=True, stdout=subprocess.DEVNULL)
        # The edit: one NEW redefinition on a page that already had one.
        (self.proto / "old.html").write_text(
            "<html><head><style>.card{padding:40px;background:#f00}"
            ".btn{padding:20px;background:#0f0}</style></head>"
            "<body><div class='card'>x</div><button class='btn'>b</button></body></html>",
            encoding="utf-8")

    def _run(self, *extra):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ds_lint.main(["--project-root", self.root, "--prototype", "main", "--json"]
                                + list(extra))
        return code, json.loads(buf.getvalue())

    def _redefined(self, report):
        return sorted(c for f in report["findings"] if f["rule"] == "ds-class-redefined"
                      for c in f.get("classes") or [])

    def test_changes_keeps_only_what_the_edit_added(self):
        _, changes = self._run("--pages", "old.html", "--scope", "changes")
        _, pages = self._run("--pages", "old.html", "--scope", "pages")
        self.assertEqual(changes["scope"], "changes")
        self.assertEqual(self._redefined(changes), ["btn"])
        self.assertEqual(self._redefined(pages), ["btn", "card"])

    def test_no_scope_keeps_the_old_meaning(self):
        _, named = self._run("--pages", "old.html")
        _, bare = self._run()
        self.assertEqual(named["scope"], "pages")
        self.assertEqual(bare["scope"], "prototype")
        self.assertEqual(sorted(bare["pagesLinted"]), ["old.html", "other.html"])

    def test_prototype_ignores_the_named_pages(self):
        _, r = self._run("--pages", "old.html", "--scope", "prototype")
        self.assertEqual(sorted(r["pagesLinted"]), ["old.html", "other.html"])

    def test_a_stylesheet_stands_for_the_pages_that_load_it(self):
        _, r = self._run("--pages", "shared.css", "--scope", "pages")
        self.assertEqual(r["pagesLinted"], ["other.html"])

    def test_auto_without_a_judge_lints_the_changes(self):
        os.environ["TH_JUDGE_TEXT"] = "0"
        self.addCleanup(os.environ.pop, "TH_JUDGE_TEXT", None)
        _, r = self._run("--pages", "old.html", "--scope", "auto")
        self.assertEqual(r["scope"], "changes")
        self.assertIn("typed judgment is off", r["scopeWhy"])

    def test_the_judge_reads_shares_in_words(self):
        ds = ds_lint.resolve_ds(self.root, "main")
        state = ds_lint.scope_evidence(self.root, str(self.proto),
                                       [str(self.proto / "old.html"), str(self.proto / "shared.css")], ds)
        self.assertIn("old.html (a page): most of it changed (1 of 1 lines), "
                      "and many of its own CSS rules (1 of 2)", state)
        self.assertIn("a stylesheet that fewer than half of the pages load (1 of 2)", state)
        self.assertIn("Design system ds1 files changed since the last commit: none.", state)

    def test_pick_scope_reads_the_answers_in_order(self):
        pick = lambda answers: ds_lint.pick_scope("s", ask=lambda s, q: answers)[0]  # noqa: E731
        self.assertEqual(pick({"shared": 0.9, "whole_page": 0.9}), "prototype")
        self.assertEqual(pick({"shared": 0.1, "whole_page": {"noul": 0.8}}), "pages")
        self.assertEqual(pick({"shared": 0.2, "whole_page": 0.3}), "changes")

        def broken(s, q):
            raise RuntimeError("down")
        self.assertEqual(ds_lint.pick_scope("s", ask=broken)[0], "changes")


class GuardInstructions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        d = Path(self.tmp) / "design-systems" / "doc"
        d.mkdir(parents=True)
        (d / "DESIGN.md").write_text("# Doc DS", encoding="utf-8")
        (d / "meta.json").write_text(json.dumps({"id": "doc"}), encoding="utf-8")

    def test_the_thread_lints_first_and_the_guardian_fixes_drift(self):
        stub = capabilities._ds_guard_stub(self.tmp, "main")
        lint = stub.index("ds_lint.py\" --project-root \"$TH_PROJECT_ROOT\" --prototype main")
        self.assertIn("--summary", stub)
        passed = stub.index("`errors=0 warns=0`: the gate passed")
        guardian = stub.index("dispatch ONE `ds-guardian`")
        self.assertLess(lint, passed)
        self.assertLess(passed, guardian)
        self.assertIn("Lint: <the line>", stub)

    def test_the_thread_scope_reaches_the_lint(self):
        self.assertIn("--scope auto ", capabilities._ds_guard_stub(self.tmp, "main"))
        self.assertIn("--scope changes ", capabilities._ds_guard_stub(self.tmp, "main", "changes"))
        self.assertIn("--scope auto ", capabilities._ds_guard_stub(self.tmp, "main", "bogus"))
        self.assertEqual(capabilities.normalize_guards({})["dsScope"], "auto")
        self.assertEqual(capabilities.normalize_guards({"dsScope": "pages"})["dsScope"], "pages")
        self.assertEqual(capabilities.normalize_guards({"dsScope": 3})["dsScope"], "auto")
        pre = capabilities.capabilities_preamble(project_root=self.tmp, tier="normal", prototype="main",
                                                 guards={"dsScope": "prototype"})
        self.assertIn("--scope prototype ", pre)

    def test_closing_list_names_the_lint_and_a_conditional_guardian(self):
        rows = capabilities.end_checks_block("main", ds_subagents=True)
        self.assertIn("the DS lint you run yourself", rows)
        self.assertIn("`woven:ds-guardian` follows only when the lint line is not `errors=0 warns=0`", rows)


if __name__ == "__main__":
    unittest.main()

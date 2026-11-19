"""The workers that ship with Woven (editor/caretaker-workers/<id>/): each has
the shape seed_workers() accepts, is seeded switched off, and its brief reaches
the worker with the output contract its `delivers` asks for."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "editor"))
import caretaker
import serve

SHIPPED = Path(caretaker.SHIPPED_WORKERS)
IDS = sorted(p.name for p in SHIPPED.iterdir() if p.is_dir())
KEYS = ("name", "area", "purpose", "delivers", "cadence", "weekday", "hour", "maxFindings")


def _meta(wid):
    return json.loads((SHIPPED / wid / "worker.json").read_text(encoding="utf-8"))


class ShippedFilesTests(unittest.TestCase):
    def test_the_shipped_set(self):
        self.assertEqual(IDS, ["font-scout", "judge-scout", "pin-assessor"])

    def test_every_worker_has_the_shape_seeding_needs(self):
        for wid in IDS:
            meta = _meta(wid)
            self.assertEqual(sorted(meta), sorted(KEYS), wid)
            self.assertTrue(caretaker.WORKER_ID_OK.match(wid) and wid not in caretaker.RESERVED_JOBS, wid)
            self.assertTrue(meta["delivers"], wid)
            for kind in meta["delivers"]:
                self.assertIn(kind, caretaker.WORKER_DELIVERS, wid)
            self.assertIn(meta["cadence"], ("none", "daily", "weekly"), wid)
            self.assertIn(meta["weekday"], range(7), wid)
            self.assertIn(meta["hour"], range(24), wid)
            self.assertGreaterEqual(meta["maxFindings"], 1, wid)
            brief = (SHIPPED / wid / "brief.md").read_text(encoding="utf-8")
            self.assertGreaterEqual(len(brief.strip()), 200, wid)

    def test_no_em_or_en_dashes(self):
        for wid in IDS:
            for path in sorted((SHIPPED / wid).iterdir()):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn(u"—", text, str(path))
                self.assertNotIn(u"–", text, str(path))

    def test_judge_scout_meta(self):
        meta = _meta("judge-scout")
        self.assertEqual(meta["name"], "Judge scout")
        self.assertEqual(meta["delivers"], ["note"])
        self.assertEqual(meta["cadence"], "weekly")
        self.assertEqual(meta["maxFindings"], 2)

    def test_judge_scout_brief_names_the_health_endpoints_and_its_limits(self):
        brief = (SHIPPED / "judge-scout" / "brief.md").read_text(encoding="utf-8")
        for needle in ('curl -sS "$TH_DAEMON_URL/__judge/health"',
                       'curl -sS -X POST "$TH_DAEMON_URL/__judge/health/run?tier=all"',
                       "run.running", "result.previous", "`judges`: one row per judge",
                       "At most 2 findings", "Never guess a model id",
                       "Context and cost, Typed judgment", "Capabilities page under Typed judges"):
            self.assertIn(needle, brief)
        check = (SHIPPED / "judge-scout" / "check.md").read_text(encoding="utf-8")
        self.assertIn("/__judge/health", check)
        self.assertIn("source link", check)


class SeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        (base / "install").mkdir()
        (base / "work").mkdir()
        self.patches = [patch.object(serve, "INSTALL_ROOT", str(base / "install")),
                        patch.object(serve, "WORKSPACE_DIR", str(base / "work"))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_seeded_once_and_switched_off(self):
        self.assertEqual(sorted(caretaker.seed_workers()), IDS)
        for wid in IDS:
            w = caretaker.load_worker(wid)
            meta = _meta(wid)
            self.assertEqual((w["status"], w["enabled"], w["builtin"]), ("active", False, True), wid)
            for key in KEYS:
                self.assertEqual(w[key], meta[key], wid)
            self.assertEqual(caretaker._delivers(w), meta["delivers"], wid)
            self.assertTrue(os.path.isfile(os.path.join(caretaker._worker_dir(wid), "brief.md")), wid)
        self.assertEqual(caretaker.seed_workers(), [])

    def test_judge_scout_brief_reaches_the_worker_with_the_finding_contract(self):
        caretaker.seed_workers()
        text = caretaker.custom_worker_text("work-1", {"job": "judge-scout", "focus": ""})
        self.assertIn("You are **Judge scout**", text)
        self.assertIn("/__judge/health/run?tier=all", text)
        self.assertIn("At most 2 findings this run", text)
        self.assertIn("Delivering a finding", text)
        self.assertIn("/__caretaker/findings?run=work-1", text)
        self.assertNotIn("Attaching a font", text)
        self.assertNotIn("/__caretaker/assessment", text)

    def test_judge_scout_check_reaches_the_manager(self):
        self.assertIn("provider's own page", caretaker._worker_check("judge-scout"))
        self.assertTrue(caretaker._worker_check("font-scout").strip())
        self.assertEqual(caretaker._worker_check("pin-assessor"), "")


if __name__ == "__main__":
    unittest.main()

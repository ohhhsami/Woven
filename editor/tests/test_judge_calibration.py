#!/usr/bin/env python3
"""Judge calibration (editor/judge_calibration.py): marks, proposals,
approve and undo, and the live classifiers reading the approved cut-offs.
Every file it touches is redirected to a temp dir."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EDITOR = os.path.dirname(HERE)
for p in (EDITOR, os.path.join(EDITOR, "tools", "qa")):
    if p not in sys.path:
        sys.path.insert(0, p)

import auto_mode  # noqa: E402
import judge_calibration as jc  # noqa: E402
import model_policy  # noqa: E402
import typed_judge  # noqa: E402
import visual_qa  # noqa: E402
import visual_report  # noqa: E402

ALL_NO = dict((k, 0.05) for k in auto_mode.QUESTIONS)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="woven-cal-test-")
        self.saved = (jc.STORE_PATH, typed_judge.SHADOW_LOG_PATH, typed_judge.LABELS_PATH,
                      visual_report.REPORTS_DIR)
        jc.STORE_PATH = os.path.join(self.tmp, "judge-calibration.json")
        typed_judge.SHADOW_LOG_PATH = os.path.join(self.tmp, "shadow.jsonl")
        typed_judge.LABELS_PATH = os.path.join(self.tmp, "labels.json")
        visual_report.REPORTS_DIR = os.path.join(self.tmp, "visual-qa")
        jc._CACHE.update(path=None, mtime=None, data={})
        self.n = 0

    def tearDown(self):
        (jc.STORE_PATH, typed_judge.SHADOW_LOG_PATH, typed_judge.LABELS_PATH,
         visual_report.REPORTS_DIR) = self.saved
        jc._CACHE.update(path=None, mtime=None, data={})
        shutil.rmtree(self.tmp, ignore_errors=True)

    def log(self, **row):
        self.n += 1
        row.setdefault("id", "r%03d" % self.n)
        row.setdefault("provider", "stub")
        row.setdefault("project", "sample-portal")
        row.setdefault("ts", "2026-12-01T10:%02d:00Z" % (self.n % 60))
        with open(typed_judge.SHADOW_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        return row["id"]

    def mode_row(self, text, straightforward, right=None):
        scores = dict(ALL_NO, straightforward=straightforward)
        mode, _why = auto_mode.decide(scores, None)
        did = self.log(kind="auto_mode", subject=text, scores=scores, prevMode=None, answer=mode)
        if right:
            jc.mark("mode", did, right)
        return did


class LiveValues(Base):
    def test_defaults_without_a_store(self):
        self.assertEqual(auto_mode.cutoff(), auto_mode.THRESHOLD)
        self.assertEqual(model_policy.cutoffs()["impact"], 0.6)
        self.assertEqual(visual_qa.ds_constants()["sameAt"], visual_qa.DS_SAME_AT)

    def test_approved_values_are_read_by_every_classifier(self):
        jc._save({"approved": {"mode": {"cutoff": 0.4}, "model": {"impact": 0.7},
                               "ds_compare": {"sameAt": 0.7},
                               "ds_check": {"stub.high": 0.75, "stub.low": 0.55}}})
        self.assertEqual(auto_mode.cutoff(), 0.4)
        self.assertEqual(auto_mode.decide(dict(ALL_NO, straightforward=0.45))[0], "normal")
        self.assertEqual(model_policy.cutoffs()["impact"], 0.7)
        self.assertEqual(model_policy.tier_from_scores("normal", {"open": 0.1, "impact": 0.65, "big": 0.1})[0],
                         "economy")
        self.assertEqual(visual_qa.ds_constants()["sameAt"], 0.7)
        t = typed_judge.thresholds("ds_role", "stub")
        self.assertEqual((t["high"], t["low"]), (0.75, 0.55))
        self.assertEqual(typed_judge.thresholds("ds_role", "stub", calibrated=False)["high"], 0.9)
        self.assertFalse(t["trustPass"])
        self.assertEqual(typed_judge.thresholds("frame_check", "stub")["high"], 0.9)

    def test_classifiers_return_their_scores(self):
        judge = lambda state, qs: {"answers": dict((k, {"noul": 0.2}) for k in qs), "provider": "stub"}
        r = auto_mode.classify("Change the title", judge, prev_mode="plan")
        self.assertEqual(r["prevMode"], "plan")
        self.assertEqual(set(r["scores"]), set(auto_mode.QUESTIONS))
        t = model_policy.auto_tier("Change the title", judge, "normal")
        self.assertEqual((t["tier"], t["part"]), ("economy", "normal"))
        self.assertEqual(set(t["scores"]), {"open", "impact", "big"})


class ModeGroup(Base):
    def test_needs_enough_marks(self):
        for i in range(3):
            self.mode_row("Tweak the colour %d" % i, 0.45, right="normal")
        p = jc.proposal("mode")
        self.assertIsNone(p["proposed"])
        self.assertIn("Mark 7 more", p["reason"])
        self.assertEqual(p["labelled"], 3)

    def test_proposal_approve_undo(self):
        for i in range(8):
            self.mode_row("Tweak the colour of button %d" % i, 0.45, right="normal")
        for i in range(4):
            self.mode_row("Rework the flow %d" % i, 0.2, right="plan")
        self.mode_row("Unmarked tweak", 0.42)
        p = jc.proposal("mode")
        self.assertEqual(p["before"], {"right": 4, "wrong": 8, "unsure": 0})
        self.assertIsNotNone(p["proposed"])
        self.assertLessEqual(p["proposed"]["cutoff"], 0.45)
        self.assertGreater(p["proposed"]["cutoff"], 0.42)   # nearest the cut-off in use
        self.assertEqual(p["after"]["right"], 12)
        self.assertEqual(len(p["changes"]), 8)
        self.assertEqual(p["changedUnmarked"], 0)
        with self.assertRaises(ValueError):
            jc.approve("mode", {"cutoff": 0.3})
        jc.approve("mode", p["proposed"])
        self.assertEqual(auto_mode.cutoff(), p["proposed"]["cutoff"])
        after = jc.proposal("mode")
        self.assertIsNone(after["proposed"])
        self.assertTrue(after["approvedAt"])
        jc.undo("mode")
        self.assertEqual(auto_mode.cutoff(), auto_mode.THRESHOLD)
        self.assertNotIn("mode", jc.load().get("approved") or {})
        with self.assertRaises(ValueError):
            jc.undo("mode")
        self.assertEqual([h["action"] for h in jc.load()["history"]], ["approve", "undo"])

    def test_mark_validates_and_clears(self):
        did = self.mode_row("Tweak", 0.45)
        with self.assertRaises(ValueError):
            jc.mark("mode", did, "economy")
        with self.assertRaises(ValueError):
            jc.mark("mode", "nope", "normal")
        jc.mark("mode", did, "normal")
        self.assertEqual(jc.proposal("mode")["labelled"], 1)
        jc.mark("mode", did, None)
        self.assertEqual(jc.proposal("mode")["labelled"], 0)

    def test_a_marked_decision_survives_the_log(self):
        did = self.mode_row("Tweak", 0.45, right="normal")
        os.remove(typed_judge.SHADOW_LOG_PATH)
        marked, _ = jc.decisions("mode")
        self.assertEqual([d["id"] for d in marked], [did])
        self.assertEqual(marked[0]["right"], "normal")


class ModelGroup(Base):
    def test_impact_cut_off_follows_marks(self):
        for i in range(10):
            did = self.log(kind="model_tier", part="normal", subject="Change the rule %d" % i,
                           scores={"open": 0.1, "impact": 0.55, "big": 0.1}, answer="economy")
            jc.mark("model", did, "strong")
        for i in range(3):
            did = self.log(kind="model_tier", part="normal", subject="Rename label %d" % i,
                           scores={"open": 0.1, "impact": 0.2, "big": 0.1}, answer="economy")
            jc.mark("model", did, "economy")
        p = jc.proposal("model")
        self.assertIsNotNone(p["proposed"])
        self.assertLessEqual(p["proposed"]["impact"], 0.55)
        self.assertEqual(p["proposed"]["open"], 0.5)
        self.assertEqual(p["after"], {"right": 13, "wrong": 0, "unsure": 0})

    def test_plan_rows_offer_only_mid_and_strong(self):
        self.log(kind="model_tier", part="plan", subject="Plan it", scores={"simple": 0.4}, answer="strong")
        _m, todo = jc.decisions("model")
        self.assertEqual(todo[0]["options"], ["mid", "strong"])


class DsGroups(Base):
    def test_ds_check_fits_a_floor_and_mirrors_labels(self):
        for i in range(10):
            did = self.log(kind="ds_origin", page="home.html", source="page.css .card-%d" % i,
                           answer="ds-copy", confidence=0.8,
                           probabilities={"ds-copy": 0.9, "new-ui": 0.05, "layout": 0.05})
            jc.mark("ds_check", did, "ds-copy")
        self.assertEqual(typed_judge.load_labels().get("r001"), "ds-copy")
        p = jc.proposal("ds_check")
        self.assertEqual(p["current"]["stub.high"], 0.9)
        self.assertEqual(p["before"]["unsure"], 10)
        self.assertIsNotNone(p["proposed"])
        self.assertEqual(p["proposed"]["stub.high"], 0.5)
        jc.approve("ds_check", p["proposed"])
        self.assertEqual(typed_judge.thresholds("ds_role", "stub")["high"], 0.5)
        jc.mark("ds_check", "r001", None)
        self.assertNotIn("r001", typed_judge.load_labels())

    def test_ds_compare_reads_saved_reports(self):
        rid = "20261201-100000-abcdef"
        os.makedirs(os.path.join(visual_report.REPORTS_DIR, rid))
        same = {"gate": 0.8, "border": 0.1, "shape": 0.1, "font": 0.1, "fill": 0.1}
        other = {"gate": 0.1, "border": 0.9, "shape": 0.9, "font": 0.9, "fill": 0.9}
        checks = [{"id": "s0_u%d_vs_btn" % i, "role": "compare", "status": "answered", "call": 1,
                   "selector": ".pay-%d" % i, "x": "Button component", "gate": 0.5,
                   "dims": {"border": 0.1, "shape": 0.1, "font": 0.1, "fill": 0.1},
                   "outcome": "maybe", "known": {"same": same, "other": other}} for i in range(10)]
        report = {"id": rid, "created": "2026-12-01 10:00:00", "project": "sample-portal",
                  "typedChecks": {"provider": "stub", "checks": checks,
                                  "calls": [{"n": 1, "images": [{"file": "pair.png", "label": "A and B"}]}]}}
        with open(os.path.join(visual_report.REPORTS_DIR, rid, "report.json"), "w") as f:
            json.dump(report, f)
        _m, todo = jc.decisions("ds_compare")
        self.assertEqual(len(todo), 10)
        self.assertEqual(todo[0]["images"][0], {"report": rid, "file": "pair.png", "label": "A and B"})
        self.assertIsNone(todo[0]["now"] if "now" in todo[0] else jc.outcome("ds_compare", todo[0],
                                                                            jc.current("ds_compare")))
        for d in todo:
            jc.mark("ds_compare", d["id"], "copy")
        shutil.rmtree(os.path.join(visual_report.REPORTS_DIR, rid))   # pruned: the marks keep it
        p = jc.proposal("ds_compare")
        self.assertEqual(p["labelled"], 10)
        self.assertEqual(p["before"]["unsure"], 10)
        self.assertIsNotNone(p["proposed"])
        self.assertLessEqual(p["proposed"]["sameAt"], 0.55)
        self.assertEqual(p["after"]["right"], 10)


if __name__ == "__main__":
    unittest.main()

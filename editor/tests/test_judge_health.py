#!/usr/bin/env python3
"""Judge health: the known-answer check of the typed judge
(editor/tools/qa/judge_health.py), with a stand-in judge."""
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EDITOR = os.path.dirname(HERE)
for p in (EDITOR, os.path.join(EDITOR, "tools", "qa")):
    if p not in sys.path:
        sys.path.insert(0, p)

import auto_mode  # noqa: E402
import judge_health  # noqa: E402
import model_policy  # noqa: E402


def truth_judge(flip=()):
    """Answers every question of a known request with its known answer,
    except the question ids in `flip`."""
    by_text = {}
    for case in judge_health.TEXT_CASES:
        by_text[case["text"]] = case

    def judge(state, questions, **_kw):
        case = next(c for t, c in by_text.items() if t in state)
        known = dict(case.get("mode", {}))
        known.update(case.get("model", {}))
        answers = {}
        for qid in questions:
            want = known[qid]
            if qid in flip:
                want = not want
            answers[qid] = {"type": "noul", "noul": 0.95 if want else 0.05}
        return {"answers": answers, "provider": "stub", "model": "stub-1"}
    return judge


class TextHealth(unittest.TestCase):
    def test_a_judge_that_knows_every_answer_is_ok(self):
        e = judge_health.text_health(truth_judge())
        self.assertEqual(e["status"], "ok")
        self.assertEqual(e["right"], e["total"])
        self.assertGreater(e["total"], 30)
        self.assertEqual((e["provider"], e["model"]), ("stub", "stub-1"))

    def test_a_question_answered_wrong_is_named(self):
        e = judge_health.text_health(truth_judge(flip=("question_only",)))
        q = next(r for r in e["questions"] if r["id"] == "question_only")
        self.assertEqual((q["status"], q["right"]), ("fail", 0))
        self.assertTrue(q["wrong"])
        self.assertNotEqual(e["status"], "ok")

    def test_a_judge_that_does_not_answer_is_an_error(self):
        def down(state, questions, **_kw):
            raise RuntimeError("no key")
        e = judge_health.text_health(down)
        self.assertEqual(e["status"], "error")
        self.assertIn("no key", e["summary"])

    def test_cases_ask_only_real_questions(self):
        model_ids = set(model_policy.REQUEST_QUESTIONS) | {"simple"}
        for case in judge_health.TEXT_CASES:
            self.assertLessEqual(set(case.get("mode", {})), set(auto_mode.QUESTIONS))
            self.assertLessEqual(set(case.get("model", {})), model_ids)

    def test_each_question_is_read_at_its_own_cutoff(self):
        e = judge_health.text_health(truth_judge())
        cuts = judge_health.model_cutoffs()
        for q in e["questions"]:
            self.assertEqual(q["cutoff"], auto_mode.THRESHOLD if q["group"] == "mode" else cuts[q["id"]])


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = judge_health.HEALTH_PATH
        judge_health.HEALTH_PATH = os.path.join(self.tmp, "judge-health.json")

    def tearDown(self):
        judge_health.HEALTH_PATH = self.old

    def test_the_entry_before_is_kept_as_previous(self):
        judge_health.save_entry({"tier": "text", "provider": "stub", "status": "ok", "summary": "a",
                                 "checkedAt": 1.0, "model": "m1"})
        judge_health.save_entry({"tier": "text", "provider": "stub", "status": "fail", "summary": "b",
                                 "checkedAt": 2.0, "model": "m2"})
        e = judge_health.load()["providers"]["stub"]["text"]
        self.assertEqual(e["status"], "fail")
        self.assertEqual(e["previous"], {"checkedAt": 1.0, "status": "ok", "summary": "a", "model": "m1"})

    def test_stale(self):
        now = time.time()
        self.assertEqual(judge_health.stale(None), "never checked")
        fresh = {"checkedAt": now - 3600, "model": "m1"}
        self.assertIsNone(judge_health.stale(fresh, "m1", now))
        self.assertIn("model changed", judge_health.stale(fresh, "m2", now))
        self.assertIn("days ago", judge_health.stale({"checkedAt": now - 8 * 86400, "model": "m1"}, "m1", now))


class Rules(unittest.TestCase):
    def test_rules_come_from_the_modules_that_apply_them(self):
        r = judge_health.rules()
        self.assertEqual(r["mode"]["cutoff"], auto_mode.THRESHOLD)
        self.assertEqual([q["id"] for q in r["mode"]["ifOnlyYes"]], list(auto_mode.QUESTIONS))
        only = {q["id"]: q["mode"] for q in r["mode"]["ifOnlyYes"]}
        self.assertEqual((only["question_only"], only["affects_other"], only["new_layout"]),
                         ("normal", "triage", "plan"))
        self.assertEqual([(t["id"], t["cutoff"], t["tier"]) for t in r["model"]["thinking"]],
                         [(k, at, tier) for k, at, tier, _w in model_policy.THINKING])
        self.assertEqual({p["part"] for p in r["model"]["profiles"]}, set(model_policy.AUTO_PROFILES))


if __name__ == "__main__":
    unittest.main()

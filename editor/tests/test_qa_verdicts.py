"""qa_verdicts.py: parse each chat check's verdict, log it, notice the thread acting."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import qa_verdicts


VISUAL_QA_FAIL = """Here is the verdict.

```
VISUAL-QA FAIL - orders.html
orders.html: QA pass · scope: 2 changed selector(s), 2 state(s), 0 case(s) · 3 finding(s): 1 problems, 1 fine, 1 unexamined · report 20261118-101010-abc123
- PROBLEM s0_r2 (main, .totals-row, x1): judge: "cut off?" (0.81). The totals row overlaps the footer by 12px -> styles.css:40
- FINE s0_r3 (main, .status-col, x1): judge: "misaligned?" (0.52). Measured columns line up.
- UNEXAMINED s1_r1 (filters, .chip, x4): judge: "uneven?" (0.4), not looked at closely
- NOT CHECKED empty state: no changed element on it
```"""

DS_COMPARE_NEW = """DS-COMPARE PASS - orders.html
orders.html: 1 unrecognised element(s) in scope, 0 layout, 1 compared · report 20261118-101011-def456
- NEW n1 (.summary-strip, x1): a summary strip -> standardise: propose it for the design system"""

DS_GUARD_FIXED = """DS-GUARD FIXED - ds=sample pages=1
fixed: ds-class-redefined 1 (moved the local rule), cross-page-fork 4 (renamed page classes)
kept (justified): none
promotion candidates: none
render check: ok"""

VERIFIER_NOTES = "**PASS-WITH-NOTES**\n\n1. The table scrolls sideways at 1024px, as before."


def transcript(path, final):
    lines = [
        {"type": "user", "message": {"role": "user", "content": "brief"}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Working on it."}]}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash", "input": {}}]}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": final}]}},
    ]
    with open(path, "w") as fh:
        for ln in lines:
            fh.write(json.dumps(ln) + "\n")


class Parse(unittest.TestCase):
    def test_visual_qa_fail_counts_every_line_kind(self):
        p = qa_verdicts.parse("visual QA", VISUAL_QA_FAIL)
        self.assertEqual(p["verdict"], "FAIL")
        self.assertEqual(p["outcome"], "found")
        self.assertEqual(p["counts"]["problem"], 1)
        self.assertEqual(p["counts"]["fine"], 1)
        self.assertEqual(p["counts"]["unexamined"], 1)
        self.assertEqual(p["counts"]["not-checked"], 1)

    def test_visual_qa_not_run(self):
        p = qa_verdicts.parse("visual QA", "VISUAL-QA NOT RUN - a.html: typed judgment for visual checks is off")
        self.assertEqual((p["verdict"], p["outcome"]), ("NOT RUN", "not-run"))

    def test_ds_compare_pass_with_new_is_notes(self):
        p = qa_verdicts.parse("DS compare", DS_COMPARE_NEW)
        self.assertEqual((p["verdict"], p["outcome"]), ("PASS", "notes"))
        self.assertEqual(p["counts"]["new"], 1)

    def test_ds_compare_fail_and_plain_pass(self):
        self.assertEqual(qa_verdicts.parse("DS compare", "DS-COMPARE FAIL - a.html\n- COPY c1 (.x, x1, rule a.css:3): rebuilds .btn -> use .btn")["outcome"], "found")
        self.assertEqual(qa_verdicts.parse("DS compare", "DS-COMPARE PASS - a.html\na.html: 0 unrecognised element(s)")["outcome"], "clean")

    def test_ds_guard_fixed_sums_rule_counts(self):
        p = qa_verdicts.parse("DS guard", DS_GUARD_FIXED)
        self.assertEqual((p["verdict"], p["outcome"]), ("FIXED", "found"))
        self.assertEqual(p["counts"]["fixed"], 5)
        self.assertEqual(qa_verdicts.parse("DS guard", "DS-GUARD CLEAN - a.html: no drift.")["outcome"], "clean")
        self.assertEqual(qa_verdicts.parse("DS guard", "DS-GUARD SKIPPED - no design system bound.")["outcome"], "not-run")

    def test_verifier_first_line(self):
        self.assertEqual(qa_verdicts.parse("visual verification", VERIFIER_NOTES)["outcome"], "notes")
        self.assertEqual(qa_verdicts.parse("visual verification", "**PASS**: all checks passed")["outcome"], "clean")
        self.assertEqual(qa_verdicts.parse("visual verification", "FAIL - the button is clipped")["outcome"], "found")

    def test_no_verdict_line_is_unknown(self):
        p = qa_verdicts.parse("visual QA", "I could not finish.")
        self.assertEqual((p["verdict"], p["outcome"]), (None, "unknown"))


class Watch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        self.out = os.path.join(self.tmp, "task.output")
        transcript(self.out, VISUAL_QA_FAIL)
        self.w = qa_verdicts.Watch(inline=True)

    def job(self, **kw):
        base = {"type": "job", "jobId": "j1", "toolUseId": "t1", "qaCheck": "visual QA",
                "status": "completed", "usage": {"total_tokens": 41000, "tool_uses": 16, "duration_ms": 240000}}
        base.update(kw)
        return base

    def rows(self):
        return qa_verdicts.read(self.root)

    def test_waits_for_the_output_file_then_logs_once(self):
        self.w.on_event(self.root, "r1", "agent", self.job())
        self.assertEqual(self.rows(), [])
        self.w.on_event(self.root, "r1", "agent", self.job(outputFile=self.out))
        self.w.on_event(self.root, "r1", "agent", self.job(outputFile=self.out))
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verdict"], "FAIL")
        self.assertEqual(rows[0]["durationMs"], 240000)
        self.assertIn("PROBLEM s0_r2", rows[0]["text"])

    def test_running_jobs_and_non_checks_are_ignored(self):
        self.w.on_event(self.root, "r1", "agent", self.job(status="running", outputFile=self.out))
        self.w.on_event(self.root, "r1", "agent", {"type": "job", "jobId": "j9", "status": "completed", "outputFile": self.out})
        self.assertEqual(self.rows(), [])

    def test_stopped_check_is_logged_without_reading(self):
        self.w.on_event(self.root, "r1", "agent", self.job(status="stopped", waived=True))
        row = self.rows()[0]
        self.assertEqual((row["outcome"], row["waived"]), ("stopped", True))

    def test_thread_edit_after_a_check_marks_it_acted(self):
        self.w.on_event(self.root, "r1", "agent", self.job(outputFile=self.out))
        # a subagent's own edit does not count
        self.w.on_event(self.root, "r1", "agent", {"type": "tool_use", "name": "Edit", "sidechain": True, "parentToolUseId": "t1"})
        self.w.on_event(self.root, "r1", "agent", {"type": "tool_use", "name": "Edit"})
        self.w.on_event(self.root, "r1", "agent", {"type": "tool_use", "name": "Write"})
        acted = [r for r in self.rows() if r["type"] == "acted"]
        self.assertEqual(len(acted), 1)
        self.assertEqual(acted[0]["jobIds"], ["j1"])

    def test_user_message_closes_the_window(self):
        self.w.on_event(self.root, "r1", "agent", self.job(outputFile=self.out))
        self.w.on_event(self.root, "r1", "user_message", {"text": "next thing"})
        self.w.on_event(self.root, "r1", "agent", {"type": "tool_use", "name": "Edit"})
        self.assertEqual([r for r in self.rows() if r["type"] == "acted"], [])

    def test_tally(self):
        self.w.on_event(self.root, "r1", "agent", self.job(outputFile=self.out))
        self.w.on_event(self.root, "r1", "agent", {"type": "tool_use", "name": "Edit"})
        clean = os.path.join(self.tmp, "clean.output")
        transcript(clean, "VISUAL-QA PASS - a.html\na.html: QA pass · report 1")
        self.w.on_event(self.root, "r1", "agent", self.job(jobId="j2", outputFile=clean))
        t = qa_verdicts.tally(self.root)["checks"]["visual QA"]
        self.assertEqual(t["runs"], 2)
        self.assertEqual(t["outcomes"], {"found": 1, "clean": 1})
        self.assertEqual(t["foundRate"], 0.5)
        self.assertEqual(t["foundAndActed"], 1)
        self.assertEqual(t["notCheckedLines"], 1)
        self.assertEqual(t["medianSeconds"], 240)


class RunStateHook(unittest.TestCase):
    """The daemon's RunState.append feeds the watcher for project runs."""

    def test_append_logs_a_finished_check(self):
        import serve
        tmp = tempfile.mkdtemp()
        out = os.path.join(tmp, "task.output")
        transcript(out, DS_GUARD_FIXED)
        st = serve.RunState("qv1", None, "claude", "main", "freeform", "x", project_root=tmp)
        st.qa_watch = qa_verdicts.Watch(inline=True)
        with patch.object(serve, "_chat_jsonl_append"), patch.object(serve, "_settle_run_jobs"):
            st.append("agent", {"type": "job", "jobId": "g1", "toolUseId": "g1", "source": "native",
                                "qaCheck": "DS guard", "status": "completed", "outputFile": out})
        rows = qa_verdicts.read(tmp)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["check"], rows[0]["verdict"], rows[0]["runId"]), ("DS guard", "FIXED", "qv1"))


if __name__ == "__main__":
    unittest.main()

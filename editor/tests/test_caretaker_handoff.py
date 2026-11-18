"""The Caretaker's handoff: finished runs reach it even when the daemon once
stopped in the middle of a review, and it never retries a handoff its thread
would refuse. No CLI or model calls."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_taste import Workspace, serve  # noqa: E402

import caretaker  # noqa: E402

JOB = {"type": "job", "jobId": "a407995addb0fc6b6", "toolUseId": "toolu_01", "source": "native",
       "runtime": "claude", "background": False, "description": "Checking the images",
       "qaCheck": "visual verification", "required": True}


class HandoffTests(Workspace):
    def setUp(self):
        super().setUp()
        p = patch.object(caretaker, "runtime", return_value="claude")
        p.start()
        self.patches.append(p)

    def thread(self, proc=None, turn_done=True):
        st = serve.RunState("ck%014d" % 1, proc, "claude", "main", "freeform", caretaker.THREAD_TITLE,
                            project_root=str(self.work))
        st.scope, st.section, st.turn_done = "system", "caretaker", turn_done
        serve.RUNS[st.run_id] = st
        self.addCleanup(serve.RUNS.pop, st.run_id, None)
        d = caretaker.load()
        d["state"]["threadRunId"] = st.run_id
        caretaker.save(d)
        return st

    def test_a_job_the_daemon_stopped_mid_review_does_not_hold_the_thread(self):
        st = self.thread()
        st.append("agent", {**JOB, "status": "running"})
        # what the shutdown writes, and what every restart reloads it as
        st.append("agent", {**JOB, "status": "unknown", "detail": "runtime disconnected before job completion"})
        self.assertTrue(serve._pending_run_jobs(st), "the old rule: held open for good")
        self.assertFalse(caretaker._manager_busy())
        self.assertEqual(st.jobs[JOB["jobId"]]["status"], "stopped")
        self.assertFalse(serve._pending_run_jobs(st))
        caretaker._fresh_session(st, "backfill-20261030-0309-835c", "Image backfill results")
        marker = [e["data"] for e in st.events if e.get("type") == "agent" and e["data"].get("type") == "compact"]
        self.assertEqual([m.get("runKey") for m in marker], ["backfill-20261030-0309-835c"])

    def test_an_agent_still_at_work_keeps_the_handoff_waiting(self):
        st = self.thread(proc=SimpleNamespace(poll=lambda: None, stdin=None), turn_done=True)
        st.append("agent", {**JOB, "status": "running", "background": True})
        self.assertTrue(caretaker._manager_busy(), "the handoff would refuse, so the loop must wait")
        self.assertEqual(st.jobs[JOB["jobId"]]["status"], "running", "a live agent's job is left alone")
        res = caretaker._wake_manager("backfill-20261118-0340-80be", "check it", "Image backfill results")
        self.assertTrue(res.get("busy"))
        self.assertIsNone(caretaker.load()["state"]["runs"].get("backfill-20261118-0340-80be"))


if __name__ == "__main__":
    unittest.main()

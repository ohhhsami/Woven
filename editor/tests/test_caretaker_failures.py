"""Caretaker runs that fail say so: a worker whose CLI turn failed (an
expired sign-in closed as "done", an error result, a crash) ends as failed
with its reason, and a failed sign-in holds the next runs until the login
changes. Image backfill skips an image that keeps failing, so the others get
drawn, and gives one image call a limit in awake time. No CLI or model calls."""
import json
from pathlib import Path
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_taste import Workspace, serve  # noqa: E402

import caretaker  # noqa: E402

AUTH = "Failed to authenticate: OAuth session expired and could not be refreshed"
LOGIN = "2026-12-15T22:00:47.783Z"
FUTURE = "2099-01-01T00:00:00.000Z"


def worker_state(run_id, events):
    """A finished worker run, its events in the shape serve.py records them."""
    st = serve.RunState(run_id, None, "claude", "main", "freeform", "Muse, run x", project_root="/tmp")
    st.scope, st.section = "system", caretaker.WORKER_SECTION
    st.append("user_message", {"text": "Run key: x", "auto": "caretaker"})
    for typ, data in events:
        st.append(typ, data)
    return st


def auth_failure_events():
    """What the Claude CLI sent when its sign-in had expired: the error as
    the only text, and a turn closed as done/success with is_error set."""
    return [("agent", {"type": "status", "label": "starting", "model": "claude-opus-5-5", "sessionId": "s1"}),
            ("agent", {"type": "text_delta", "delta": AUTH}),
            ("agent", {"type": "status", "label": "done", "subtype": "success", "result": AUTH,
                       "isError": True, "sidechain": False})]


class Base(Workspace):
    def setUp(self):
        super().setUp()
        for p in (patch.object(caretaker, "runtime", return_value="claude"),
                  patch.object(caretaker, "_login_probe", side_effect=lambda rt: dict(self.probe)),
                  patch.object(caretaker, "_image_route",
                               return_value={"ok": True, "provider": "openai", "model": "gpt-image-2"}),
                  patch.object(serve, "detect_agent_bin", return_value="/usr/local/bin/claude"),
                  patch.object(caretaker, "_try_reviews")):
            p.start()
            self.patches.append(p)
        self.probe = {"ok": True, "reason": "", "stamp": LOGIN}
        caretaker._AVAIL["val"] = None


class WorkerFailureTests(Base):
    def worker_run(self, job="muse", trigger="scheduled", events=None, drafts=0):
        key = caretaker._run_record(job, trigger)
        st = worker_state("w" + key[-4:] + "000000000000", events if events is not None else auth_failure_events())
        serve.RUNS[st.run_id] = st
        self.addCleanup(serve.RUNS.pop, st.run_id, None)
        d = caretaker.load()
        d["state"]["runs"][key].update(workerRunId=st.run_id, workerStartedAt=time.time() - 15)
        caretaker.save(d)
        for i in range(drafts):
            caretaker._save_prop({"id": "sample-draft-%d" % i, "kind": "entry", "runKey": key, "job": job,
                                  "status": "draft", "createdAt": time.time(), "title": "Sample %d" % i})
        return key, st.run_id

    def test_an_expired_sign_in_closed_as_done_ends_the_run_failed(self):
        key, rid = self.worker_run()
        caretaker._finalize_worker(key, rid)
        run = caretaker.load()["state"]["runs"][key]
        self.assertEqual(run["status"], "failed", "the old rule recorded it as done with 0 proposals")
        self.assertEqual(run["summary"], AUTH)
        self.assertEqual(run["workerError"], AUTH)
        self.assertEqual(caretaker.load()["state"]["jobs"]["muse"]["lastStatus"], "failed")
        self.assertNotIn(key, caretaker.load()["state"].get("reviewQueue") or [])

    def test_a_failed_sign_in_holds_runs_until_the_login_changes(self):
        key, rid = self.worker_run()
        caretaker._finalize_worker(key, rid)
        self.assertEqual(caretaker.load()["state"]["authFailure"]["login"], LOGIN)
        av = caretaker.availability(fresh=True)
        self.assertFalse(av["muse"]["ok"])
        self.assertIn("could not sign in (Failed to authenticate", av["muse"]["reason"])
        self.assertFalse(av["backfill"]["ok"], "backfill's prompts and the review need the CLI too")
        self.assertFalse(caretaker.start_job("muse", "manual")["ok"])
        self.probe = {"ok": True, "reason": "", "stamp": FUTURE}   # the user signed in again
        self.assertTrue(caretaker.availability(fresh=True)["muse"]["ok"])

    def test_the_hold_ends_after_a_while_and_after_a_run_that_works(self):
        key, rid = self.worker_run()
        caretaker._finalize_worker(key, rid)
        d = caretaker.load()
        d["state"]["authFailure"]["at"] = time.time() - caretaker.AUTH_HOLD_S - 1
        caretaker.save(d)
        self.assertTrue(caretaker.availability(fresh=True)["muse"]["ok"])
        caretaker._note_auth("")
        self.assertNotIn("authFailure", caretaker.load()["state"])

    def test_a_failure_that_is_not_about_signing_in_does_not_hold_runs(self):
        events = [("agent", {"type": "text_delta", "delta": "Working"}),
                  ("agent", {"type": "status", "label": "error", "subtype": "error_max_turns", "sidechain": False})]
        key, rid = self.worker_run(events=events)
        caretaker._finalize_worker(key, rid)
        run = caretaker.load()["state"]["runs"][key]
        self.assertEqual(run["status"], "failed")
        self.assertTrue(run["summary"].startswith("Error_max_turns"))
        self.assertNotIn("authFailure", caretaker.load()["state"])
        self.assertTrue(caretaker.availability(fresh=True)["muse"]["ok"])

    def test_drafts_saved_before_a_failed_turn_are_still_checked(self):
        events = [("agent", {"type": "text_delta", "delta": "API Error: the response stalled mid-stream"}),
                  ("agent", {"type": "status", "label": "done", "subtype": "success",
                             "result": "API Error: the response stalled mid-stream", "sidechain": False})]
        key, rid = self.worker_run(events=events, drafts=2)
        caretaker._finalize_worker(key, rid)
        run = caretaker.load()["state"]["runs"][key]
        self.assertEqual(run["status"], "reviewing")
        self.assertIn(key, caretaker.load()["state"]["reviewQueue"])
        self.assertIn("turn failed before it finished: API Error", caretaker._review_steps(key))

    def test_a_run_asked_for_in_chat_that_could_not_sign_in_shows_on_the_page(self):
        key, rid = self.worker_run(trigger="chat")
        caretaker._finalize_worker(key, rid)
        self.assertEqual(caretaker.load()["state"]["runs"][key]["status"], "failed",
                         "the Caretaker cannot run either, so nobody would tell the user")
        with patch.object(caretaker, "live", return_value={}), \
                patch.object(caretaker, "_thread", return_value=(None, None)):
            shown = [r["key"] for r in caretaker.status()["recentRuns"]]
        self.assertIn(key, shown)

    def test_the_report_reads_every_way_a_turn_fails(self):
        def report(*events):
            return caretaker._worker_report(worker_state("r%015d" % len(events), list(events)))
        ok = report(("agent", {"type": "text_delta", "delta": "Drafted 3 entries."}),
                    ("agent", {"type": "status", "label": "done", "subtype": "success", "result": "Drafted 3 entries.",
                               "isError": False, "sidechain": False}))
        self.assertEqual(ok, ("Drafted 3 entries.", ""))
        crashed = report(("agent", {"type": "text_delta", "delta": "Looking"}),
                         ("end", {"exitCode": 1, "effectiveExitCode": 1, "stopReason": None}))
        self.assertEqual(crashed[1], "the agent exited with code 1 before it finished")
        stopped = report(("end", {"exitCode": -15, "stopReason": "user-stop"}))
        self.assertEqual(stopped[1], "", "a run the user stopped did not fail")
        exited_after = report(("agent", {"type": "status", "label": "done", "subtype": "success", "result": "Done.",
                                         "sidechain": False}),
                              ("end", {"exitCode": 1, "stopReason": None}))
        self.assertEqual(exited_after[1], "", "the turn's result counts, not how the process left after it")
        sub = report(("agent", {"type": "status", "label": "error", "sidechain": True, "result": "x"}))
        self.assertEqual(sub[1], "", "a subagent's error is not the worker's")

    def test_the_image_checker_says_when_it_could_not_run(self):
        st = worker_state("look00000000000a", auth_failure_events())
        st.turn_done = True
        serve.RUNS[st.run_id] = st
        self.addCleanup(serve.RUNS.pop, st.run_id, None)
        caretaker._LOOKS["job1"] = {"runId": st.run_id, "at": time.time()}
        res = caretaker.look_wait("job1", 0)
        self.assertTrue(res["failed"])
        self.assertEqual(res["verdict"], "The image checker could not run: " + AUTH)


BAD_GATEWAY = "API Error: 502 Error response. This is a server-side issue, usually temporary."


class ReviewRetryTests(Base):
    """A review whose turn failed is tried again, with no limit, instead of
    closing the run with its drafts hidden for good."""

    def reviewing_run(self, manager_events):
        key = caretaker._run_record("muse", "scheduled")
        d = caretaker.load()
        d["state"]["runs"][key].update(status="reviewing", wokenAt=time.time() - 600)
        st = serve.RunState("mgr0000000000001", None, "claude", "main", "freeform", "Caretaker", project_root="/tmp")
        st.scope, st.section, st.turn_done = "system", "caretaker", True
        st.append("user_message", {"text": "Muse finished run `%s`: 1 draft to check." % key, "auto": "caretaker"})
        for typ, data in manager_events:
            st.append(typ, data)
        serve.RUNS[st.run_id] = st
        self.addCleanup(serve.RUNS.pop, st.run_id, None)
        d["state"]["threadRunId"] = st.run_id
        caretaker.save(d)
        caretaker._save_prop({"id": "sample-draft-r", "kind": "entry", "runKey": key, "job": "muse",
                              "status": "draft", "createdAt": time.time(), "title": "Sample"})
        return key

    def failed_turn(self):
        return [("agent", {"type": "status", "label": "done", "subtype": "success", "result": BAD_GATEWAY,
                           "isError": True, "sidechain": False})]

    def test_a_review_that_failed_goes_back_in_the_queue(self):
        key = self.reviewing_run(self.failed_turn())
        caretaker._reconcile_runs()
        d = caretaker.load()
        run = d["state"]["runs"][key]
        self.assertEqual(run["status"], "reviewing", "the old rule ended it: 1 draft left unreviewed")
        self.assertIn(key, d["state"]["reviewQueue"])
        self.assertEqual(run["reviewRetries"], 1)
        self.assertGreater(run["retryAt"], time.time())
        self.assertTrue(run["retryReason"].startswith("API Error: 502"))
        rows = caretaker.review_retries()
        self.assertEqual([r["key"] for r in rows], [key])
        self.assertEqual(caretaker.status(lite=True)["reviewRetries"][0]["key"], key)

    def test_retries_have_no_limit_and_wait_longer_each_time(self):
        key = self.reviewing_run(self.failed_turn())
        waits = []
        for _ in range(8):
            d = caretaker.load()
            d["state"]["reviewQueue"] = []
            d["state"]["runs"][key]["wokenAt"] = time.time() - 600
            caretaker.save(d)
            caretaker._reconcile_runs()
            run = caretaker.load()["state"]["runs"][key]
            waits.append(round(run["retryAt"] - time.time()))
        self.assertEqual(caretaker.load()["state"]["runs"][key]["status"], "reviewing")
        self.assertEqual(caretaker.load()["state"]["runs"][key]["reviewRetries"], 8)
        self.assertEqual(waits[0], 300)
        self.assertEqual(waits[-1], 3600)

    def test_the_retry_waits_its_turn_and_tells_the_caretaker_what_failed(self):
        key = self.reviewing_run(self.failed_turn())
        caretaker._reconcile_runs()
        woken = []
        with patch.object(caretaker, "_manager_busy", return_value=False), \
                patch.object(caretaker, "availability", return_value={"muse": {"ok": True}}), \
                patch.object(caretaker, "_wake_manager",
                             side_effect=lambda k, text, label: woken.append(text) or {"ok": True}):
            self.real_try_reviews()
            self.assertEqual(woken, [], "woken before its retry delay")
            d = caretaker.load()
            d["state"]["runs"][key]["retryAt"] = time.time() - 1
            caretaker.save(d)
            self.real_try_reviews()
        self.assertEqual(len(woken), 1)
        self.assertIn("Your last check of this run failed", woken[0])
        self.assertIn("API Error: 502", woken[0])

    def test_a_review_that_ended_normally_still_ends(self):
        done = [("agent", {"type": "text_delta", "delta": "Checked."}),
                ("agent", {"type": "status", "label": "done", "subtype": "success", "result": "Checked.",
                           "sidechain": False})]
        key = self.reviewing_run(done)
        caretaker._reconcile_runs()
        run = caretaker.load()["state"]["runs"][key]
        self.assertEqual(run["status"], "ended")
        self.assertNotIn(key, caretaker.load()["state"].get("reviewQueue") or [])

    def setUp(self):
        self.real_try_reviews = caretaker._try_reviews
        super().setUp()


class LoginProbeTests(Workspace):
    def probe(self, stdout):
        with patch.object(serve, "detect_agent_bin", return_value="/usr/local/bin/claude"), \
                patch.object(serve, "_agent_logged_in", return_value=True), \
                patch.object(caretaker.subprocess, "run", return_value=SimpleNamespace(stdout=stdout, returncode=0)):
            return caretaker._login_probe("claude")

    def test_claude_auth_status_says_when_a_login_expired(self):
        old = self.probe(json.dumps({"loggedIn": True, "loginExpiresAt": "2026-11-15T22:00:47.783Z"}))
        self.assertFalse(old["ok"])
        self.assertIn("sign-in expired on Nov", old["reason"])
        live = self.probe(json.dumps({"loggedIn": True, "loginExpiresAt": FUTURE}))
        self.assertEqual((live["ok"], live["stamp"]), (True, FUTURE))
        out = self.probe(json.dumps({"loggedIn": False}))
        self.assertEqual((out["ok"], out["reason"]), (False, "sign in to Claude Code first."))

    def test_a_cli_without_auth_status_falls_back_to_the_stored_login(self):
        self.assertEqual(self.probe("error: unknown option '--json'\n"), {"ok": True, "reason": "", "stamp": None})


def entry(slug, n=1):
    imgs = "".join("  - src: %s-%d.png\n    reason: Take %d.\n" % (slug, i, i) for i in range(1, n + 1))
    return "---\nname: %s\nimages:\n%s---\n# %s\n\nAn entry.\n" % (slug, imgs, slug.title())


class BackfillTests(Base):
    ENTRIES = ("aesthetic-aaa-one", "aesthetic-bbb-two", "aesthetic-ccc-three", "aesthetic-ddd-four")

    def setUp(self):
        super().setUp()
        lib = self.install / "catalog"
        for f in lib.iterdir():
            f.unlink()
        for slug in self.ENTRIES:
            (lib / (slug + ".md")).write_text(entry(slug), encoding="utf-8")
        self.calls = []
        self.broken = {"aesthetic-aaa-one-1.png"}
        p = patch.object(caretaker, "_write_prompt", side_effect=lambda text, src, reason, avoid: "x" * 60)
        p.start()
        self.patches.append(p)

    def draw(self, prompt, aspect, out):
        name = Path(out).name
        self.calls.append(name)
        if name in self.broken:
            raise TimeoutError("The read operation timed out")
        Path(out).write_bytes(b"png")

    def backfill(self, per=2):
        key = caretaker._run_record("backfill", "scheduled")
        with patch.object(caretaker, "_generate_png", side_effect=self.draw):
            caretaker._backfill_work(key, per)
        return caretaker.load()["state"]["runs"][key]

    def test_an_image_that_failed_twice_is_skipped_so_the_rest_get_drawn(self):
        first = self.backfill()
        self.assertEqual(self.calls, ["aesthetic-aaa-one-1.png", "aesthetic-bbb-two-1.png"])
        self.assertEqual(first["status"], "reviewing")
        self.backfill()
        self.assertEqual(self.calls[2:], ["aesthetic-aaa-one-1.png", "aesthetic-ccc-three-1.png"])
        fails = caretaker.load()["state"]["imageFails"]
        self.assertEqual(fails["aesthetic-aaa-one.md/aesthetic-aaa-one-1.png"]["n"], 2)
        third = self.backfill()
        self.assertEqual(self.calls[4:], ["aesthetic-ddd-four-1.png"], "the old rule tried aaa first every day")
        self.assertIn("Skipped 1 image that failed 2 times in a row", third["summary"])

    def test_a_skipped_image_is_tried_again_after_a_week_and_forgotten_once_drawn(self):
        self.backfill()
        self.backfill()
        d = caretaker.load()
        d["state"]["imageFails"]["aesthetic-aaa-one.md/aesthetic-aaa-one-1.png"]["at"] = time.time() - 8 * 86400
        caretaker.save(d)
        self.broken.clear()
        self.calls.clear()
        self.backfill()
        self.assertEqual(self.calls[0], "aesthetic-aaa-one-1.png")
        self.assertEqual(caretaker.load()["state"]["imageFails"], {})

    def test_a_prompt_writer_that_cannot_sign_in_stops_the_run_and_blames_no_image(self):
        with patch.object(caretaker, "_write_prompt", side_effect=RuntimeError(AUTH)):
            run = self.backfill(per=4)
        self.assertEqual(self.calls, [])
        self.assertEqual(run["status"], "failed")
        self.assertTrue(run["summary"].startswith("Stopped early: Claude Code could not sign in"))
        self.assertEqual(caretaker.load()["state"].get("imageFails") or {}, {})
        self.assertEqual(caretaker.load()["state"]["authFailure"]["reason"], AUTH)

    def test_a_prompt_writer_failing_twice_in_a_row_stops_the_run(self):
        with patch.object(caretaker, "_write_prompt", side_effect=RuntimeError("exit 1")) as writer:
            run = self.backfill(per=4)
        self.assertEqual(writer.call_count, 2, "the old rule ran all of them, each failing the same way")
        self.assertTrue(run["summary"].startswith("Stopped early: the prompt writer (Claude Code) failed twice"))
        self.assertEqual(caretaker.load()["state"].get("imageFails") or {}, {})
        self.assertNotIn("authFailure", caretaker.load()["state"])

    def test_a_call_the_computer_slept_through_is_retried_once_and_not_counted(self):
        slept = iter([True, True, True])

        def draw(prompt, aspect, out):
            self.calls.append(Path(out).name)
            if next(slept, False):
                raise caretaker.ImageCallSlept("the computer slept during it (timed out)")
            Path(out).write_bytes(b"png")
        key = caretaker._run_record("backfill", "scheduled")
        with patch.object(caretaker, "_generate_png", side_effect=draw):
            caretaker._backfill_work(key, 2)
        self.assertEqual(self.calls, ["aesthetic-aaa-one-1.png"] * 2 + ["aesthetic-bbb-two-1.png"] * 2)
        self.assertEqual(caretaker.load()["state"].get("imageFails") or {}, {})
        self.assertIn("aesthetic-aaa-one-1.png: the computer slept during it",
                      caretaker.load()["state"]["runs"][key]["summary"])

    def test_work_time_is_awake_time(self):
        clock = iter([100.0, 160.0])
        with patch.object(caretaker.time, "monotonic", side_effect=lambda: next(clock, 160.0)):
            run = self.backfill(per=1)
        self.assertEqual(run["workSeconds"], 60)


class ImageCallLimitTests(Workspace):
    def test_one_image_call_gives_up_at_its_limit(self):
        def slow(key, prompt, model, aspect, options):
            time.sleep(2)
            return b"png"
        with patch.object(caretaker, "_image_route", return_value={"ok": True, "provider": "openai", "model": "m"}), \
                patch.object(serve, "_resolve_provider_key", return_value="k"), \
                patch.object(serve, "_openai_generate_image", side_effect=slow), \
                patch.object(caretaker, "IMAGE_CALL_S", 0.2):
            t0 = time.monotonic()
            with self.assertRaises(TimeoutError):
                caretaker._generate_png("p" * 50, "1:1", str(self.work / "out.png"))
            self.assertLess(time.monotonic() - t0, 1.5)
        self.assertFalse((self.work / "out.png").exists())

    def test_a_call_that_failed_across_a_sleep_is_the_sleeps_fault(self):
        wall = iter([1000.0])

        def reset():
            raise ConnectionResetError("[Errno 54] Connection reset by peer")
        with patch.object(caretaker.time, "time", side_effect=lambda: next(wall, 1000.0 + 5 * 3600)):
            with self.assertRaises(caretaker.ImageCallSlept) as cm:
                caretaker._limited(reset, 30, "the image")
        self.assertIn("Connection reset by peer", str(cm.exception))
        with self.assertRaises(ConnectionResetError):
            caretaker._limited(reset, 30, "the image")


if __name__ == "__main__":
    unittest.main()

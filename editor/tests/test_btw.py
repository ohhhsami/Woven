"""Side questions on a chat thread: the composer's `/btw <question>`.

The daemon answers from the thread's own event log with one tool-less call on
the thread runtime's FAST model, so it works the same on every CLI and never
touches the thread: nothing is appended, nothing reaches the agent, and a
running turn goes on.

Run: python3 -m unittest discover -s editor/tests -p test_btw.py -v
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import btw
import serve


def ev(seq, kind, **data):
    return {"seq": seq, "type": kind, "data": data}


THREAD = [
    ev(0, "user_message", text="[Context: workflow canvas]\n\nadd a pricing table to the landing page"),
    ev(1, "agent", type="text_delta", delta="Reading the "),
    ev(2, "agent", type="text_delta", delta="landing page first."),
    ev(3, "agent", type="tool_use", name="Bash",
       input={"command": "ls source/main", "description": "List the pages"}),
    ev(4, "agent", type="tool_result", content="index.html\npricing.html"),
    ev(5, "agent", type="text_delta", delta="SUBAGENT CHATTER", sidechain=True),
    ev(6, "agent", type="text_delta", delta="Added a three-tier pricing table."),
    ev(7, "user_message", text="Plan check: the 2 split threads finished.", auto="split-check"),
]


class ExcerptTests(unittest.TestCase):
    def test_keeps_the_words_and_actions_not_the_noise(self):
        out = btw.excerpt(THREAD)
        self.assertIn("USER: add a pricing table to the landing page", out)
        self.assertNotIn("[Context:", out)
        self.assertIn("AGENT: Reading the landing page first.", out)
        self.assertIn("[agent used Bash: List the pages]", out)
        self.assertIn("AGENT: Added a three-tier pricing table.", out)
        self.assertIn("AUTO (the app, for the user): Plan check", out)
        self.assertNotIn("SUBAGENT CHATTER", out)   # subagent output
        self.assertNotIn("pricing.html", out)       # tool results

    def test_a_turn_without_deltas_uses_its_whole_text(self):
        out = btw.excerpt([ev(0, "user_message", text="hi"), ev(1, "agent", type="text", text="Hello there.")])
        self.assertIn("AGENT: Hello there.", out)

    def test_starts_from_the_compact_summary(self):
        events = [ev(0, "user_message", text="old ask"),
                  ev(1, "agent", type="compact", summary="Built the hero.", coveredThrough=1),
                  ev(2, "user_message", text="now the footer")]
        out = btw.excerpt(events)
        self.assertIn("Built the hero.", out)
        self.assertNotIn("old ask", out)
        self.assertIn("USER: now the footer", out)

    def test_a_long_thread_keeps_its_opening_ask_and_the_newest_turns(self):
        events = []
        for i in range(60):
            events.append(ev(2 * i, "user_message", text="ask %d %s" % (i, "x" * 1400)))
            events.append(ev(2 * i + 1, "agent", type="text_delta", delta="reply %d %s" % (i, "y" * 2900)))
        out = btw.excerpt(events)
        self.assertLessEqual(len(out), btw.BUDGET + 200)
        self.assertTrue(out.startswith("USER: ask 0 "))
        self.assertIn("[... earlier messages left out ...]", out)
        self.assertIn("reply 59 ", out)
        self.assertNotIn("ask 30 ", out)

    def test_prompt_says_whether_the_agent_is_mid_turn(self):
        self.assertIn("WORKING ON THE LATEST MESSAGE", btw.prompt(THREAD, "what changed?", working=True))
        p = btw.prompt(THREAD, "what changed?", working=False, title="Pricing")
        self.assertIn("IDLE", p)
        self.assertIn("THREAD: Pricing", p)
        self.assertTrue(p.rstrip().endswith("what changed?"))


def fake_state(working=False, runtime="codex"):
    state = SimpleNamespace(run_id="abc123", title="Pricing", agent_id=runtime,
                            lock=threading.Lock(), events=list(THREAD), turn_done=not working,
                            proc=SimpleNamespace(poll=lambda: None) if working else None)
    state.appended = []
    state.append = lambda kind, data: state.appended.append((kind, data))
    return state


# What Gemini CLI 0.64 printed on 2026-10-28 for an overloaded model: the
# API's error body, escaped inside the CLI's own error.
GEMINI_503 = ('{"error":{"message":"{\\n  \\"error\\": {\\n    \\"code\\": 503,\\n    '
              '\\"message\\": \\"This model is currently experiencing high demand. Spikes in demand '
              'are usually temporary. Please try again later.\\",\\n    \\"status\\": '
              '\\"UNAVAILABLE\\"\\n  }\\n}\\n","code":503,"status":"Service Unavailable"}}')


class FailureTests(unittest.TestCase):
    def test_googles_words_come_out_of_the_wrapped_error(self):
        self.assertEqual(serve._gemini_api_reason(GEMINI_503),
                         "503: This model is currently experiencing high demand. Spikes in demand are "
                         "usually temporary. Please try again later.")
        self.assertIsNone(serve._gemini_api_reason("    at async Turn.run (chunk.js:1:2)"))

    def test_an_overloaded_model_says_what_to_do(self):
        out = btw.failure_text("gemini", "flash", serve._gemini_api_reason(GEMINI_503))
        self.assertTrue(out.startswith("Gemini's flash model is overloaded right now (503: This model"))
        self.assertIn("pick another Gemini model for the economy preset in Settings", out)
        self.assertNotIn(".).", out)

    def test_a_spent_quota_says_so(self):
        # what Google said live on 2026-10-29
        out = btw.failure_text("gemini", "flash", "[API Error: You have exhausted your daily quota on this "
                               "model.] Please wait and try again later.")
        self.assertTrue(out.startswith("Gemini's flash model is over its quota or rate limit ([API Error: "
                                       "You have exhausted your daily quota"))
        self.assertIn("Wait for it to reset, or pick another Gemini model", out)
        self.assertNotIn("few minutes", out)

    def test_no_reply_names_the_model_and_the_way_out(self):
        self.assertEqual(btw.failure_text("gemini", "flash", "no reply in 60 seconds"),
                         "Gemini's flash model sent no reply in 60 seconds. Try again in a few minutes, or "
                         "pick another Gemini model for the economy preset in Settings, under Models and "
                         "economy presets.")

    def test_any_other_failure_is_passed_through(self):
        self.assertEqual(btw.failure_text("codex", "gpt-5.6-luna", "codex exited 1"),
                         "Could not answer: codex exited 1")

    def test_the_retry_log_counts_failures_and_keeps_googles_words(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        log = os.path.join(root, "gemini.log")
        self.assertEqual(serve._gemini_failed_attempts(log), (0, None))   # no file yet
        with open(log, "w") as f:
            f.write("[t] [LOG] startup\n")
            for n in (1, 2):
                f.write("[t] [WARN] Attempt %d failed with status 503. Retrying with backoff... "
                        "_ApiError: %s\n" % (n, GEMINI_503))
        failed, reason = serve._gemini_failed_attempts(log)
        self.assertEqual(failed, 2)
        self.assertTrue(reason.startswith("503: This model is currently experiencing high demand"))

    def test_gemini_helper_gives_up_once_the_log_shows_enough_failures(self):
        seen = {}

        def run(args, **kw):
            seen["watch"] = kw.get("watch")
            seen["log"] = kw["env"].get("GEMINI_DEBUG_LOG_FILE")
            if kw.get("watch"):
                with open(seen["log"], "w") as f:
                    for n in (1, 2):
                        f.write("[WARN] Attempt %d failed with status 503. %s\n" % (n, GEMINI_503))
                raise serve.helper_jobs.GaveUp(kw["watch"]())
            return SimpleNamespace(returncode=0, stderr="", stdout=(
                '{"type":"message","role":"assistant","content":"OK.","delta":true}\n'
                '{"type":"result","status":"success"}\n'))
        with patch.object(serve, "detect_agent_bin", lambda name: "/bin/gemini"), \
             patch.object(serve.helper_jobs, "run", run):
            with self.assertRaises(RuntimeError) as ctx:
                serve._gemini_text_complete("s", "p", model="flash", give_up_after=2)
            self.assertTrue(str(ctx.exception).startswith("503: This model is currently experiencing high demand"))
            self.assertTrue(seen["log"].endswith(".woven-gemini-debug.log"))
            self.assertEqual(serve._gemini_text_complete("s", "p", model="flash"), "OK.")
            self.assertIsNone(seen["watch"])          # other helpers wait as before

    def test_run_stops_a_process_when_its_watch_says_so(self):
        import time as _time
        calls = []

        def watch():
            calls.append(1)
            return "stop now" if len(calls) >= 2 else None
        t = _time.monotonic()
        with self.assertRaises(serve.helper_jobs.GaveUp) as ctx:
            serve.helper_jobs.run([sys.executable, "-c", "import time; time.sleep(30)"],
                                  timeout=20, watch=watch)
        self.assertEqual(str(ctx.exception), "stop now")
        self.assertLess(_time.monotonic() - t, 5)

    def test_a_failed_gemini_turn_raises_googles_reason(self):
        out = ('{"type":"result","status":"error","error":{"type":"Error","message":%s}}\n'
               % json.dumps(GEMINI_503))
        with patch.object(serve, "detect_agent_bin", lambda name: "/bin/gemini"), \
             patch.object(serve.helper_jobs, "run",
                          lambda args, **kw: SimpleNamespace(returncode=0, stderr="", stdout=out)):
            with self.assertRaises(RuntimeError) as ctx:
                serve._gemini_text_complete("s", "p", model="flash", give_up_after=2)
        self.assertTrue(str(ctx.exception).startswith("503: This model is currently experiencing high demand"))


class RouteTests(unittest.TestCase):
    def call(self, state, question="what did it just add?", answer="A pricing table."):
        got, calls = {}, []
        fake = SimpleNamespace(
            _read_json_body=lambda **kw: {"question": question},
            _reply=lambda code, body: got.update(body, _code=code))

        def complete(system, prompt, **kw):
            calls.append((system, prompt, kw))
            if isinstance(answer, Exception):
                raise answer
            return answer
        with patch.dict(serve.RUNS, {"abc123": state}, clear=True), \
             patch.object(serve, "_assistant_agent_complete", complete), \
             patch.object(serve, "_compact_config", lambda: {}):
            serve.H._run_btw(fake, "abc123", {"project": ["sample"]})
        return got, calls

    def test_answers_on_the_threads_runtime_fast_model_and_leaves_the_thread_alone(self):
        state = fake_state(working=True)
        got, calls = self.call(state)
        self.assertEqual((got["_code"], got["answer"], got["runtime"]), (200, "A pricing table.", "codex"))
        system, prompt, kw = calls[0]
        self.assertEqual(system, btw.SYSTEM)
        self.assertEqual((kw["tools"], kw["runtime"]), ("none", "codex"))
        self.assertEqual(kw["execution_profile"]["model"], kw["model"])
        self.assertIn("WORKING ON THE LATEST MESSAGE", prompt)
        self.assertIn("what did it just add?", prompt)
        self.assertEqual(state.appended, [])            # nothing enters the thread
        self.assertEqual(len(state.events), len(THREAD))

    def test_every_runtime_routes_to_its_own_cli(self):
        for runtime in ("claude", "codex", "opencode", "gemini"):
            got, calls = self.call(fake_state(runtime=runtime))
            self.assertEqual((got["_code"], calls[0][2]["runtime"]), (200, runtime), runtime)

    def test_a_timeout_says_which_model_sent_nothing(self):
        import subprocess as _sp
        got, calls = self.call(fake_state(runtime="gemini"), answer=_sp.TimeoutExpired(["gemini"], btw.TIMEOUT))
        self.assertEqual(got["_code"], 504)
        self.assertEqual(calls[0][2]["timeout"], btw.TIMEOUT)
        self.assertTrue(got["error"].startswith("Gemini's flash model sent no reply in 60 seconds."))

    def test_an_empty_question_is_refused(self):
        got, calls = self.call(fake_state(), question="  ")
        self.assertEqual((got["_code"], calls), (400, []))

    def test_a_failed_call_is_an_error_not_an_answer(self):
        got, calls = self.call(fake_state(), answer=RuntimeError("codex exited 1"))
        self.assertEqual(got["_code"], 502)
        self.assertEqual(got["error"], "Could not answer: codex exited 1")
        self.assertEqual(calls[0][2]["give_up_after"], btw.GIVE_UP_AFTER)
        got, _ = self.call(fake_state(runtime="gemini"),
                           answer=RuntimeError(serve._gemini_api_reason(GEMINI_503)))
        self.assertTrue(got["error"].startswith("Gemini's flash model is overloaded right now"))
        got, _ = self.call(fake_state(), answer="   ")
        self.assertEqual(got["_code"], 502)

    def test_an_unknown_thread_is_a_404(self):
        got = {}
        fake = SimpleNamespace(_read_json_body=lambda **kw: {"question": "q"},
                               _reply=lambda code, body: got.update(body, _code=code))
        with patch.dict(serve.RUNS, {}, clear=True), \
             patch.object(serve, "_rehydrate_run_from_jsonl", lambda rid, root: None), \
             patch.object(serve, "_rehydrate_system_run", lambda rid: None), \
             patch.object(serve, "resolve_project_root", lambda qs: "/fixture"):
            serve.H._run_btw(fake, "abc123", {})
        self.assertEqual(got["_code"], 404)


if __name__ == "__main__":
    unittest.main()

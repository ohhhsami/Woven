"""Side chats on a chat thread (editor/side_chat.py).

A side chat is talk ABOUT a thread: the daemon answers each message from the
thread's event log plus the side chat so far, with one tool-less call on the
thread runtime's FAST model, so it works the same on every CLI and never
touches the thread: nothing is appended, nothing reaches the agent, a running
turn goes on, and side chats live in their own gitignored file.

Run: python3 -m unittest discover -s editor/tests -p test_side_chat.py -v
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
import side_chat as btw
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


def fake_state(working=False, runtime="codex", root="/fixture/sample"):
    state = SimpleNamespace(run_id="abc123", title="Pricing", agent_id=runtime, project_root=root,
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
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.calls = []
        self.answer = "A pricing table."

    def post(self, state, body, run_id="abc123"):
        got = {}
        fake = SimpleNamespace(_read_json_body=lambda **kw: body,
                               _reply=lambda code, payload: got.update(payload, _code=code))
        fake._run_side_root = lambda rid, qs: serve.H._run_side_root(fake, rid, qs)

        def complete(system, prompt, **kw):
            self.calls.append((system, prompt, kw))
            if isinstance(self.answer, BaseException):
                raise self.answer
            return self.answer
        runs = {run_id: state} if state is not None else {}
        with patch.dict(serve.RUNS, runs, clear=True), \
             patch.object(serve, "_assistant_agent_complete", complete), \
             patch.object(serve, "_compact_config", lambda: {}), \
             patch.object(serve, "resolve_project_root", lambda qs: self.root), \
             patch.object(serve._gitops, "ensure_gitignore", lambda root, lines: None):
            serve.H._run_side_post(fake, run_id, {"project": ["sample"]})
        return got

    def ask(self, state, question="what did it just add?", chat_id=None):
        return self.post(state, {"op": "ask", "question": question, "chatId": chat_id})

    def test_a_first_message_opens_a_named_side_chat_and_leaves_the_thread_alone(self):
        state = fake_state(working=True, root=self.root)
        got = self.ask(state)
        self.assertEqual(got["_code"], 200)
        chat = got["chat"]
        self.assertEqual(chat["name"], "what did it just add?")
        self.assertEqual([(m["role"], m["text"]) for m in chat["messages"]],
                         [("user", "what did it just add?"), ("agent", "A pricing table.")])
        system, prompt, kw = self.calls[0]
        self.assertEqual(system, btw.SYSTEM)
        self.assertEqual((kw["tools"], kw["runtime"], kw["timeout"], kw["give_up_after"]),
                         ("none", "codex", btw.TIMEOUT, btw.GIVE_UP_AFTER))
        self.assertEqual(kw["execution_profile"]["model"], kw["model"])
        self.assertIn("WORKING ON THE LATEST MESSAGE", prompt)
        self.assertNotIn("THIS SIDE CHAT SO FAR", prompt)
        self.assertEqual(state.appended, [])                  # nothing enters the thread
        self.assertEqual(len(state.events), len(THREAD))
        with open(os.path.join(self.root, "editor", "side-chats.json")) as f:
            self.assertEqual(list(json.load(f)), ["abc123"])  # its own file
        self.assertIn("editor/side-chats.json", serve._GITIGNORE_LOCAL)

    def test_a_follow_up_carries_the_side_chat_so_far(self):
        state = fake_state(root=self.root)
        first = self.ask(state)["chat"]
        self.answer = "Under the hero."
        got = self.ask(state, "where is it?", chat_id=first["id"])
        self.assertEqual(len(got["chat"]["messages"]), 4)
        prompt = self.calls[1][1]
        self.assertIn("THIS SIDE CHAT SO FAR:\n<<<\nUSER: what did it just add?\n\nYOU: A pricing table.\n>>>", prompt)
        self.assertTrue(prompt.rstrip().endswith("THE USER'S NEW MESSAGE:\nwhere is it?"))

    def test_every_runtime_routes_to_its_own_cli(self):
        for runtime in ("claude", "codex", "opencode", "gemini"):
            self.calls = []
            got = self.ask(fake_state(runtime=runtime, root=self.root))
            self.assertEqual((got["_code"], self.calls[0][2]["runtime"]), (200, runtime), runtime)

    def test_a_failed_call_is_kept_as_a_failed_reply(self):
        self.answer = RuntimeError("codex exited 1")
        last = self.ask(fake_state(root=self.root))["chat"]["messages"][-1]
        self.assertEqual((last["role"], last["error"], last["text"]), ("agent", True, "Could not answer: codex exited 1"))
        self.answer = RuntimeError(serve._gemini_api_reason(GEMINI_503))
        last = self.ask(fake_state(runtime="gemini", root=self.root))["chat"]["messages"][-1]
        self.assertTrue(last["text"].startswith("Gemini's flash model is overloaded right now"))
        import subprocess as _sp
        self.answer = _sp.TimeoutExpired(["gemini"], btw.TIMEOUT)
        last = self.ask(fake_state(runtime="gemini", root=self.root))["chat"]["messages"][-1]
        self.assertTrue(last["text"].startswith("Gemini's flash model sent no reply in 60 seconds."))
        # a failed reply is not fed back as history
        self.assertNotIn("Could not answer", btw.prompt([], "q", history=btw.chats(self.root, "abc123")[0]["messages"]))

    def test_create_makes_a_named_empty_side_chat_without_asking(self):
        state = fake_state(root=self.root)
        got = self.post(state, {"op": "create", "question": "what did it just change on the pricing page and why"})
        self.assertEqual(got["_code"], 200)
        self.assertEqual((got["chat"]["name"], got["chat"]["messages"]),
                         ("what did it just change on the...", []))
        self.assertEqual(self.calls, [])                       # no model call
        followed = self.ask(state, "and why?", chat_id=got["chat"]["id"])
        self.assertEqual([m["role"] for m in followed["chat"]["messages"]], ["user", "agent"])
        self.assertEqual(len(btw.chats(self.root, "abc123")), 1)

    def test_a_message_with_pictures_shows_them_to_the_model(self):
        os.makedirs(os.path.join(self.root, "attachments"))
        shot = os.path.join(self.root, "attachments", "1-shot.png")
        with open(shot, "wb") as f:
            f.write(b"\x89PNG")
        state = fake_state(runtime="gemini", root=self.root)
        packed = ("User attached 1 image for vision:\n  \u2022 attachments/1-shot.png\n"
                  "Use the Read tool on the path(s) above to inspect them before responding.\n\nwhat is this?")
        seen = []

        def multimodal(profile, system, blocks, timeout=300, give_up_after=None):
            seen.append((profile, system, blocks, timeout, give_up_after))
            return "A pricing table."
        with patch.object(serve, "_multimodal_complete", multimodal):
            got = self.post(state, {"op": "ask", "question": "what is this?", "send": packed,
                                    "images": ["attachments/1-shot.png", "../secret.png", "/etc/passwd"]})
        self.assertEqual(self.calls, [])                       # not the text-only call
        profile, system, blocks, timeout, give_up = seen[0]
        self.assertEqual((profile["runtime"], system, timeout, give_up),
                         ("gemini", btw.SYSTEM, btw.TIMEOUT, btw.GIVE_UP_AFTER))
        self.assertEqual(blocks[1:], [{"type": "image", "path": os.path.realpath(shot)}])
        self.assertIn("what is this?", blocks[0]["text"])
        self.assertIn("User attached 1 image", blocks[0]["text"])
        chat = got["chat"]
        self.assertEqual(chat["name"], "what is this?")         # the typed words name it
        self.assertEqual(chat["messages"][0]["text"], packed)   # the whole message is kept
        self.assertEqual(chat["messages"][1]["text"], "A pricing table.")

    def test_a_message_without_typed_words_still_goes(self):
        got = self.post(fake_state(root=self.root), {"op": "ask", "question": "",
                                                     "send": "User uploaded 1 project file: brief.pdf"})
        self.assertEqual(got["_code"], 200)
        self.assertIn("brief.pdf", self.calls[0][1])

    def test_rename_delete_and_list(self):
        state = fake_state(root=self.root)
        chat = self.ask(state)["chat"]
        got = self.post(state, {"op": "rename", "chatId": chat["id"], "name": "  Pricing   questions "})
        self.assertEqual(got["chat"]["name"], "Pricing questions")
        listed = {}
        fake = SimpleNamespace(_reply=lambda code, payload: listed.update(payload, _code=code))
        fake._run_side_root = lambda rid, qs: serve.H._run_side_root(fake, rid, qs)
        with patch.dict(serve.RUNS, {"abc123": state}, clear=True), patch.object(serve, "resolve_project_root", return_value=self.root):
            serve.H._run_side_get(fake, "abc123", {})
        self.assertEqual([c["name"] for c in listed["chats"]], ["Pricing questions"])
        self.assertEqual(self.post(state, {"op": "delete", "chatId": chat["id"]}), {"ok": True, "_code": 200})
        self.assertEqual(btw.chats(self.root, "abc123"), [])

    def test_bad_requests(self):
        state = fake_state(root=self.root)
        self.assertEqual(self.ask(state, question="  ")["_code"], 400)
        self.assertEqual(self.ask(state, chat_id="nope")["_code"], 404)
        self.assertEqual(self.post(state, {"op": "rename", "chatId": "nope", "name": "x"})["_code"], 404)
        self.assertEqual(self.post(state, {"op": "explode"})["_code"], 400)
        self.assertEqual(self.calls, [])

    def test_an_unknown_thread_is_a_404(self):
        with patch.object(serve, "_rehydrate_run_from_jsonl", lambda rid, root: None), \
             patch.object(serve, "_rehydrate_system_run", lambda rid: None):
            got = self.ask(None)
        self.assertEqual(got["_code"], 404)


class StoreTests(unittest.TestCase):
    def test_image_paths_stay_inside_the_project(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, "attachments"))
        for name in ("a.png", "b.JPG", "c.svg", "notes.txt"):
            with open(os.path.join(root, "attachments", name), "w") as f:
                f.write("x")
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside, True)
        with open(os.path.join(outside, "x.png"), "w") as f:
            f.write("x")
        os.symlink(os.path.join(outside, "x.png"), os.path.join(root, "attachments", "link.png"))
        got = btw.image_paths(root, ["attachments/a.png", "attachments/b.JPG", "attachments/a.png",
                                     "attachments/c.svg", "attachments/notes.txt", "attachments/missing.png",
                                     "../" + os.path.basename(outside) + "/x.png", os.path.join(outside, "x.png"),
                                     "attachments/link.png", 5, None])
        self.assertEqual(got, [os.path.realpath(os.path.join(root, "attachments", n)) for n in ("a.png", "b.JPG")])
        self.assertEqual(btw.image_paths(root, "attachments/a.png"), [])
        many = ["attachments/a.png"] * 3 + ["attachments/b.JPG"]
        self.assertLessEqual(len(btw.image_paths(root, many)), btw.MAX_IMAGES)

    def test_names_cut_at_a_word(self):
        self.assertEqual(btw.default_name("what did it just change on the pricing page and why"),
                         "what did it just change on the...")
        self.assertLessEqual(len(btw.default_name("x" * 90)), btw.NAME_CHARS)
        self.assertEqual(btw.default_name("  short   q "), "short q")
        self.assertEqual(btw.default_name(""), "Side chat")

    def test_old_chats_and_messages_roll_off(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        ids = [btw.create(root, "r", "c%d" % i)["id"] for i in range(btw.MAX_CHATS + 2)]
        self.assertEqual([c["id"] for c in btw.chats(root, "r")], ids[2:])
        for i in range(btw.MAX_MESSAGES + 3):
            btw.append(root, "r", ids[-1], {"role": "user", "text": str(i)})
        msgs = btw.find(root, "r", ids[-1])["messages"]
        self.assertEqual((len(msgs), msgs[0]["text"]), (btw.MAX_MESSAGES, "3"))


if __name__ == "__main__":
    unittest.main()

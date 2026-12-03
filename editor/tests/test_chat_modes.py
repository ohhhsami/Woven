"""Per-message chat modes: Normal / Plan / Triage, switchable inside one thread.

The mode rides on each user message instead of the system prompt, so the user
can triage a request, plan it and build it in ONE thread. The agent receives
the mode's rules folded into the message; the thread echoes the user's own
words, stamped with the mode, and that stamp is the thread's current mode.

Run: python3 -m unittest discover -s editor/tests -p test_chat_modes.py -v
"""
import io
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
import plan_split
import serve
from kinds import capabilities as caps

DASHES = ("—", "–")


def fake_state(guards=None, modes=()):
    state = SimpleNamespace(run_id="r1", lock=threading.Lock(), reply_lock=threading.RLock(), events=[],
                            guards=guards or {"visual": True, "dsGuard": True, "reqQa": False, "plan": False},
                            done=False, stop_reason=None, turn_done=True, msg_queue=[])
    def append(kind, data):
        state.events.append({"seq": len(state.events), "type": kind, "data": data})
    state.append = append
    for m in modes:
        append("user_message", {"text": "earlier", "mode": m} if m else {"text": "earlier"})
    return state


class ModeTextTests(unittest.TestCase):
    def test_triage_folds_its_rules_in_ahead_of_the_users_words(self):
        out = caps.chat_mode_message("triage", "normal", "Remove the due date")
        self.assertIn("TRIAGE - report only", out)
        self.assertTrue(out.endswith("===== THE USER'S MESSAGE =====\nRemove the due date"))
        for must in ("[Overridden - ignore]", "[Stale - ignore]", "[In effect]", "__chat_search",
                     "git log", "not technical", "ONE complete sentence", "BEFORE and AFTER",
                     "You change NOTHING", "Needs your call"):
            self.assertIn(must, out)

    def test_plan_is_the_thread_stub_reframed_for_one_message(self):
        out = caps.chat_mode_message("plan", "triage", "x")
        self.assertIn('(the user picked "Plan" mode for this message)', out)
        self.assertIn("Before you BUILD anything asked for in this message,", out)
        self.assertNotIn('ON for this thread', out)
        # same rules as the spawn-time stub: everything after its header line,
        # except who runs the plan check (this thread now, a separate one then)
        # and the [app] line an Execute answer now carries
        self.assertIn("sends THIS thread a plan-check message", out)
        self.assertNotIn("SEPARATE plan-check thread", out)
        tail = caps.PLAN_MODE_STUB.split("\n", 4)[4]
        turn_over = "Your turn is over; the work happens in those threads."
        cut = tail.index(turn_over) + len(turn_over)
        self.assertIn(tail[:cut], out)
        self.assertIn("appends an `[app]` line", out)
        self.assertIn(tail[cut:tail.index("Once every split thread has finished")], out)
        self.assertIn(tail[tail.index("- On ANY OTHER REPLY"):], out)

    def test_plan_on_an_unbuilt_prototype_runs_the_prototype_pipeline_first(self):
        out = caps.chat_mode_message("plan", "normal", "build a task tracker app", unbuilt=True)
        self.assertLess(out.index("NOTHING IS BUILT YET"), out.index("PLAN FIRST"))
        for must in ("PROTOTYPE.md", "<direction-options>", "Phase A.5", "art-director-orchestrator",
                     "Phase A.7", "art-direction-contract.json", "carry on from the gate",
                     "skip this block and plan as below",       # the agent judges what is a build
                     "Nothing is written under `source/`"):
            self.assertIn(must, out)
        self.assertTrue(out.endswith("===== THE USER'S MESSAGE =====\nbuild a task tracker app"))
        self.assertNotIn("NOTHING IS BUILT YET", caps.chat_mode_message("plan", "normal", "x"))
        # only Plan changes: Normal already runs the pipeline, Triage builds nothing
        self.assertEqual(caps.chat_mode_message("normal", "normal", "go", unbuilt=True), "go")
        self.assertNotIn("NOTHING IS BUILT YET", caps.chat_mode_message("triage", "normal", "x", unbuilt=True))

    def test_normal_is_untouched_unless_it_follows_another_mode(self):
        self.assertEqual(caps.chat_mode_message("normal", "normal", "go"), "go")
        self.assertEqual(caps.chat_mode_message(None, None, "go"), "go")
        back = caps.chat_mode_message("normal", "triage", "go")
        self.assertTrue(back.startswith("[Woven mode for THIS message: NORMAL. The user switched back from Triage"))
        self.assertTrue(back.endswith("go"))

    def test_wireframes_are_html_and_mermaid_not_ascii(self):
        # 2026-10-22: the user asked for wireframes the chat draws as pictures.
        for out in (caps.chat_mode_message("plan", "normal", "x"),
                    caps.chat_mode_message("triage", "normal", "x")):
            self.assertIn(caps.WIREFRAME_RULES, out)
            self.assertNotIn("fenced `text` block", out)
            self.assertNotIn("ASCII box sketch", out)
        for must in ("```html", "fenced `mermaid` block", "<fieldset><legend>", "<ins>", "<del>", "<mark>",
                     "flowchart LR", "switch", "direction LR", "BEFORE ~~~ AFTER",
                     # Fields and actions are grouped in divs so the preview lays them out.
                     '<div style="display:flex;gap:8px">', "<div><label>", '<button type="submit">'):
            self.assertIn(must, caps.WIREFRAME_RULES)
        self.assertIn("```decisions\n| | 2 Oct, 14:10", caps.TRIAGE_MODE_MESSAGE)

    def test_timing_and_gaps_are_drawn_too(self):
        # 2026-10-28: a flow chart missed a change that breaks WHEN things
        # happen, and a Cases table only lists the forks somebody drew.
        for must in ("TIMING CHART", "```timeline\n| | Saves the task", "| AFTER | - Due date asked on save >> No reminder", "> Person enters the due date", "! No reminder",
                     "| AFTER | & Person signs up | & Person confirms the email | = One email",
                     "SCENARIO GRID", "```scenarios\n| Person \\ Moment |", "Gap: no order history"):
            self.assertIn(must, caps.WIREFRAME_RULES)
        self.assertIn("**Order and timing**", caps.TRIAGE_MODE_MESSAGE)
        self.assertIn("**Gaps**", caps.TRIAGE_MODE_MESSAGE)
        self.assertIn("Order and timing (a timing chart), Gaps (a scenario grid)", caps.TRIAGE_MODE_MESSAGE)
        plan = caps.chat_mode_message("plan", "normal", "x")
        self.assertIn("a timing chart of BEFORE and AFTER", plan)
        self.assertIn("look for gaps with a scenario grid before you write the Logic table", plan)

    def test_list_sort_order_is_assessed(self):
        # 2026-11-18: a list's order (set by hand, one rule, or some entries
        # first and then a rule) never showed, least of all a dropdown's.
        rules = caps.WIREFRAME_RULES
        for must in ("SORT ORDER table", "`List | Order now | Order after | Change`",
                     "`By hand: <the entries in their order>`", "`Rule: <the rule>`",
                     "`Mixed: <what comes first>, then <the rule for the rest>`",
                     "the options of a dropdown, a menu, the navigation",
                     "never off one example screen", "what comes first when two entries tie",
                     "`Not decided: <the list>, <the point>`", "drawn OPEN", "<small>Opened:</small>",
                     "| Country, delivery address | Rule: A to Z by name | Mixed: United Kingdom and Ireland"):
            self.assertIn(must, rules)
        plan = caps.chat_mode_message("plan", "normal", "x")
        self.assertIn("a sort order table, and the AFTER draws that list open", plan)
        self.assertIn("the place their order gives it", plan)
        self.assertIn("UI rows, sort orders, logic rows", plan)
        triage = caps.TRIAGE_MODE_MESSAGE
        self.assertIn("**Sort order** (every item that adds a list", triage)
        self.assertIn("and Sort order (a sort order table) each carry one", triage)
        self.assertIn("flip, gap or undecided sort order you raised", triage)

    def test_explanations_follow_ste100_on_every_tier(self):
        for tier in ("setup", "normal", "scoped", "leaf"):
            pre = caps.capabilities_preamble(tier=tier, jev=False)
            self.assertIn("## Explain in ASD-STE100 Simplified Technical English", pre)

    def test_no_dashes_in_any_mode_text(self):
        for text in (caps.TRIAGE_MODE_MESSAGE, caps.PLAN_MODE_MESSAGE, caps.PLAN_UNBUILT_MESSAGE,
                     caps.NORMAL_MODE_RETURN, caps._MODE_LEAD):
            for d in DASHES:
                self.assertNotIn(d, text)

    def test_unknown_mode_names_are_ignored(self):
        self.assertIsNone(caps.normalize_chat_mode("yolo"))
        self.assertEqual(caps.normalize_chat_mode(" Triage "), "triage")


class ThreadModeTests(unittest.TestCase):
    def test_latest_stamped_message_is_the_threads_mode(self):
        self.assertEqual(serve._thread_chat_mode(fake_state(modes=("triage", "plan", None))), "plan")
        self.assertEqual(serve._thread_chat_mode(fake_state()), "normal")

    def test_old_plan_thread_reads_as_plan_until_switched(self):
        legacy = fake_state(guards={"plan": True}, modes=(None,))
        self.assertEqual(serve._thread_chat_mode(legacy), "plan")
        legacy.append("user_message", {"text": "go", "mode": "normal"})
        self.assertEqual(serve._thread_chat_mode(legacy), "normal")

    def test_a_message_without_a_mode_keeps_the_threads(self):
        # a card answer, a daemon nudge: no `mode` on the body
        send, mode = serve._mode_send(fake_state(modes=("triage",)), "[decision:x] a", None)
        self.assertEqual(mode, {"mode": "triage", "modeRules": "triage"})
        self.assertIn("TRIAGE - report only", send)

    def test_annotate_asks_for_notes_on_a_building_turn_only(self):
        # The composer's Annotate option (Canvas post-update) rides each message.
        send, _ = serve._mode_send(fake_state(modes=("normal",)), "make the title bold", "normal", None, True)
        self.assertIn("<canvas-notes>", send)
        send, _ = serve._mode_send(fake_state(modes=("normal",)), "make the title bold", "normal")
        self.assertNotIn("<canvas-notes>", send)
        send, _ = serve._mode_send(fake_state(modes=("triage",)), "what would this touch", "triage", None, True)
        self.assertNotIn("<canvas-notes>", send)

    def test_annotate_from_the_open_canvas_reaches_a_send_with_no_flag(self):
        # A card answer or a plan's split thread carries no flag: the canvas
        # states the option on its /__runs poll and the send reads it.
        st = fake_state(modes=("normal",))
        st.project_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, st.project_root, True)
        serve._canvas_notes_mark(st.project_root, True)
        self.addCleanup(serve._canvas_notes_mark, st.project_root, False)
        send, _ = serve._mode_send(st, "seed one record", "normal")
        self.assertIn("<canvas-notes>", send)
        send, _ = serve._mode_send(st, "what would this touch", "triage")
        self.assertNotIn("<canvas-notes>", send)
        serve._canvas_notes_mark(st.project_root, False)
        send, _ = serve._mode_send(st, "seed one record", "normal")
        self.assertNotIn("<canvas-notes>", send)

    def test_flow_asks_for_the_ways_between_screens(self):
        # Flow rides the same field as Annotate, as a list of parts.
        send, _ = serve._mode_send(fake_state(modes=("normal",)), "add a confirm step", "normal", None, "flow")
        self.assertIn("<canvas-flow>", send)
        self.assertNotIn("<canvas-notes>", send)
        send, _ = serve._mode_send(fake_state(modes=("normal",)), "add a confirm step", "normal", None, "flow,notes")
        self.assertIn("<canvas-flow>", send)
        self.assertIn("<canvas-notes>", send)
        send, _ = serve._mode_send(fake_state(modes=("triage",)), "what would this touch", "triage", None, "flow")
        self.assertNotIn("<canvas-flow>", send)
        # From the canvas poll, with no flag on the message.
        st = fake_state(modes=("normal",))
        st.project_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, st.project_root, True)
        serve._canvas_notes_mark(st.project_root, "flow")
        self.addCleanup(serve._canvas_notes_mark, st.project_root, "0")
        send, _ = serve._mode_send(st, "seed one record", "normal")
        self.assertIn("<canvas-flow>", send)
        self.assertNotIn("<canvas-notes>", send)
        serve._canvas_notes_mark(st.project_root, "0")
        send, _ = serve._mode_send(st, "seed one record", "normal")
        self.assertNotIn("<canvas-flow>", send)

    def test_switching_mid_thread(self):
        st = fake_state(modes=("triage",))
        send, mode = serve._mode_send(st, "now build it", "normal")
        self.assertEqual(mode, {"mode": "normal"})
        self.assertIn("switched back from Triage", send)


class UnbuiltTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "source", "proto"))

    def page(self, rel):
        path = os.path.join(self.root, "source", rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("<html></html>")

    def test_a_prototype_is_unbuilt_until_it_has_a_page(self):
        u = lambda slug="proto": serve._prototype_unbuilt(self.root, slug)
        self.assertTrue(u())
        self.page("proto/.draft-index.html")          # drafts and clones are not pages
        self.page("proto/assets/notes.md")
        self.assertTrue(u())
        self.page("proto/screens/home.html")          # one folder down counts
        self.assertFalse(u())
        self.assertFalse(serve._prototype_unbuilt(None, "proto"))

    def test_a_slug_without_a_folder_reads_the_whole_project(self):
        self.assertTrue(serve._prototype_unbuilt(self.root, "main"))
        self.page("other/index.html")
        self.assertFalse(serve._prototype_unbuilt(self.root, "main"))
        self.assertTrue(serve._prototype_unbuilt(self.root, "proto"))   # its own folder wins

    def test_plan_messages_carry_the_pipeline_block_while_unbuilt(self):
        st = fake_state(modes=("normal",))
        st.project_root, st.prototype = self.root, "proto"
        send, _ = serve._mode_send(st, "build a task tracker app", "plan")
        self.assertIn("NOTHING IS BUILT YET", send)
        st.append("user_message", {"text": "build a task tracker app", "mode": "plan"})
        send, _ = serve._mode_send(st, "[decision:direction] 2", None)   # a card answer
        self.assertIn("NOTHING IS BUILT YET", send)
        self.page("proto/index.html")
        send, _ = serve._mode_send(st, "add a settings screen", "plan")
        self.assertNotIn("NOTHING IS BUILT YET", send)
        self.assertIn("PLAN FIRST", send)


class DeliveryTests(unittest.TestCase):
    def test_user_message_sends_the_rules_and_echoes_the_words(self):
        st = fake_state(modes=("normal",))
        sink = io.BytesIO()
        st.proc = SimpleNamespace(stdin=sink)
        got = {}
        fake = SimpleNamespace(_read_json_body=lambda max_bytes=0: {"text": "Drop the due date", "mode": "triage"},
                               _reply=lambda code, body: got.update(code=code, **body))
        st.is_live = True
        with patch.dict(serve.RUNS, {"r1": st}, clear=True):
            serve.H._run_user_message(fake, "r1")
        self.assertEqual(got["code"], 200)
        frame = json.loads(sink.getvalue().decode("utf-8"))
        sent = frame["message"]["content"][0]["text"]
        self.assertIn("TRIAGE - report only", sent)
        self.assertTrue(sent.endswith("Drop the due date"))
        self.assertEqual(st.events[-1]["data"], {"text": "Drop the due date", "mode": "triage", "modeRules": "triage"})

    def test_enqueue_keeps_the_mode_it_was_typed_in(self):
        st = fake_state()
        st.msg_queue = []
        got = {}
        fake = SimpleNamespace(_read_json_body=lambda max_bytes=0: {"text": "later", "mode": "plan"},
                               _reply=lambda code, body: got.update(body),
                               _run_queue_state=lambda rid: st)
        with patch.object(serve, "_queue_persist", lambda s: None), \
             patch.object(serve, "_queue_drain_maybe", lambda s, mode="stdin": None):
            serve.H._run_enqueue(fake, "r1")
        self.assertEqual(got["entry"]["mode"], "plan")


class RoleTests(unittest.TestCase):
    def test_role_follows_the_latest_mode(self):
        self.assertEqual(plan_split.thread_role({"plan": False}, None, None, "triage"), {"role": "triage"})
        self.assertEqual(plan_split.thread_role({"plan": True}, None, None, "normal"), None)
        self.assertEqual(plan_split.thread_role({"plan": True}, None, None), {"role": "plan"})

    def test_runs_list_role_is_read_off_the_latest_message(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, "editor"))
        base = {"runId": "t1", "branch": "main", "agentId": "claude", "kind": "freeform",
                "title": "triage me", "startedAt": 1000.0}
        lines = [dict(base, seq=0, type="status", ts=1000.0, data={"label": "spawned", "guards": {"plan": False}}),
                 dict(base, seq=1, type="user_message", ts=1001.0, data={"text": "a", "mode": "triage"})]
        with open(os.path.join(root, "editor", "chat.jsonl"), "w") as f:
            f.write("\n".join(json.dumps(l) for l in lines) + "\n")
        got = {}
        fake = SimpleNamespace(_reply=lambda code, body: got.update(body))
        with patch.object(serve, "resolve_project_root", lambda qs: root), \
             patch.dict(serve.RUNS, {}, clear=True):
            serve.H._runs_list(fake, {"project": ["p"]})
        row = next(r for r in got["runs"] if r["runId"] == "t1")
        self.assertEqual(row["planRole"], {"role": "triage"})
        self.assertNotIn("_roleSpawn", row)


if __name__ == "__main__":
    unittest.main()

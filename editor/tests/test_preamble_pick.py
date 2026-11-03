"""The preamble checklist (kinds/preamble_checklist.py) and the pick it
drives (preamble_pick.py, the serve.py spawn / resume / per-message seams).

The first class is the REPO RULE: every `## ` section and every App
capabilities block of the built preamble has a checklist row, every row
still matches something, and every question is one the judges accept. A
change to the preamble that adds a section without its row fails here.

Run: python3 -m unittest discover -s editor/tests -p test_preamble_pick.py -v
"""
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
sys.path.insert(0, str(EDITOR / "tools" / "ds"))
import build_ds
from kinds import capabilities as caps
from kinds import preamble_checklist as checklist
import preamble_pick
import typed_judge

TIERS = ("setup", "normal", "scoped", "leaf")
GUARDS = ({}, {"visual": False, "dsGuard": False}, {"reqQa": True, "impactQa": True, "plan": True})
JEV = (False, {"text": "TypeSafe Jev", "image": "Cloudflare Clef"})


def _projects(tmp):
    """An empty project, one bound to a document DS (the default one) and
    one bound to a component DS (the ds tools fixture)."""
    empty = Path(tmp) / "empty"
    empty.mkdir()
    doc = Path(tmp) / "doc"
    shutil.copytree(EDITOR / "default-design-system", doc / "design-systems" / "default")
    comp = Path(tmp) / "comp"
    shutil.copytree(EDITOR / "tools" / "ds" / "fixtures" / "mini-project", comp,
                    ignore=shutil.ignore_patterns("build"))
    # build/ is generated and gitignored: build it here, as a release copy has none.
    build_ds.build(str(comp / "design-systems" / "mini"))
    return {"empty": str(empty), "doc": str(doc), "comp": str(comp)}


class ChecklistCoversThePreamble(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.roots = _projects(cls.tmp)
        cls.built = {}
        for name, root in cls.roots.items():
            for tier in TIERS:
                for i, g in enumerate(GUARDS):
                    for j, jev in enumerate(JEV):
                        cls.built[(name, tier, i, j)] = caps.capabilities_preamble(root, tier=tier, guards=g, jev=jev)
        routing = caps.orchestrator_routing_text(cls.roots["empty"])
        cls.tier_owned = {ln for ln in routing.split("\n") if ln.startswith("## ")} | {caps._END_OF_WORK_HEADER}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def _units(self):
        for key, text in self.built.items():
            for u in preamble_pick.units(text):
                yield key, text, u

    def test_every_section_and_block_has_a_row(self):
        missing = set()
        for key, text, u in self._units():
            if u["kind"] == "component":
                continue
            if u["kind"] == "section" and any(text[u["start"]:].startswith(h) for h in self.tier_owned):
                continue
            if u["ask"] is None:
                missing.add("%s: %s" % (u["kind"], u["name"]))
        self.assertEqual(sorted(missing), [], "add a row to editor/kinds/preamble_checklist.py "
                                              "(ALWAYS or a question id) for each of these")

    def test_every_row_still_matches_something(self):
        headers, titles = set(), set()
        for key, text, u in self._units():
            if u["kind"] == "section":
                headers.add(text[u["start"]:u["end"]].split("\n", 1)[0])
            elif u["kind"] == "block":
                titles.add(u["name"])
        stale = [k for k in checklist.SECTIONS if k != preamble_pick.INDEX_HEADER
                 and not any(h.startswith(k) for h in headers)]
        stale += [k for k in checklist.BLOCKS if not any((t + ".").startswith(k) or t.startswith(k.rstrip(":.")) for t in titles)]
        self.assertEqual(stale, [], "these checklist rows match no part of the preamble any more")

    def test_rows_name_real_questions_and_every_question_is_used(self):
        rows = list(checklist.SECTIONS.values()) + list(checklist.BLOCKS.values())
        for ask in rows:
            self.assertTrue(ask == checklist.ALWAYS or ask in checklist.QUESTIONS, ask)
        self.assertEqual(set(checklist.QUESTIONS) - set(rows), set())

    def test_hard_rules_and_roles_are_never_asked(self):
        for prefix in ("## Never use em dashes", "## Product voice", "## Verify your visual work",
                       "## You are the NORMAL", "## You are the SCOPED", "## You are a LEAF",
                       "## Style cues are non-negotiable"):
            rows = [v for k, v in checklist.SECTIONS.items() if k.startswith(prefix)]
            self.assertEqual(rows, [checklist.ALWAYS], prefix)

    def test_an_asked_section_holds_no_subsection(self):
        # Cutting a section cuts to the next `## `: a `### ` block appended
        # after it would go with it.
        for key, text, u in self._units():
            if u["kind"] == "section" and u["ask"] not in (None, checklist.ALWAYS):
                body = text[u["start"]:u["end"]]
                self.assertNotRegex(body, r"\n### ", u["name"])

    def test_both_design_system_formats_split_into_components(self):
        doc = [u for u in preamble_pick.units(self.built[("doc", "normal", 0, 0)]) if u["kind"] == "component"]
        comp = [u for u in preamble_pick.units(self.built[("comp", "normal", 0, 0)]) if u["kind"] == "component"]
        self.assertGreater(len(doc), 20)
        self.assertIn("Button", [u["name"] for u in doc])
        self.assertTrue(comp and all(u["name"].startswith("ds-") for u in comp))
        for u in doc + comp:
            self.assertRegex(u["name"], r"^[A-Za-z]")
            self.assertTrue(u["entry"])

    def test_every_question_fits_every_judge(self):
        for (name, tier, i, j), text in self.built.items():
            if (i, j) != (0, 0):
                continue
            qs = preamble_pick.questions(preamble_pick.units(text))
            ids = list(qs)
            for row in typed_judge.providers():
                for n in range(0, len(ids), preamble_pick.CHUNK):
                    typed_judge.validate_questions({q: qs[q] for q in ids[n:n + preamble_pick.CHUNK]}, row)


def _judge(value=0.0, calls=None, fail=()):
    """A fake judge answering every question with `value` (a callable gets
    the question id). Chunks whose first id is in `fail` raise."""
    def judge(state, questions):
        if calls is not None:
            calls.append((state, list(questions)))
        if next(iter(questions)) in fail:
            raise typed_judge.JudgeError("boom")
        return {"answers": {q: {"noul": value(q) if callable(value) else value} for q in questions},
                "provider": "clef"}
    return judge


class PickAndApply(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.root = _projects(cls.tmp)["doc"]
        cls.full = caps.capabilities_preamble(cls.root, tier="normal")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_no_pick_is_byte_identical(self):
        self.assertEqual(caps.capabilities_preamble(self.root, tier="normal", pick=None), self.full)
        self.assertEqual(caps.capabilities_preamble(self.root, tier="normal", pick={"skip": []}), self.full)
        self.assertEqual(caps.capabilities_preamble(self.root, tier="normal", pick={"skip": ["gone"]}), self.full)
        self.assertEqual(caps.capabilities_preamble(self.root, tier="normal"),
                         caps._capabilities_preamble_full(self.root, tier="normal"))

    def test_no_judge_or_a_failing_judge_picks_nothing(self):
        self.assertIsNone(preamble_pick.judge_units(self.full, "x", None))
        def broken(state, questions):
            raise typed_judge.JudgeUnavailable("no key")
        self.assertIsNone(preamble_pick.judge_units(self.full, "x", broken))
        self.assertIsNone(preamble_pick.judge_units(self.full, "x", lambda s, q: {"nope": 1}))

    def test_only_a_confident_no_leaves_a_part_out(self):
        self.assertEqual(preamble_pick.judge_units(self.full, "x", _judge(0.4))["skip"], [])
        self.assertEqual(preamble_pick.judge_units(self.full, "x", _judge(0.9))["skip"], [])
        r = preamble_pick.judge_units(self.full, "x", _judge(0.05))
        self.assertTrue(r["skip"])
        self.assertEqual(r["judge"], "clef")

    def test_a_failed_chunk_keeps_its_parts(self):
        calls = []
        first = list(preamble_pick.questions(preamble_pick.units(self.full)))[0]
        r = preamble_pick.judge_units(self.full, "x", _judge(0.0, calls, fail={first}))
        self.assertGreater(len(calls), 1)
        self.assertTrue(all(len(q) <= preamble_pick.CHUNK for _s, q in calls))
        failed = set(calls[0][1])
        for u in preamble_pick.units(self.full):
            if preamble_pick._qid(u) in failed:
                self.assertNotIn(u["id"], r["skip"])

    def test_a_cut_keeps_every_always_part_and_names_what_it_left_out(self):
        r = preamble_pick.judge_units(self.full, "x", _judge(0.0))
        cut = caps.capabilities_preamble(self.root, tier="normal", pick=r)
        self.assertLess(len(cut), len(self.full) * 0.8)
        for key, ask in checklist.SECTIONS.items():
            if ask == checklist.ALWAYS and key in self.full:
                self.assertIn(key, cut)
        self.assertIn("WORKSPACE MODE - every daemon URL needs", cut)
        self.assertNotIn("## Local font library", cut)
        self.assertNotIn("**Animated sprite sheets", cut)
        self.assertIn(preamble_pick.INDEX_HEADER, cut)
        self.assertIn("`local-font-library`", cut)
        self.assertIn("section=part&id=<id>&run=$TH_RUN_ID", cut)
        # Components leave the catalog but stay named, with where to find them.
        self.assertNotRegex(cut, r"\nButton +\.btn")
        self.assertRegex(cut, r"Design-system components not loaded .*Button")
        self.assertIn("design-systems/default/DESIGN.md", cut)
        # The DS frame and its rules stay.
        self.assertIn("## Committed design-system vocabulary", cut)
        self.assertIn("<design-system-index>", cut)
        self.assertEqual(cut.count(preamble_pick.INDEX_HEADER), 1)

    def test_the_judge_asks_one_question_per_component(self):
        calls = []
        preamble_pick.judge_units(self.full, "x", _judge(0.9, calls))
        asked = [q for _s, qs in calls for q in qs]
        comps = [u for u in preamble_pick.units(self.full) if u["kind"] == "component"]
        self.assertEqual(len([q for q in asked if q.startswith("c.")]), len(comps))
        self.assertEqual(len(asked), len(set(asked)))

    def test_keeping_a_component_keeps_its_entry(self):
        r = preamble_pick.judge_units(self.full, "add a button", _judge(lambda q: 0.9 if q == "c.button" else 0.0))
        self.assertNotIn("ds.button", r["skip"])
        cut = caps.capabilities_preamble(self.root, tier="normal", pick=r)
        self.assertRegex(cut, r"\nButton +\.btn")
        self.assertNotRegex(cut, r"\nField +\.field")

    def test_extract_returns_the_parts_left_out(self):
        text = preamble_pick.extract(self.full, ["local-font-library", "app.animated-sprite-sheets", "ds.field"])
        self.assertIn("## Local font library", text)
        self.assertIn("From App capabilities:\n**Animated sprite sheets", text)
        self.assertIn("Design-system component `Field`", text)
        self.assertEqual(preamble_pick.extract(self.full, ["gone"]), "")


def _fake_run(root, pick, events=(), guards=None):
    st = SimpleNamespace(run_id="r1", lock=threading.Lock(), events=[], guards=guards or {},
                         project_root=root, tier="normal", prototype=None, branch="main",
                         kind="freeform", preamble_pick=pick, session_id="s1")
    for kind, data in events:
        st.events.append({"type": kind, "data": data})
    return st


class DaemonSeams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import serve
        cls.serve = serve
        cls.tmp = tempfile.mkdtemp()
        cls.root = _projects(cls.tmp)["doc"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def _with_judge(self, judge):
        p = patch.object(self.serve, "_typed_text_judge", lambda guards, kind: judge)
        p.start()
        self.addCleanup(p.stop)

    def test_spawn_without_a_judge_keeps_the_full_preamble(self):
        self._with_judge(None)
        self.assertIsNone(self.serve._preamble_pick_for(self.root, "normal", None, {}, "add a button"))

    def test_spawn_picks_from_the_first_message(self):
        calls = []
        self._with_judge(_judge(0.0, calls))
        pick = self.serve._preamble_pick_for(self.root, "normal", None, {}, "what does the sidebar do?")
        self.assertTrue(pick["skip"])
        self.assertIn("New message: what does the sidebar do?", calls[0][0])
        a = self.serve._chat_system_prompt(self.root, "main", "normal", "main", guards={}, pick=pick)
        b = self.serve._chat_system_prompt(self.root, "main", "normal", "main", guards={}, pick=pick)
        self.assertEqual(a, b)
        self.assertIn(preamble_pick.INDEX_HEADER, a)

    def test_a_later_message_gets_the_parts_it_needs_once(self):
        self._with_judge(_judge(lambda q: 0.9 if q == "q.fonts" else 0.0))
        st = _fake_run(self.root, {"skip": ["local-font-library", "exa-web-search"], "judge": "clef"})
        send, fields = self.serve._mode_send(st, "change the heading font", None)
        self.assertEqual(fields.get("preambleAdded"), ["local-font-library"])
        self.assertTrue(send.startswith("<harness-rules-added>"))
        self.assertIn("## Local font library", send)
        self.assertNotIn("## Exa web search", send)
        self.assertTrue(send.endswith("change the heading font"))
        st.events.append({"type": "user_message", "data": self.serve._user_echo("change the heading font", mode=fields)})
        send2, fields2 = self.serve._mode_send(st, "and the body font", None)
        self.assertNotIn("preambleAdded", fields2)
        self.assertNotIn("<harness-rules-added>", send2)

    def test_no_judge_answer_adds_everything_still_left_out(self):
        self._with_judge(None)
        st = _fake_run(self.root, {"skip": ["local-font-library", "exa-web-search"]})
        send, fields = self.serve._mode_send(st, "hello", None)
        self.assertEqual(sorted(fields["preambleAdded"]), ["exa-web-search", "local-font-library"])
        self.assertIn("## Exa web search", send)

    def test_a_thread_without_a_pick_is_untouched(self):
        self._with_judge(_judge(0.0))
        st = _fake_run(self.root, None)
        send, fields = self.serve._mode_send(st, "hello", None)
        self.assertEqual(send, "hello")
        self.assertNotIn("preambleAdded", fields)

    def test_resume_keeps_the_pick_unless_the_session_is_fresh(self):
        pick = {"skip": ["local-font-library", "exa-web-search"]}
        st = _fake_run(self.root, pick, events=[("user_message", {"text": "x", "preambleAdded": ["exa-web-search"]})])
        self.assertIs(self.serve._resume_preamble_pick(st, fresh_session=False), pick)
        self.assertEqual(self.serve._resume_preamble_pick(st, fresh_session=True)["skip"], ["local-font-library"])

    def _driver_resume(self, session_id):
        s = self.serve
        st = s.RunState("drv%013d" % len(session_id or ""), None, "codex", "main", "freeform", "chat",
                        project_id="p", project_root=self.root)
        st.bin_path = "/fake/codex"
        st.tier = "normal"
        st.execution_profile = {"driver": "app-server"}
        st.session_id = session_id
        st.preamble_pick = {"skip": ["local-font-library", "exa-web-search"]}
        st.append("user_message", s._user_echo("first ask", mode={"preambleAdded": ["exa-web-search"]}))
        h = object.__new__(s.H)
        h._reply = lambda status, value: (status, value)
        argvs = []
        def spawn(agent_id, argv, **kw):
            argvs.append(argv)
            return SimpleNamespace(pid=1, poll=lambda: None)
        with patch.object(s, "_spawn_runtime_process", side_effect=spawn), \
             patch.object(s, "_build_child_env", return_value={}), \
             patch.object(s, "_history_open_for_respawn"), \
             patch.object(s, "_drain_stdout"), patch.object(s, "_drain_stderr"), \
             patch.object(s, "_agent_model_spawn_args", return_value=[]), \
             patch.object(s, "_codex_mcp_spawn_args", return_value=[]):
            status, _ = h._run_resume_codex(st, st.run_id, "next ask", queue_id="q1")
        self.assertEqual(status, 200)
        return st, argvs[0][-1]

    def test_a_driver_resume_in_a_new_session_carries_the_preamble(self):
        st, prompt = self._driver_resume(None)
        self.assertTrue(prompt.startswith("===== HARNESS PREAMBLE =====\n"))
        self.assertIn(preamble_pick.INDEX_HEADER, prompt)
        self.assertIn("## Exa web search", prompt)            # carried by an earlier message
        self.assertNotIn("## Local font library", prompt)     # still left out
        self.assertIn("first ask", prompt)
        self.assertTrue(prompt.endswith("USER (new message): next ask"))
        self.assertEqual(st.events[-1]["data"].get("queueId"), "q1")

    def test_a_driver_resume_of_its_session_sends_only_the_message(self):
        _, prompt = self._driver_resume("sess-1")
        self.assertEqual(prompt, "next ask")

    def test_the_pick_survives_a_restart(self):
        src = (EDITOR / "serve.py").read_text()
        self.assertIn('"preamble_pick",', src)                       # RunState slot
        self.assertRegex(src, r'isinstance\(data.get\("preamblePick"\), dict\)')   # rehydrate
        self.assertGreaterEqual(src.count('**({"preamblePick": '), 2)               # chat + node banners


if __name__ == "__main__":
    unittest.main()

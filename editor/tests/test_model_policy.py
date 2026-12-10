"""Model per part (editor/model_policy.py): the Settings rows that say which
model each part of Woven runs on, Auto's tier pick, and the daemon seams that
apply them.

Run: python3 -m unittest discover -s editor/tests -p test_model_policy.py -v
"""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import model_policy as mp


def judge(hard, simple, provider="clef", impact=0.1, big=0.1):
    return lambda state, qs: {"answers": {"open": {"noul": hard}, "impact": {"noul": impact}, "big": {"noul": big},
                                          "simple": {"noul": simple}}, "provider": provider}


# The daemon logs every Auto pick a judge scored to the typed-judge answer
# log (serve._log_auto_decision): keep this file's stand-in answers out of
# the user's real log.
_LOG_DIR = None
_REAL_LOG = None


def setUpModule():
    global _LOG_DIR, _REAL_LOG
    import tempfile
    import typed_judge as _tj
    _LOG_DIR = tempfile.mkdtemp(prefix="woven-judge-log-")
    _REAL_LOG = _tj.SHADOW_LOG_PATH
    _tj.SHADOW_LOG_PATH = os.path.join(_LOG_DIR, "log.jsonl")


def tearDownModule():
    import shutil
    import typed_judge as _tj
    _tj.SHADOW_LOG_PATH = _REAL_LOG
    shutil.rmtree(_LOG_DIR, ignore_errors=True)


class Rows(unittest.TestCase):
    def test_defaults_keep_todays_behaviour(self):
        pol = mp.policy({})
        for part in ("normal", "plan", "triage", "split", "check", "nodes", "caretaker", "visual-verifier", "ds-guardian"):
            self.assertEqual(pol[part], mp.DEFAULT, part)
        for part in ("visual-qa", "ds-compare", "personas"):
            self.assertEqual(pol[part], mp.ECONOMY, part)

    def test_only_threads_offer_auto(self):
        self.assertIn(mp.AUTO, mp.allowed("plan"))
        self.assertIn(mp.AUTO, mp.allowed("canvas"))
        self.assertNotIn(mp.AUTO, mp.allowed("visual-qa"))
        self.assertNotIn(mp.AUTO, mp.allowed("personas"))
        with self.assertRaises(ValueError):
            mp.validate_policy({"visual-qa": "auto"})
        with self.assertRaises(ValueError):
            mp.validate_policy({"nope": "economy"})
        self.assertEqual(mp.validate_policy({"plan": "auto"}), {"plan": "auto"})
        # A saved value a part no longer allows falls back to its default.
        self.assertEqual(mp.policy({"modelPolicy": {"visual-qa": "auto"}})["visual-qa"], mp.ECONOMY)

    def test_mid_models_validate_per_runtime(self):
        ok = lambda v: isinstance(v, str) and bool(v)
        self.assertEqual(mp.validate_mid({"claude": "claude-sonnet-5-5", "codex": ""}, ok, ("claude", "codex")),
                         {"claude": "claude-sonnet-5-5", "codex": ""})
        with self.assertRaises(ValueError):
            mp.validate_mid({"other": "x"}, ok, ("claude",))

    def test_the_writer_row_keeps_its_own_setting(self):
        self.assertEqual(mp.policy({})["writer"], mp.ECONOMY)
        self.assertEqual(mp.policy({"contractWriterModel": "fast"})["writer"], mp.ECONOMY)
        self.assertEqual(mp.policy({"contractWriterModel": "inherit"})["writer"], mp.DEFAULT)
        self.assertEqual(mp.policy({"contractWriterModel": "claude-sonnet-5-5"})["writer"], "claude-sonnet-5-5")
        with self.assertRaises(ValueError):
            mp.validate_policy({"writer": "economy"})        # saved as contractWriterModel
        self.assertNotIn("summary", [p["id"] for p in mp.PARTS])  # its own row on the Context tab

    def test_parts_for_the_settings_rows(self):
        rows = mp.parts_for_ui()
        self.assertEqual([r["id"] for r in rows], [p["id"] for p in mp.PARTS])
        self.assertEqual(next(r for r in rows if r["id"] == "lenses")["choices"], [mp.DEFAULT, mp.ECONOMY])


class Chain(unittest.TestCase):
    def test_a_chat_reads_where_it_started_then_its_mode(self):
        self.assertEqual(mp.thread_chain("chat", "plan", "preview"), ["preview", "plan"])
        self.assertEqual(mp.thread_chain("chat", None, None), ["normal"])
        self.assertEqual(mp.thread_chain("chat", "triage", "elsewhere"), ["triage"])
        for kind in ("split", "check", "nodes", "caretaker"):
            self.assertEqual(mp.thread_chain(kind, "plan", "canvas"), [kind])

    def test_a_surface_left_on_default_follows_the_mode_row(self):
        cfg = {"modelPolicy": {"plan": "economy"}}
        self.assertEqual(mp.pick(cfg, "claude", ["canvas", "plan"])["part"], "plan")
        cfg = {"modelPolicy": {"plan": "economy", "canvas": "default"}}
        self.assertEqual(mp.pick(cfg, "claude", ["canvas", "plan"])["setting"], "fast")
        cfg = {"modelPolicy": {"plan": "default", "preview": "economy"}}
        r = mp.pick(cfg, "claude", ["preview", "plan"])
        self.assertEqual((r["part"], r["tier"], r["setting"]), ("preview", "economy", "fast"))


class Pick(unittest.TestCase):
    CFG = {"modelPolicy": {"normal": "auto"}, "midModels": {"claude": "claude-sonnet-5-5", "codex": ""}}

    def test_default_and_economy(self):
        r = mp.pick({}, "claude", ["normal"])
        self.assertEqual((r["tier"], r["setting"]), ("strong", None))
        r = mp.pick({"modelPolicy": {"normal": "economy"}}, "gemini", ["normal"])
        self.assertEqual((r["tier"], r["setting"]), ("economy", "fast"))

    def test_a_row_can_be_mid(self):
        self.assertIn(mp.MID, mp.allowed("normal"))
        self.assertIn(mp.MID, mp.allowed("canvas"))
        self.assertNotIn(mp.MID, mp.allowed("visual-qa"))
        cfg = {"modelPolicy": {"normal": "mid"}, "midModels": {"claude": "claude-sonnet-5-5"}}
        r = mp.pick(cfg, "claude", ["normal"])
        self.assertEqual((r["tier"], r["setting"]), ("mid", "claude-sonnet-5-5"))
        # No mid model for that runtime: the thread's own model.
        r = mp.pick(cfg, "codex", ["normal"])
        self.assertEqual((r["tier"], r["setting"]), ("strong", None))
        self.assertIn("no mid model is set for codex", r["why"])

    def test_auto_picks_a_tier_per_runtime(self):
        r = mp.pick(self.CFG, "claude", ["normal"], "x", judge(0.9, 0.1))
        self.assertEqual((r["tier"], r["setting"]), ("strong", None))
        r = mp.pick(self.CFG, "claude", ["normal"], "x", judge(0.1, 0.9))
        self.assertEqual((r["tier"], r["setting"]), ("economy", "fast"))
        r = mp.pick(self.CFG, "claude", ["normal"], "x", judge(0.2, 0.3, big=0.9))
        self.assertEqual((r["tier"], r["setting"], r["judge"]), ("mid", "claude-sonnet-5-5", "clef"))
        # No mid model set for that runtime: the thread's own model.
        r = mp.pick(self.CFG, "codex", ["normal"], "x", judge(0.2, 0.3, big=0.9))
        self.assertEqual((r["tier"], r["setting"]), ("strong", None))
        self.assertIn("no mid model is set for codex", r["why"])

    def test_auto_never_weakens_on_a_guess(self):
        for j in (None, lambda s, q: (_ for _ in ()).throw(RuntimeError("down")), lambda s, q: {"nope": 1},
                  lambda s, q: {"answers": {"open": {"noul": 0.1}, "simple": {"noul": 0.9}}}):
            r = mp.pick(self.CFG, "claude", ["normal"], "x", j)
            self.assertEqual((r["tier"], r["setting"]), ("strong", None))

    def test_the_judge_reads_what_the_text_is_then_the_text(self):
        seen = []
        mp.pick(self.CFG, "claude", ["normal"], "make a flow chart", lambda s, q: seen.append((s, sorted(q))) or judge(0.1, 0.9)(s, q))
        self.assertEqual(seen, [(mp.auto_state("normal", "make a flow chart"), ["big", "impact", "open"])])
        self.assertTrue(seen[0][0].endswith("Request: make a flow chart"))


class AutoPerPart(unittest.TestCase):
    """What decides the tier is what the work leaves open, per kind of work."""
    MID = {"claude": "claude-sonnet-5-5"}

    def cfg(self, part):
        return {"modelPolicy": {part: "auto"}, "midModels": self.MID}

    def test_a_build_brief_is_judged_as_a_brief(self):
        seen = []
        j = lambda s, q: seen.append((s, q)) or judge(0.1, 0.1)(s, q)
        r = mp.pick(self.cfg("split"), "claude", ["split"], "In page.html add a card titled X", j)
        self.assertEqual((r["tier"], r["setting"]), ("economy", "fast"))   # written down: nothing to work out
        self.assertIn("build brief", seen[0][0])
        self.assertIs(seen[0][1], mp.BRIEF_QUESTIONS)

    def test_only_thinking_moves_a_thread_off_economy(self):
        for part in ("normal", "split", "nodes"):
            go = lambda **kw: mp.pick(self.cfg(part), "claude", [part], "x", judge(kw.pop("open", 0.1), 0.1, **kw))
            # Nothing to work out is the economy model, however much there is to draw.
            self.assertEqual((go()["tier"], go()["setting"]), ("economy", "fast"), part)
            # The solution is missing, or the effect on other parts is unknown: strong.
            self.assertEqual((go(open=0.9)["tier"], go(open=0.9)["setting"]), ("strong", None), part)
            self.assertIn("effect on other parts", go(impact=0.8)["why"])
            self.assertEqual(go(impact=0.8)["tier"], "strong")
            self.assertEqual(go(impact=0.55)["tier"], "economy")     # impact needs a clear yes
            # A whole new page or flow that is written down: mid.
            r = go(big=0.9)
            self.assertEqual((r["tier"], r["setting"]), ("mid", "claude-sonnet-5-5"), part)
            self.assertEqual(go(big=0.9, impact=0.9)["tier"], "strong")
            self.assertNotIn("simple", mp.AUTO_PROFILES[part]["questions"])

    def test_planning_and_analysing_stay_strong_unless_small(self):
        for part in ("plan", "triage"):
            seen = []
            j = lambda s, q: seen.append(sorted(q)) or {"answers": {"simple": {"noul": 0.1}}, "provider": "clef"}
            r = mp.pick(self.cfg(part), "claude", [part], "rework the flow", j)
            self.assertEqual((r["tier"], r["setting"], seen), ("strong", None, [["simple"]]), part)
            r = mp.pick(self.cfg(part), "claude", [part], "rename a label",
                        lambda s, q: {"answers": {"simple": {"noul": 0.9}}, "provider": "clef"})
            self.assertEqual((r["tier"], r["setting"]), ("mid", "claude-sonnet-5-5"), part)   # never the economy model

    def test_a_template_or_a_pointer_is_not_judged(self):
        boom = lambda s, q: (_ for _ in ()).throw(AssertionError("asked"))
        for part in ("check", "caretaker"):
            for j in (boom, None):
                r = mp.pick(self.cfg(part), "claude", [part], "PLAN CHECK. ...", j)
                self.assertEqual((r["tier"], r["setting"]), ("mid", "claude-sonnet-5-5"), part)
            self.assertEqual(mp.pick(self.cfg(part), "codex", [part], "x")["tier"], "strong")   # no mid model there

    def test_a_surface_on_auto_judges_as_its_mode(self):
        cfg = {"modelPolicy": {"canvas": "auto"}, "midModels": self.MID}
        r = mp.pick(cfg, "claude", ["canvas", "plan"], "rework the flow",
                    lambda s, q: {"answers": {"simple": {"noul": 0.1}}, "provider": "clef"})
        self.assertEqual((r["part"], r["tier"]), ("canvas", "strong"))

    def test_every_auto_part_has_a_profile(self):
        for p in mp.PARTS:
            if mp.AUTO in mp.allowed(p["id"]):
                self.assertIn(p["id"], mp.AUTO_PROFILES)

    def test_work_text_keeps_the_users_words(self):
        raw = ('<chat-target prototype="sample-portal">\nThe user is working on prototype `sample-portal`.\n</chat-target>\n\n'
               '<pointed-targets>\n[1] element on source/sample-portal/a.html\n    selector: #x > div\n'
               '    my note: "add a section below this one"\nIn the message, [1] points at exactly this target.\n'
               '</pointed-targets>\n[1] and make it collapsible')
        self.assertEqual(mp.work_text(raw), "Note on a pointed element: add a section below this one\n[1] and make it collapsible")
        self.assertEqual(mp.work_text("plain"), "plain")


class Agents(unittest.TestCase):
    DECLARED = {"visual-qa.md": "fast", "ds-compare.md": "fast"}

    def test_the_checks_rows_apply_over_the_declared_files(self):
        self.assertEqual(mp.agent_settings({}, self.DECLARED), self.DECLARED)
        out = mp.agent_settings({"modelPolicy": {"visual-qa": "default", "visual-verifier": "economy"}}, self.DECLARED)
        self.assertEqual(out, {"ds-compare.md": "fast", "visual-verifier.md": "fast"})
        out = mp.agent_settings({"modelPolicy": {"lenses": "economy"}}, {})
        for name in ("craft-lens", "aesthetic-lens", "concept-lens", "experience-reviewer"):
            self.assertEqual(out[name + ".md"], "fast")
        # A nested file keeps its own path.
        self.assertEqual(mp.agent_settings({}, {"qa/visual-qa.md": "fast"}), {"qa/visual-qa.md": "fast", "ds-compare.md": "fast"})

    def test_the_planner_bridge_reads_the_same_rows(self):
        self.assertEqual(mp.agent_setting({}, "woven:visual-qa"), "fast")
        self.assertEqual(mp.agent_setting({"modelPolicy": {"visual-qa": "default"}}, "visual-qa", "fast"), "")
        self.assertEqual(mp.agent_setting({"modelPolicy": {"ds-guardian": "economy"}}, "ds-guardian"), "fast")
        self.assertEqual(mp.agent_setting({}, "sim-loop-author", "claude-opus-5-5"), "claude-opus-5-5")


class DaemonSeams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import serve
        cls.serve = serve

    def test_the_helper_asks_the_judge_only_for_auto(self):
        s = self.serve
        calls = []
        def fake_judge(guards, kind):
            calls.append(kind)
            return judge(0.1, 0.9)
        base = dict(s._compact_config())
        with patch.object(s, "_typed_text_judge", fake_judge):
            with patch.object(s, "_compact_config", return_value=dict(base, modelPolicy={"plan": "economy"})):
                r = s._model_policy_pick(["plan"], "claude", "plan a filter")
            self.assertEqual((r["setting"], calls), ("fast", []))
            with patch.object(s, "_compact_config", return_value=dict(base, modelPolicy={"plan": "auto"})):
                r = s._model_policy_pick(["plan"], "claude", "rename the button")
            self.assertEqual((r["tier"], calls), ("mid", ["model_tier"]))
            with patch.object(s, "_compact_config", return_value=dict(base, modelPolicy={"split": "auto"})):
                seen = []
                with patch.object(s, "_typed_text_judge", lambda g, k: lambda st, q: seen.append(st) or judge(0.1, 0.1)(st, q)):
                    s._model_policy_pick(["split"], "claude", "<chat-target a=\"b\">scope</chat-target>\nAdd a card." + s.plan_split.sibling_block(
                        {"index": 0, "parent": "p", "items": [{"title": "a", "owns": ["x.html"]}, {"title": "b", "owns": ["y.html"]}]}))
                self.assertTrue(seen[0].endswith("Brief: Add a card."), seen[0][-200:])

    def test_config_carries_the_rows(self):
        cfg = self.serve._compact_config()
        self.assertIn("modelPolicy", cfg)
        self.assertEqual(set(cfg["midModels"]), set(mp.MID_DEFAULTS))

    def test_every_spawn_seam_reads_the_policy(self):
        src = (EDITOR / "serve.py").read_text()
        self.assertIn('not body.get("modelChosen")', src)                         # chat spawn
        self.assertIn('**({"modelPolicy": _model_pick} if _model_pick else {})', src)  # recorded on the banner
        self.assertIn('_model_policy_pick(["nodes"]', src)                        # canvas node runs
        self.assertIn("model_policy.agent_settings(cfg, model_settings(AGENTS_PLUGIN_DIR))", src)
        self.assertIn("model_policy.agent_setting(_compact_config(), planner_type", src)
        self.assertIn('helper_uses_economy(cfg, "personas")', src)
        self.assertIn('_model_policy_pick(["caretaker"]', (EDITOR / "caretaker.py").read_text())
        self.assertIn("modelPolicyParts=model_policy.parts_for_ui()", src)
        app = (EDITOR / "app.js").read_text()
        self.assertIn("const modelChosen = !!effModel;", app)
        self.assertIn("modelChosen, surface:", app)
        self.assertIn("function ModelPolicySettings", app)
        self.assertIn("function RuntimeTierSelect", app)


if __name__ == "__main__":
    unittest.main()

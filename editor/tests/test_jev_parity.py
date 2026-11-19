"""Parity tests for the Jev typed-judgment path (docs/features/typed-judgment.md).

The four invariants in that plan are worthless as prose. These are them as
tests. Everything runs on FIXTURES and a stubbed judge - no key, no network, no
daemon - so CI exercises the Jev path on every commit.

  P1 vocabulary parity (I1, I4) - the DS contract can only say what its
     sources already say. (Direction axes were removed with judge-based art
     direction on 2026-10-13.)
  P2 superset invariant (I3) - jev-on findings are a superset of jev-off ones
     and no severity ever decreases, which is what keeps "turn it off" a safe
     operation rather than a behaviour change.
  P4 degradation - no key, 401, exhausted 429, malformed body: every consumer
     returns the non-Jev result and none raises.
  P5 no preamble divergence - the toggles change exactly one block and nothing
     else, so the two paths cannot start building differently.
  P8 typed visual checks - only literal claims tied to a capture (cropped to
     one element) are asked, vague restatements of intent are rejected, and in
     Shadow mode visual_qa's verdict, reasons, exit code and LLM verdict are
     exactly what they are with it off.
"""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
EDITOR = ROOT / "editor"
sys.path.insert(0, str(EDITOR))
sys.path.insert(0, str(EDITOR / "tools" / "qa"))

import jev                      # noqa: E402
import typed_judge              # noqa: E402
import ds_contract              # noqa: E402
import visual_qa                # noqa: E402
import ds_lint                  # noqa: E402
import kinds.capabilities as capabilities  # noqa: E402


# Nothing in this suite may write into the user's real answer log or labels.
_LOG_DIR = tempfile.mkdtemp(prefix="jev-parity-log-")
_REAL_LOG = (typed_judge.SHADOW_LOG_PATH, typed_judge.LABELS_PATH)


def setUpModule():
    typed_judge.SHADOW_LOG_PATH = os.path.join(_LOG_DIR, "log.jsonl")
    typed_judge.LABELS_PATH = os.path.join(_LOG_DIR, "labels.json")


def tearDownModule():
    typed_judge.SHADOW_LOG_PATH, typed_judge.LABELS_PATH = _REAL_LOG
PROTOTYPE_MD = ROOT / "PROTOTYPE.md"

# Mirrors DIRECTION_AXES in scripts/build-catalog-indexes.py. Named here rather
# than imported so the test fails when the generator quietly stops covering a
# roster, instead of agreeing with it.
ROSTER_HEADINGS = {
    "shell":     "## Shell index",
    "style":     "## Visual styles index",
    "aesthetic": "## Aesthetics index",
    "recipe":    "## Recipes index",
}
ROSTER_ROW = re.compile(r"^-\s+\*\*(?P<id>[^*]+)\*\*")


def roster_ids(axis):
    """The ids PROTOTYPE.md itself states for one roster, parsed independently
    of the generator."""
    lines = PROTOTYPE_MD.read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith(ROSTER_HEADINGS[axis]))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
               len(lines))
    out = set()
    for raw in lines[start + 1:end]:
        m = ROSTER_ROW.match(raw.strip())
        if m:
            out.add(m.group("id").strip().strip("`"))
    return out


# ── P1 - vocabulary parity (I1, I4) ─────────────────────────────────────────

class P1ContractParity(unittest.TestCase):
    """Every contract component must be a real DS class. The contract is derived
    from the stylesheet, so this catches a parser that starts inventing bases."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ds = Path(self.temp.name) / "ds"
        self.ds.mkdir()
        (self.ds / "styles.css").write_text(
            ":root{--ink:#111;--pad:8px}\n"
            ".card{display:grid;gap:8px;padding:12px;background:#fff;border:1px solid #ddd}\n"
            ".card__title{font-weight:600;color:var(--ink)}\n"
            ".card__body{color:#555}\n"
            ".card--compact{padding:6px}\n"
            "button.btn{cursor:pointer;padding:6px 10px;background:#111;color:#fff}\n"
            ".btn--ghost{background:transparent;color:#111}\n"
            ".stack{display:flex;flex-direction:column;gap:4px}\n", encoding="utf-8")
        (self.ds / "DESIGN.md").write_text(
            "# DS\n\n## Catalog\n"
            "Card    .card [--compact] .card__title .card__body - bounded content surface\n"
            "Button  .btn [--ghost] - the one clickable affordance\n", encoding="utf-8")
        (self.ds / "gallery.html").write_text(
            "<div class='card'><h3 class='card__title'>A</h3><p class='card__body'>x</p></div>"
            "<div class='card'><h3 class='card__title'>B</h3></div>", encoding="utf-8")

    def test_every_component_is_a_declared_class(self):
        contract = ds_contract.build(str(self.ds))
        vocab = ds_lint.load_ds_vocab(str(self.ds))["classes"]
        for c in contract["components"]:
            self.assertIn(c["id"], vocab, "contract invented .%s" % c["id"])
            for part in list(c["requiredParts"]) + list(c["optionalParts"]) + list(c["variants"]):
                self.assertIn(part, vocab, "contract invented .%s" % part)

    def test_required_parts_come_from_observed_usage_not_from_naming(self):
        comp = {c["id"]: c for c in ds_contract.build(str(self.ds))["components"]}["card"]
        # gallery.html ships two cards; only __title is in both.
        self.assertEqual(comp["requiredParts"], ["card__title"])
        self.assertEqual(comp["optionalParts"], ["card__body"])

    def test_a_part_variant_is_not_a_base_variant(self):
        (self.ds / "styles.css").write_text(
            (self.ds / "styles.css").read_text(encoding="utf-8")
            + ".card__title--lead{font-size:20px}\n", encoding="utf-8")
        comp = {c["id"]: c for c in ds_contract.build(str(self.ds))["components"]}["card"]
        self.assertEqual(comp["variants"], ["card--compact"])
        self.assertIn("card__title--lead", comp["optionalParts"])

    def test_notforusewhen_is_never_invented(self):
        """It becomes a Choice criterion verbatim and it gates, so a synthesised
        exclusion is worse than a missing one."""
        for c in ds_contract.build(str(self.ds))["components"]:
            if "notForUseWhen" in c:
                self.assertIn(c["notForUseWhen"],
                              (self.ds / "DESIGN.md").read_text(encoding="utf-8"))


# ── P2 - superset invariant (I3) ────────────────────────────────────────────

def _recorded(choice, confidence):
    """One recorded Choice answer, in the wire shape jev.ask returns."""
    return {"choice": choice, "confidence": confidence,
            "probabilities": {choice: confidence, "page-layout-only": 1.0 - confidence}}


def _two_stage(rec, question):
    """Answer the DS judgment's two questions from one recorded verdict: stage 1
    (ds-copy / new-ui / layout) says ds-copy unless the record names layout or
    new-ui, and stage 2 (which component) answers the record's component."""
    if "ds-copy" in question["criteria"]:
        stage1 = {"page-layout-only": "layout", "layout": "layout",
                  "new-ui": "new-ui"}.get(rec["choice"], "ds-copy")
        return _recorded(stage1, rec["confidence"])
    return rec


class P2SupersetInvariant(unittest.TestCase):
    """For the same page, jev-off findings must be a subset of jev-on findings
    by (rule, page, line), and no finding's severity may DECREASE when Jev is
    on. This is what makes turning the switch off a safe operation."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ds = root / "design-systems" / "ds1"
        ds.mkdir(parents=True)
        (ds / "styles.css").write_text(
            ".card{display:grid;gap:8px;padding:12px;background:#fff;border:1px solid #ddd}\n"
            ".card__title{font-weight:600}\n"
            ".card--compact{padding:6px}\n", encoding="utf-8")
        (ds / "gallery.html").write_text(
            "<div class='card'><h3 class='card__title'>A</h3></div>"
            "<div class='card'><h3 class='card__title'>B</h3></div>", encoding="utf-8")
        proto = root / "source" / "main"
        proto.mkdir(parents=True)
        # .panel: defines component chrome, name does not match, structure does
        # not match -> the ambiguous residue, the ONLY thing Jev may promote.
        # .product-card: a name match -> error with or without Jev.
        (proto / "index.html").write_text(
            "<html><head><style>\n"
            ".panel{background:#fff;border:1px solid #eee;padding:16px;border-radius:8px}\n"
            ".gutter{margin-left:12px;width:40%}\n"
            "</style></head><body>\n"
            "<div class='product-card'>x</div>\n"
            "<div class='panel'><span>Quarterly total</span></div>\n"
            "<div class='gutter'>side</div>\n"
            "</body></html>", encoding="utf-8")
        self.root = str(root)

    def _run(self, jev_answer=None):
        argv = ["--project-root", self.root, "--prototype", "main", "--json"]
        real_ask, real_enabled, real_available = jev.ask, jev.enabled, jev.available
        if jev_answer is not None:
            argv.append("--jev")
            jev.ask = lambda state, questions, **kw: {q: _two_stage(jev_answer, questions[q])
                                                       for q in questions}
            jev.enabled = lambda: True
            jev.available = lambda *a, **k: True
        try:
            import io
            import contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                ds_lint.main(argv)
            return json.loads(buf.getvalue())
        finally:
            jev.ask, jev.enabled, jev.available = real_ask, real_enabled, real_available

    @staticmethod
    def _keys(report):
        return {(f["rule"], f.get("page"), f.get("line")) for f in report["findings"]}

    @staticmethod
    def _worst(report):
        rank = {"info": 0, "warn": 1, "error": 2}
        worst = {}
        for f in report["findings"]:
            k = (f["rule"], f.get("page"), f.get("line"))
            worst[k] = max(worst.get(k, -1), rank[f["severity"]])
        return worst

    def test_off_findings_are_a_subset_of_on_findings(self):
        off = self._run()
        on = self._run(_recorded("card", 0.97))
        self.assertLessEqual(self._keys(off), self._keys(on))

    def test_no_severity_decreases_when_jev_is_on(self):
        off, on = self._run(), self._run(_recorded("card", 0.97))
        worst_on = self._worst(on)
        for key, sev in self._worst(off).items():
            self.assertGreaterEqual(worst_on.get(key, -1), sev, key)

    def test_a_confident_verdict_promotes_the_ambiguous_row(self):
        on = self._run(_recorded("card", 0.97))
        promoted = [f for f in on["findings"]
                    if f["rule"] == "invented-component" and f.get("matchedBy") == "jev"]
        self.assertEqual([f["classes"][0] for f in promoted], ["panel"])
        self.assertEqual(on["jev"]["promoted"], 1)

    def test_page_layout_only_declines_to_promote_but_removes_nothing(self):
        """The plan's word is "suppress"; the invariant is that nothing is ever
        removed. page-layout-only means DO NOT PROMOTE, not DELETE."""
        off = self._run()
        on = self._run(_recorded("page-layout-only", 0.99))
        self.assertEqual(on["jev"]["promoted"], 0)
        self.assertLessEqual(self._keys(off), self._keys(on))
        self.assertEqual(on["counts"]["error"], off["counts"]["error"])

    def test_low_confidence_does_not_promote(self):
        on = self._run(_recorded("card", 0.51))
        self.assertEqual(on["jev"]["promoted"], 0)

    def test_positional_only_local_css_never_reaches_the_judge(self):
        """Row 3 of the certainty table: a page-local class with purely
        positional CSS is ordinary layout and is not a candidate at all."""
        on = self._run(_recorded("card", 0.99))
        promoted = {f["classes"][0] for f in on["findings"]
                    if f.get("matchedBy") == "jev"}
        self.assertNotIn("gutter", promoted)


# ── P4 - degradation ────────────────────────────────────────────────────────

class _FailingOpener:
    def __init__(self, exc):
        self.exc = exc
        self.calls = 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        raise self.exc


def _unit(cls, tag="div", text="", family="box", count=1):
    """One off-system unit, as ds_lint.off_system_units emits it."""
    return {"page": "p.html", "source": "<style> .%s" % cls, "selector": "." + cls,
            "skin": ["border: 1px solid <colour>", "border-radius: 12px"],
            "decls": "border:1px solid #eee;border-radius:12px;padding:16px",
            "element": {"line": 3, "tag": tag, "classes": [cls], "inlineStyle": "",
                        "textSample": text, "childShape": []},
            "count": count, "lines": [3], "classes": [cls], "family": family}


class P4Degradation(unittest.TestCase):
    """No key, 401, a 429 that exhausts retries, a malformed body. Every
    consumer returns the non-Jev result and logs; none raises. Modelled on
    run_judge in tools/qa/visual_qa.py, which already gets this right."""

    QUESTIONS = {"q": {"type": "noul", "instructions": "The state mentions a card."}}

    def test_no_key_raises_the_distinguishable_unavailable(self):
        with self.assertRaises(jev.JevUnavailable):
            jev.ask("x", self.QUESTIONS, api_key=None,
                    url="http://127.0.0.1:1/never")

    def test_401_fails_immediately_without_retrying(self):
        opener = _FailingOpener(urllib.error.HTTPError(
            "u", 401, "Unauthorized", {}, None))
        real = jev.urllib.request.urlopen
        jev.urllib.request.urlopen = opener
        try:
            with self.assertRaises(jev.JevError):
                jev.ask("x", self.QUESTIONS, api_key="k", max_retries=3)
        finally:
            jev.urllib.request.urlopen = real
        self.assertEqual(opener.calls, 1, "a caller error must not be retried")

    def test_429_retries_then_raises_a_catchable_error(self):
        opener = _FailingOpener(urllib.error.HTTPError("u", 429, "slow down", {}, None))
        real_open, real_sleep = jev.urllib.request.urlopen, jev.time.sleep
        jev.urllib.request.urlopen = opener
        jev.time.sleep = lambda _s: None
        try:
            with self.assertRaises(jev.JevError):
                jev.ask("x", self.QUESTIONS, api_key="k", max_retries=2)
        finally:
            jev.urllib.request.urlopen, jev.time.sleep = real_open, real_sleep
        self.assertEqual(opener.calls, 3)

    def test_malformed_body_is_an_error_not_a_crash(self):
        class _Resp:
            def __enter__(self_inner):
                return self_inner

            def __exit__(self_inner, *a):
                return False

            @staticmethod
            def read():
                return b'{"unexpected": true}'

        real = jev.urllib.request.urlopen
        jev.urllib.request.urlopen = lambda req, timeout=None: _Resp()
        try:
            with self.assertRaises(jev.JevError):
                jev.ask("x", self.QUESTIONS, api_key="k")
        finally:
            jev.urllib.request.urlopen = real

    def test_readers_are_total_on_garbage(self):
        for bad in (None, {}, [], "nope", {"probabilities": "nope"}, {"noul": "high"}):
            self.assertFalse(jev.noul_pass(bad))
            self.assertEqual(jev.choice_ranked(bad), [])
            self.assertIsNone(jev.confidence(bad))
        self.assertEqual(jev.band(None), "escalate")

    def test_ds_lint_jev_pass_never_raises_and_changes_nothing(self):
        findings = [{"rule": "undefined-classes", "severity": "info", "page": "p", "classes": ["x"]}]
        before = list(findings)
        real_ask, real_enabled, real_available = jev.ask, jev.enabled, jev.available
        jev.enabled, jev.available = (lambda: True), (lambda *a, **k: True)

        def boom(*a, **k):
            raise jev.JevError("network down")

        jev.ask = boom
        try:
            status = ds_lint.run_jev_pass(
                {"components": [{"id": "card", "role": "surface", "oneLine": "A bounded surface"}]},
                [_unit("x")], findings,
                ds_lint.contract_index({"components": [{"id": "card", "role": "surface"}]}))
        finally:
            jev.ask, jev.enabled, jev.available = real_ask, real_enabled, real_available
        self.assertEqual(findings, before)
        self.assertEqual(status["promoted"], 0)
        self.assertIn("network down", status["message"])

    def test_ds_lint_jev_pass_is_a_no_op_when_the_switch_is_off(self):
        real_enabled = jev.enabled
        jev.enabled = lambda: False
        try:
            status = ds_lint.run_jev_pass(
                {"components": []}, [_unit("x")], [], ds_lint.contract_index({"components": []}))
        finally:
            jev.enabled = real_enabled
        self.assertFalse(status["available"])
        self.assertIn("turned off", status["message"])

    def test_question_shape_is_rejected_before_a_round_trip(self):
        for bad in (
            {"q": {"type": "choice", "criteria": {str(i): "x" * 30 for i in range(300)},
                   "instructions": "pick"}},
            {"q": {"type": "score", "criteria": ["a"], "instructions": "rate"}},
            {"q": {"type": "essay", "instructions": "write"}},
            {"q": {"type": "noul", "instructions": "  "}},
        ):
            with self.assertRaises(ValueError):
                jev.validate_questions(bad)

    def test_an_oversized_request_is_refused_rather_than_truncated(self):
        with self.assertRaises(ValueError):
            jev.ask("x" * 400_000, self.QUESTIONS, api_key="k")


# ── Off-system UI: found by styling, judged against the whole vocabulary ────

class OffSystemJudgment(unittest.TestCase):
    """The classifier guards against INVENTED components, so what it judges is
    found from what PAINTS an element, never from naming or BEM structure (an
    invented component follows neither), and each one is judged against every
    design-system component of its family, never a top-N guess. With the
    classifier off none of this runs: the linter is unchanged."""

    DS_CLASSES = {"card", "btn", "card__title"}
    CONTRACT = {"id": "ds1", "components": [
        {"id": "card", "role": "container", "name": "Card", "title": "Cards",
         "oneLine": "Card .card [--plain|--filled]",
         "description": "Groups related content and actions on one bounded surface."},
        {"id": "btn", "role": "control", "name": "Button", "oneLine": "The primary action"},
        {"id": "chip", "role": "indicator", "name": "Chip", "oneLine": "A small label"},
        {"id": "h1", "role": "text", "name": "Heading", "oneLine": "Page title"},
    ] + [{"id": "box-%d" % i, "role": "container", "oneLine": "Box %d" % i} for i in range(80)]}

    @classmethod
    def setUpClass(cls):
        cls.index = ds_lint.contract_index(cls.CONTRACT)

    def units(self, html, shared=()):
        rules = [("<style>", sel, body) for sel, body in
                 ds_lint.parse_css_rules(ds_lint.extract_style_blocks(html))]
        rules += [("site.css", sel, body) for sel, body in shared]
        return ds_lint.off_system_units("p.html", html, rules, self.DS_CLASSES, self.index)

    def test_found_by_what_paints_it_not_by_its_name(self):
        html = ("<style>.sidebar > div{background:#fff;border-radius:12px}"
                "#hero-box{box-shadow:0 2px 4px #0003}"
                ".intro p{color:#333;line-height:1.5}"
                "body{background:#fafafa}.gutter{margin-left:12px}</style>"
                "<div class='sidebar'><div>Inbox</div></div>"
                "<section id='hero-box'><h2>Hi</h2></section>"
                "<span style='border:1px solid #ccc;border-radius:999px;padding:2px 8px'>New</span>"
                "<div class='intro'><p>text</p></div><div class='gutter'>x</div>")
        got = {u["source"] for u in self.units(html)}
        self.assertEqual(got, {"<style> .sidebar > div", "<style> #hero-box", "inline style on <span>"},
                         "text-only, layout-only and page background are not UI")

    def test_the_prototypes_own_css_files_count_too(self):
        html = "<div class='promo-tile'>Sale</div>"
        got = self.units(html, shared=[(".promo-tile", "border:1px solid #ddd;border-radius:8px")])
        self.assertEqual([u["source"] for u in got], ["site.css .promo-tile"])

    def test_design_system_classes_stay_with_the_deterministic_rules(self):
        html = ("<style>.page .card{border:2px solid red}.wrap > div{background:#fff}</style>"
                "<div class='page'><div class='card'>a</div></div>"
                "<div class='wrap'><div class='card'>b</div></div>")
        self.assertEqual(self.units(html), [],
                         "a DS class in the selector, or a DS component as the element, is not invented UI")

    def test_one_question_per_styling_source_however_many_elements_it_paints(self):
        html = "<style>.row{border-bottom:1px solid #eee}</style>" + "".join(
            "<div class='row'>%d</div>" % i for i in range(20))
        (u,) = self.units(html)
        self.assertEqual(u["count"], 20)

    def _ask(self, units, stage1, stage2=("card", 0.97)):
        asked = []
        real = (jev.ask, jev.enabled, jev.available)
        jev.enabled, jev.available = (lambda: True), (lambda *a, **k: True)

        def fake(state, questions, **kw):
            asked.append((state, questions))
            out = {}
            for qid, q in questions.items():
                if "ds-copy" in q["criteria"]:
                    out[qid] = _recorded(stage1[0], stage1[1])
                else:
                    out[qid] = _recorded(stage2[0], stage2[1])
            return out
        jev.ask = fake
        findings = []
        try:
            status = ds_lint.run_jev_pass(self.CONTRACT, units, findings, self.index)
        finally:
            jev.ask, jev.enabled, jev.available = real
        return status, findings, asked

    def test_every_unit_is_asked_with_no_cap(self):
        units = [_unit("u%d" % i) for i in range(40)]
        status, _f, asked = self._ask(units, ("layout", 0.99))
        self.assertEqual(status["asked"], 40)
        questions = [q for _s, qs in asked for q in qs.values()]
        self.assertEqual(len(questions), 40)
        for state, qs in asked:
            self.assertIn("Cards (.card)", state, "the vocabulary travels once per request, in state (gallery heading as label)")
            self.assertLessEqual(len(qs), ds_lint.JUDGE_MAX_QUESTIONS_PER_REQUEST)
            for q in qs.values():
                self.assertEqual(set(q["criteria"]), {"ds-copy", "new-ui", "layout"})

    def test_which_component_is_asked_against_the_whole_family(self):
        _s, findings, asked = self._ask([_unit("promo-tile")], ("ds-copy", 0.97))
        stage2 = [q for _s2, qs in asked for q in qs.values() if "ds-copy" not in q["criteria"]]
        self.assertEqual(len(stage2), 1)
        opts = set(stage2[0]["criteria"])
        self.assertEqual(len(opts), 83, "card + chip + all 80 boxes + none-of-these, no top-N")
        self.assertNotIn("btn", opts, "a control is a different family")
        self.assertNotIn("h1", opts)
        state2 = [st for st, qs in asked if "ds-copy" not in next(iter(qs.values()))["criteria"]][0]
        self.assertEqual(state2.count("Groups related content and actions on one bounded surface."), 1,
                         "the authors' description travels once, in the state")
        self.assertEqual(stage2[0]["criteria"]["card"], "Cards (.card)", "options are short titles")
        self.assertNotIn("Groups related", json.dumps(stage2[0]["criteria"]))
        (f,) = findings
        self.assertEqual((f["rule"], f["severity"], f["component"]), ("invented-component", "error", "card"))

    def test_a_copy_whose_component_is_unclear_is_a_warning(self):
        _s, findings, _a = self._ask([_unit("promo-tile")], ("ds-copy", 0.97), ("card", 0.4))
        (f,) = findings
        self.assertEqual((f["rule"], f["severity"], f["component"]), ("invented-component", "warn", None))

    def test_new_ui_is_a_warning_and_layout_or_unsure_adds_nothing(self):
        _s, findings, _a = self._ask([_unit("meter")], ("new-ui", 0.97))
        self.assertEqual([(f["rule"], f["severity"]) for f in findings], [("off-system-component", "warn")])
        for verdict in (("layout", 0.99), ("ds-copy", 0.5), ("new-ui", 0.6)):
            self.assertEqual(self._ask([_unit("x")], verdict)[1], [], verdict)

    def test_every_answer_is_logged_and_returned(self):
        logged = []
        import typed_judge as tj
        real = tj.shadow_log
        tj.shadow_log = logged.append
        try:
            status, _f, _a = self._ask([_unit("promo-tile"), _unit("wrap")], ("ds-copy", 0.97))
        finally:
            tj.shadow_log = real
        kinds = sorted(r["kind"] for r in logged)
        self.assertEqual(kinds, ["ds_component", "ds_component", "ds_origin", "ds_origin"])
        row = [r for r in logged if r["kind"] == "ds_origin"][0]
        for key in ("source", "page", "lines", "answer", "probabilities", "confidence", "band", "context"):
            self.assertIn(key, row)
        self.assertEqual(len(status["judged"]), 2)
        self.assertEqual(status["judged"][0]["component"]["answer"], "card")

    def test_without_the_classifier_the_linter_output_is_unchanged(self):
        """--jev off: no off-system detection runs, nothing is added."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "design-systems" / "ds1").mkdir(parents=True)
            (root / "design-systems" / "ds1" / "styles.css").write_text(".card{padding:8px;border:1px solid #ddd}")
            (root / "source" / "main").mkdir(parents=True)
            (root / "source" / "main" / "index.html").write_text(
                "<style>.tile{border:1px solid #eee;border-radius:9px}</style>"
                "<div class='tile' style='box-shadow:0 1px 2px #0002'>x</div>")
            import io
            import contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                ds_lint.main(["--project-root", tmp, "--prototype", "main", "--json"])
            report = json.loads(buf.getvalue())
        self.assertNotIn("jev", report)
        self.assertFalse(any(f["rule"] in ("off-system-component",) or f.get("matchedBy") == "jev"
                             for f in report["findings"]))


# ── P5 - no preamble divergence ─────────────────────────────────────────────

class P5PreambleParity(unittest.TestCase):
    """The preamble is what every agent reads. An accidental second copy of a
    rule there, phrased for the typed path, is how the two paths start
    building differently."""

    TIERS = ("setup", "scoped", "normal", "leaf")
    STATES = ({"text": "TypeSafe Jev", "image": None},
              {"text": None, "image": "Cloudflare Clef"},
              {"text": "OpenAI Decisions", "image": "Cloudflare Clef"})

    def test_the_toggles_change_exactly_one_block(self):
        for tier in self.TIERS:
            off = capabilities.capabilities_preamble(tier=tier, jev=False)
            for state in self.STATES:
                on = capabilities.capabilities_preamble(tier=tier, jev=state)
                block = capabilities.typed_judgment_block(state)
                self.assertEqual(on.replace(block, "", 1), off,
                                 "tier %s diverges beyond the one block for %s" % (tier, state))

    def test_the_leaf_tier_never_carries_it(self):
        """A leaf builder picks no direction and runs no requirement QA."""
        for state in self.STATES:
            on = capabilities.capabilities_preamble(tier="leaf", jev=state)
            self.assertNotIn("Typed judgment is available", on)

    def test_the_interactive_tiers_do_carry_it(self):
        for tier in ("setup", "scoped", "normal"):
            self.assertIn(capabilities.JEV_FAST_PATH_STUB,
                          capabilities.capabilities_preamble(tier=tier, jev=True)
                          .replace(capabilities.typed_judgment_block(
                              capabilities._typed_judgment_state() or {"text": "TypeSafe Jev", "image": None}),
                              capabilities.JEV_FAST_PATH_STUB))
            for state in self.STATES:
                self.assertIn(capabilities.typed_judgment_block(state),
                              capabilities.capabilities_preamble(tier=tier, jev=state))

    def test_the_block_states_the_limits_that_make_it_safe(self):
        for state in self.STATES:
            stub = capabilities.typed_judgment_block(state)
            for rule in ("count", "colour", "image", "ADDS", "CONSIDER", "/__judge"):
                self.assertIn(rule, stub, "the preamble block drops the %r rule for %s" % (rule, state))

    def test_the_block_names_each_judge_and_says_what_it_covers(self):
        both = capabilities.typed_judgment_block(self.STATES[2])
        self.assertIn("text checks -> OpenAI Decisions; visual checks -> Cloudflare Clef", both)
        self.assertIn("never Read the PNG yourself", both)
        text_only = capabilities.typed_judgment_block(self.STATES[0])
        self.assertIn("visual checks -> none", text_only)
        self.assertIn("NO image input", text_only)
        image_only = capabilities.typed_judgment_block(self.STATES[1])
        self.assertIn("text checks -> none", image_only)
        self.assertNotIn("NO image input", image_only)

    def test_the_block_is_absent_without_a_judge(self):
        """Both switches on, no key anywhere: no block, because a block naming
        an endpoint that will 503 is worse than none."""
        import os
        saved = (typed_judge.MEDIA_CONFIG_PATH, typed_judge.COMPACT_CONFIG_PATH)
        env = {k: os.environ.pop(k) for k in list(typed_judge.ENV_KEYS.values())
               + list(typed_judge.ENDPOINT_ENV.values()) if k in os.environ}
        with tempfile.TemporaryDirectory() as tmp:
            typed_judge.MEDIA_CONFIG_PATH = os.path.join(tmp, "m.json")
            typed_judge.COMPACT_CONFIG_PATH = os.path.join(tmp, "c.json")
            Path(typed_judge.COMPACT_CONFIG_PATH).write_text(
                json.dumps({"jevJudge": True, "typedJudgeVisual": True}))
            try:
                self.assertFalse(capabilities._jev_enabled())
                Path(typed_judge.MEDIA_CONFIG_PATH).write_text(
                    json.dumps({"cloudflare": {"api_key": "cf", "account_id": "a"}}))
                self.assertEqual(capabilities._typed_judgment_state(),
                                 {"text": "Cloudflare Clef Flash", "image": "Cloudflare Clef"})
                Path(typed_judge.COMPACT_CONFIG_PATH).write_text(json.dumps({"jevJudge": False}))
                self.assertIsNone(capabilities._typed_judgment_state())
            finally:
                typed_judge.MEDIA_CONFIG_PATH, typed_judge.COMPACT_CONFIG_PATH = saved
                os.environ.update(env)


# ── P8 - typed visual checks: literal claims, and shadow is inert ──────────

class P8VisualChecks(unittest.TestCase):
    """The typed judge is a classifier, so it only ever gets LITERAL claims
    about the exact evidence each needs (a capture, cropped to one element).
    The --judge prose is never handed to it. Shadow records the answers and
    changes nothing: same verdict, reasons, exit code and LLM verdict, for every
    pixel verdict, every recorded LLM reply and every typed answer. Flag may
    only ADD findings."""

    PIXEL = ("pass", "static", "no-reaction", "error", "blank")
    LLM = {
        "confirms": {"available": True, "ok": True, "reasoning": "the menu opens"},
        "rejects": {"available": True, "ok": False, "reasoning": "nothing opens"},
        "inconclusive": {"available": True, "ok": None, "message": "reply was not JSON"},
        "unavailable": {"available": False, "ok": None, "message": "no LLM endpoint"},
    }
    TYPED = {"pass": 0.97, "fail": 0.03, "unsure": 0.52, "absent": None}
    CHECKS = [
        {"id": "menu_open", "statement": "A dropdown menu is open below the Account button.",
         "at": "after:click_account", "selector": "#menu"},
        {"id": "ripple", "statement": "Image 2 shows a ripple around the button that image 1 does not.",
         "at": "after:click_account", "compare": "before:click_account"},
    ]

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="p8-")
        frames = []
        for i in range(4):
            path = Path(cls.tmp) / ("f%d.png" % i)
            path.write_bytes(typed_judge.solid_png((40 * i, 80, 120), size=200))
            frames.append(str(path))
        box = {"x": 20, "y": 30, "width": 60, "height": 40}
        cls.report = {"idleFrames": [{"t": 0.0, "path": frames[0], "boxes": {"#menu": None}},
                                     {"t": 0.7, "path": frames[1], "diffFromPrev": 0.2,
                                      "boxes": {"#menu": None}}],
                      "interactions": [{"step": "click_account", "diff": 0.3,
                                        "beforePath": frames[2], "afterPath": frames[3],
                                        "beforeBoxes": {"#menu": None},
                                        "afterBoxes": {"#menu": box}}]}

    def _args(self, mode, checks=None, judge="a menu opens"):
        from types import SimpleNamespace
        return SimpleNamespace(judge=judge, typed_judge=mode, judge_project="p8",
                               viewport=(200, 200),
                               parsed_checks=visual_qa.parse_checks(checks if checks is not None
                                                                    else self.CHECKS))

    def _judge(self, kind, calls=None):
        def fn(state, questions, **kw):
            if calls is not None:
                calls.append((state, questions, kw))
            if self.TYPED[kind] is None:
                raise typed_judge.JudgeUnavailable("no image judge", reason="no-image-judge")
            self.assertEqual(kw["tier"], "image")
            return {"answers": {qid: {"type": "noul", "noul": self.TYPED[kind]} for qid in questions},
                    "provider": "clef", "model": "clef",
                    "thresholds": typed_judge.thresholds("frame_check", "clef")}
        return fn

    def _run(self, pixel, llm, typed, mode, calls=None, checks=None):
        import copy
        report = copy.deepcopy(self.report)
        reasons = ["pixel reason"]
        logged = []
        judge_fn = self._judge(typed, calls)
        verdict = visual_qa.apply_frame_judges(
            report, pixel, reasons, self.tmp, self._args(mode, checks),
            llm_judge=lambda r, o, a: dict(self.LLM[llm]),
            checks_fn=lambda rep, c, rj, m, w: visual_qa.run_visual_checks(rep, c, rj, m, w, judge_fn),
            shadow_log=logged.append)
        return verdict, reasons, report, logged

    # The questions themselves ---------------------------------------------

    def test_intent_restated_is_rejected_not_asked(self):
        checks, rejected = visual_qa.parse_checks([
            {"statement": "The animation works as expected.", "at": "page"},
            {"statement": "The menu renders correctly.", "at": "page"},
            {"statement": "The effect is achieved.", "at": "page"},
            {"statement": "How many cards are shown?", "at": "page"},
            {"statement": "A menu is open.", "at": "somewhere"},
            {"statement": "A ripple appears.", "at": "after:x", "compare": "before:x"},
            {"statement": "The correct answer is highlighted.", "at": "after:submit"},
        ])
        self.assertEqual([c["statement"] for c in checks], ["The correct answer is highlighted."])
        self.assertEqual(len(rejected), 6)
        self.assertTrue(all(r["reason"] for r in rejected))

    def test_each_check_gets_only_its_own_images_cropped_to_its_element(self):
        calls = []
        _v, _r, report, _l = self._run("pass", "confirms", "pass", "shadow", calls)
        self.assertEqual(len(calls), 2, "one request per check")
        state, questions, kw = calls[0]
        self.assertEqual(list(questions), ["menu_open"])
        self.assertEqual(questions["menu_open"]["instructions"],
                         "A dropdown menu is open below the Account button.")
        self.assertEqual(len(kw["images"]), 1)
        crop = kw["images"][0]
        self.assertIsInstance(crop, bytes, "a selector check sends the CROP, not the frame")
        w, h = typed_judge.image_size(crop, "png")
        self.assertLess(w * h, 200 * 200 / 2)
        _s, q2, kw2 = calls[1]
        self.assertEqual([i["path"] for i in kw2["images"]],
                         [self.report["interactions"][0]["beforePath"],
                          self.report["interactions"][0]["afterPath"]],
                         "compare is image 1, at is image 2")
        self.assertEqual(report["typedChecks"]["summary"]["confidentPass"], 2)

    def test_page_checks_are_built_from_shapes_not_written(self):
        checks, rejected = visual_qa.parse_checks([
            {"id": "menu", "shape": "shows", "x": "a dropdown menu below the Account button",
             "at": "after:click_account", "selector": "#menu"},
            {"id": "opened", "shape": "changed", "x": "an open menu",
             "at": "after:click_account", "compare": "before:click_account"},
            {"id": "toggle", "shape": "which", "list": "control_state", "x": "the Dark mode toggle",
             "expect": "on", "at": "after:click_account"},
            {"id": "bad_expect", "shape": "which", "list": "control_state", "x": "the toggle",
             "expect": "sideways", "at": "page"},
            {"id": "needs_two", "shape": "changed", "x": "an open menu", "at": "page"},
        ])
        self.assertEqual([c["id"] for c in checks], ["menu", "opened", "toggle"])
        self.assertEqual(checks[0]["question"]["instructions"],
                         "The image shows a dropdown menu below the Account button.")
        self.assertEqual(checks[1]["question"]["instructions"],
                         "Image 2 shows an open menu that image 1 does not.")
        self.assertEqual(checks[2]["question"]["type"], "choice")
        self.assertEqual({r["id"] for r in rejected}, {"bad_expect", "needs_two"})

    def test_a_choice_check_is_graded_against_expect(self):
        import copy
        checks = [{"id": "toggle", "shape": "which", "list": "control_state", "x": "the Dark mode toggle",
                   "expect": "on", "at": "after:click_account"}]

        def judge(state, questions, **kw):
            return {"answers": {"toggle": {"choice": "off", "confidence": 0.96,
                                           "probabilities": {"off": 0.96, "on": 0.04}}},
                    "provider": "clef", "model": "clef",
                    "thresholds": typed_judge.thresholds("frame_check", "clef")}
        report = copy.deepcopy(self.report)
        args = self._args("flag", checks)
        visual_qa.apply_frame_judges(
            report, "pass", [], self.tmp, args, llm_judge=lambda r, o, a: dict(self.LLM["confirms"]),
            checks_fn=lambda rep, c, rj, m, w: visual_qa.run_visual_checks(rep, c, rj, m, w, judge),
            shadow_log=lambda e: None)
        (row,) = report["typedChecks"]["checks"]
        self.assertEqual((row["answer"], row["passed"]), ("off", False))
        self.assertIn("judge said off", report["findings"][0]["message"])

    def test_cases_mode_still_runs_the_checks_about_the_page(self):
        """Cases mode replaces the battery, not the --checks about the page."""
        from types import SimpleNamespace
        png = typed_judge.solid_png((200, 30, 30), size=200)

        class Page:
            def goto(self, *a, **k): pass
            def wait_for_timeout(self, ms): pass
            def close(self): pass
            def screenshot(self, path, **kw):
                Path(path).write_bytes(png)
            def evaluate(self, js, arg=None):
                return {"#hero": {"x": 10, "y": 10, "width": 50, "height": 40}}
        asked = []

        def judge(state, questions, **kw):
            asked.append(kw["images"])
            return {"answers": {"hero": {"noul": 0.97}}, "provider": "clef", "model": "clef",
                    "thresholds": typed_judge.thresholds("frame_check", "clef")}
        checks = Path(self.tmp) / "checks.json"
        checks.write_text(json.dumps([{"id": "hero", "shape": "shows", "x": "a red delivery van",
                                       "at": "page", "selector": "#hero"}]))
        args = SimpleNamespace(checks=str(checks), typed_judge="shadow", viewport=(200, 200))
        block = visual_qa.typed_checks_on_page(SimpleNamespace(new_page=Page), "file:///x", args, 0,
                                               self.tmp, judge)
        self.assertEqual(block["summary"]["confidentPass"], 1)
        self.assertIsInstance(asked[0][0], bytes, "cropped to the image, not the frame")

    def test_one_call_per_screenshot_or_crop_with_all_its_criteria(self):
        calls = []
        checks = [
            {"id": "menu_open", "shape": "shows", "x": "a dropdown menu", "at": "after:click_account",
             "selector": "#menu"},
            {"id": "menu_items", "shape": "shows", "x": "an item labelled Sign out",
             "at": "after:click_account", "selector": "#menu"},
            {"id": "page_title", "shape": "shows", "x": "the heading Account settings",
             "at": "after:click_account"},
        ]
        _v, _r, report, _l = self._run("pass", "confirms", "pass", "shadow", calls, checks)
        self.assertEqual(len(calls), 2, "the two #menu criteria share one crop and one call")
        sizes = sorted(len(q) for _s, q, _kw in calls)
        self.assertEqual(sizes, [1, 2])
        self.assertEqual(report["typedChecks"]["requests"], 2)

    def test_criteria_steps_and_the_region_drill_run_on_their_own_pass(self):
        """Criteria steps click on a FRESH page after the main QA, so they can
        never move its verdict. Nothing is explored. Code only scopes (the
        region tree); the judge judges: it scores each numbered part, the
        drill goes into what it flags, and the flagged element is reported
        with what code measured there as evidence."""
        from types import SimpleNamespace
        png = typed_judge.solid_png((30, 120, 200), size=200)
        clicked = []
        box = lambda y: {"x": 10, "y": y, "width": 150, "height": 20}
        tree = {"nodes": [
            {"i": 0, "parent": None, "depth": 0, "sel": "#grid", "box": {"x": 0, "y": 0, "width": 180, "height": 90},
             "label": "Data grid", "say": "the table", "kids": [1, 2], "ev": {"code": "<table id=grid>"}},
            {"i": 1, "parent": 0, "depth": 1, "sel": "#grid > tr:nth-of-type(1)", "box": box(10), "label": "tr row 1",
             "say": "the table row for 'Aaron Tan'", "kids": [3], "ev": {"code": "<tr>"}},
            {"i": 2, "parent": 0, "depth": 1, "sel": "#grid > tr:nth-of-type(2)", "box": box(40), "label": "tr row 2",
             "say": "the table row for 'Aaron Tan'", "kids": [], "ev": {"code": "<tr>"}},
            {"i": 3, "parent": 1, "depth": 2, "sel": "#grid > tr:nth-of-type(1) > td:nth-of-type(5)", "box": box(10),
             "label": 'fm fail "No discount applied"', "say": "the text 'No discount applied'", "kids": [], "ev": {"code": "<span class=fm-fail>"}}],
            "scoped": True, "impact": {"changed": 2, "moved": 9, "root": "#grid"}}
        measured = [{"kind": "covered", "selector": "#grid > tr:nth-of-type(1) > td:nth-of-type(5)",
                     "measured": "it and the next cell overlap by 24x18px"},
                    {"kind": "cut-off", "selector": "#elsewhere", "measured": "never flagged by the judge"}]

        class Page:
            def goto(self, *a, **k): pass
            def wait_for_timeout(self, ms): pass
            def close(self): pass
            def screenshot(self, path, **kw):
                Path(path).write_bytes(png)
            def click(self, sel, **kw):
                clicked.append(sel)
            def evaluate(self, js, arg=None):
                if js == visual_qa._SCREEN_SIG_JS:
                    return "screen after %d clicks" % len(clicked)
                if js == visual_qa._REGIONS_JS:
                    return json.loads(json.dumps(tree))
                if js == visual_qa._DEFECTS_JS:
                    return {"defects": measured, "scoped": True, "impact": None}
                return {s: box(10) for s in arg} if isinstance(arg, list) else {}
            def locator(self, sel):
                class Loc:
                    first = None
                    def screenshot(self, path, **kw): Path(path).write_bytes(png)
                loc = Loc()
                loc.first = loc
                return loc

        checks_file = Path(self.tmp) / "criteria.json"
        checks_file.write_text(json.dumps([
            {"id": "org_field", "shape": "shows", "x": "a text field for the sponsoring organisation",
             "at": "after:pick_yes", "selector": "#orgFollowUp"}]))
        steps_file = Path(self.tmp) / "steps.json"
        steps_file.write_text(json.dumps({"steps": [{"label": "pick_yes", "type": "click",
                                                     "selector": "#sponsorYes"}]}))
        args = SimpleNamespace(checks=str(checks_file), typed_steps=str(steps_file), typed_judge="flag",
                               viewport=(200, 200), typed_elements="page")
        visual_qa.prepare_typed(args)
        asked = []

        def judge(state, questions, **kw):
            asked.append(questions)
            # The judge flags row 1 at the top, then the cell inside it.
            out = {q: {"noul": 0.9 if q.endswith("__box_1") else 0.1} for q in questions}
            out.update({q: {"noul": 0.97} for q in questions if not q.startswith("s")})
            return {"answers": out, "provider": "clef", "model": "clef",
                    "thresholds": typed_judge.thresholds("frame_check", "clef")}
        block = visual_qa.typed_checks_on_page(SimpleNamespace(new_page=Page), "file:///x", args, 0,
                                               self.tmp, judge)
        self.assertEqual(clicked, ["#sponsorYes"], "the criteria step, and no exploration")
        drill = [q for q in asked if any(k.endswith("__layout") for k in q)]
        self.assertEqual(len(drill), 4, "the grid and row 1, on both screens")
        # Nothing is drawn on the crop: each part is named by what it is and what it says,
        # and two parts with one name are told apart by where they sit.
        self.assertIn("The table row for 'Aaron Tan' (the first of them from the top) has a visual defect",
                      drill[0]["s0_r0__box_1"]["instructions"])
        self.assertIn("the parts of the table sit", drill[0]["s0_r0__layout"]["instructions"])
        self.assertNotIn("numbered", json.dumps(drill))
        crops = [im for c in block["calls"] for im in c["images"] if "drill" in str(im.get("path"))]
        self.assertTrue(crops and all(im["oneColour"] == 1.0 for im in crops), "the crop is sent unmarked")
        (f,) = block["findings"]
        self.assertEqual((f["kind"], f["count"], f["label"]), ("element", 2, 'fm fail "No discount applied"'),
                         "the same flag on the page and on the step's screen is one finding")
        self.assertTrue(f["asked"].startswith("The text 'No discount applied' has a visual defect"),
                        "a finding carries the sentence the judge scored")
        self.assertEqual(f["measured"], ["it and the next cell overlap by 24x18px"],
                         "what code measured rides as evidence")
        self.assertNotIn("never flagged by the judge", json.dumps(block["findings"]),
                         "code only scopes: a measurement the judge did not flag is not a finding")

    def test_a_long_list_is_read_in_short_runs_and_unsure_rows_on_their_own(self):
        """On a crop of 8 look-alike rows the judge left most truncated rows
        unsure (0.2-0.5); on 4 rows it flagged more, and on a row's own crop
        it named the cut cell (sample-portal, 2026-10-15). A long list's runs are
        read short when the share pays for them twice; a row of a run the
        judge is unsure of is looked at on its own, and only what that look
        flags is reported."""
        png = Path(self.tmp) / "screen.png"
        png.write_bytes(typed_judge.solid_png((240, 240, 240), size=1800))
        nodes = [{"i": 0, "parent": None, "depth": 0, "sel": "#rows", "label": "tbody", "say": "the table body",
                  "box": {"x": 0, "y": 0, "width": 400, "height": 1700}, "kids": [], "ev": None}]

        def add(n):
            n.update(i=len(nodes), ev=None)
            nodes.append(n)
            return n["i"]
        row = lambda r: {"x": 0, "y": 100 * r, "width": 400, "height": 100}
        rows = []
        for r in range(16):
            cell = add({"parent": None, "depth": 3, "sel": "#c%d" % r, "box": row(r), "label": "td",
                        "say": "the text 'cell %d'" % r, "kids": []})
            rows.append(add({"parent": None, "depth": 2, "sel": "#r%d" % r, "box": row(r), "label": "tr %d" % r,
                             "say": "the table row for 'Row %d'" % r, "kids": [cell]}))
        for c in range(4):
            part = rows[4 * c:4 * c + 4]
            run = lambda ids: {"parent": 0, "depth": 1, "sel": "#run%d" % ids[0], "kids": list(ids),
                               "box": dict(row(4 * c), height=100 * len(ids)), "label": "items", "say": "the rows",
                               "group": ["a", "b"]}
            short = [add(run(part[:2])), add(run(part[2:]))]
            nodes[0]["kids"].append(add(dict(run(part), short=short)))
        asked = []

        def judge(state, questions, **kw):
            asked.append(questions)
            say = lambda q: q["instructions"]
            # Rows 1 and 2 leave the judge unsure; on its own crop it flags row 1's cell.
            return {"answers": {k: {"noul": 0.35 if ("'Row 1'" in say(q) or "'Row 2'" in say(q)) else
                                        0.9 if "'cell 1'" in say(q) else 0.05} for k, q in questions.items()},
                    "provider": "clef", "model": "clef", "thresholds": typed_judge.thresholds("frame_check", "clef")}
        screen = {"n": 0, "label": "the page", "path": str(png), "regions": {"nodes": nodes}, "measured": []}
        named = lambda q: sorted(re.findall(r"'(Row \d+)'", json.dumps(q)))
        for budget, per_call in ((60, 2), (12, 4)):
            del asked[:]
            old, visual_qa.MAX_DRILL_CALLS = visual_qa.MAX_DRILL_CALLS, budget
            try:
                calls = visual_qa.JudgeCalls(judge, typed_judge, 400, "drill")
                findings = visual_qa.region_drill([json.loads(json.dumps(screen))], calls, 400)
            finally:
                visual_qa.MAX_DRILL_CALLS = old
            runs = [q for q in asked if len(named(q)) > 1]
            self.assertEqual({len(named(q)) for q in runs}, {per_call},
                             "short runs at a %d-call share" % budget if per_call == 2 else "long runs when short ones do not fit")
            alone = [named(q) for q in asked if any("'cell" in json.dumps(v) for v in q.values())]
            self.assertEqual(alone, [["Row 1"], ["Row 2"]], "rows 1 and 2, each on its own crop")
            self.assertEqual([(f["kind"], f["selector"]) for f in findings], [("element", "#c1")],
                             "only what the closer look flags is reported")

    def test_every_named_state_is_captured_even_when_its_headings_match(self):
        """Edit and read-only of one tab show the same headings: the screen
        signature took them for one screen and two of three named states were
        never checked (sample-portal, 2026-10-14)."""
        from types import SimpleNamespace
        png = typed_judge.solid_png((200, 200, 200), size=50)

        class Page:
            def goto(self, *a, **k): pass
            def wait_for_timeout(self, ms): pass
            def close(self): pass
            def click(self, sel, **kw): pass
            def screenshot(self, path, **kw): Path(path).write_bytes(png)
            def evaluate(self, js, arg=None):
                if js == visual_qa._SCREEN_SIG_JS:
                    return "/x|H1:Scheme version"
                if js == visual_qa._REGIONS_JS:
                    return {"nodes": [], "scoped": False, "impact": None}
                return {"defects": [], "scoped": False, "impact": None} if js == visual_qa._DEFECTS_JS else {}
        scope = {"states": [{"label": s, "query": "v=%d" % i, "steps": [{"type": "click", "selector": "#tab"}]}
                            for i, s in enumerate(("edit", "overridden", "read-only"))]}
        tp = visual_qa.typed_capture_pass(SimpleNamespace(new_page=Page), "file:///x", 0, self.tmp, [], [],
                                          what="page", scope=scope)
        self.assertEqual([sc["label"] for sc in tp["screens"]], ["the page", "edit", "overridden", "read-only"])

    def test_unrecognised_elements_are_found_on_the_rendered_page(self):
        """Most screens are drawn by JavaScript: the HTML file is a shell. What
        the design system does not recognise is found in the browser, after
        render; elements written with DS classes are not listed at all."""
        try:
            from playwright.sync_api import sync_playwright
        except Exception:
            self.skipTest("Playwright not installed")
        root = Path(self.tmp) / "render"
        (root / "design-systems" / "x").mkdir(parents=True)
        (root / "design-systems" / "x" / "styles.css").write_text(
            ".card{border:1px solid #ccc;border-radius:8px;padding:12px}"
            ".modal{background:#fff;border:1px solid #000}")
        (root / "app").mkdir()
        page_html = root / "app" / "p.html"
        page_html.write_text(
            '<link rel="stylesheet" href="../design-systems/x/styles.css">'
            "<style>.promo{background:#fee;border:2px solid #f00;border-radius:12px}"
            ".card .title{border-bottom:1px solid #eee}</style>"
            '<div id="root"></div><div class="card">ds card</div>'
            '<div class="modal" style="display:none">closed</div>'
            '<span style="border:1px solid #999;border-radius:99px;padding:2px 6px">tag</span>'
            "<script>document.getElementById('root').innerHTML="
            "'<div class=\"promo\">made by JS</div>'</script>")
        plan = {"dsPath": "/design-systems/x/", "dsClasses": ["card", "modal", "title"],
                "componentRoots": ["card", "modal"],
                "components": [{"cls": "card", "title": "Card"}, {"cls": "modal", "title": "Modal"}]}
        with sync_playwright() as pw:
            browser, _label = visual_qa.launch_browser(pw)
            page = browser.new_page()
            page.goto(page_html.as_uri())
            found = visual_qa.detect_off_system(page, plan)
            scoped = visual_qa.detect_off_system(page, dict(plan, changed=["#root"]))
            browser.close()
        sources = sorted(u["source"] for u in found["off"])
        self.assertEqual(sources, ["<style> .promo", "inline style on <span>"],
                         "the JS-made .promo is found; DS rules and DS-class selectors are not")
        self.assertNotIn("comps", found, "DS components are correct by construction: not listed")
        self.assertEqual([u["source"] for u in scoped["off"]], ["<style> .promo"],
                         "with a scope, only what the change reaches")

    def test_code_measures_evidence_only_where_the_change_reaches(self):
        """The evidence the page QA's findings carry. Impact is measured: the changed elements are hidden for a moment and
        whatever moves inside its container or changes size with them is in
        scope. A text running past its cell over the next one is covered, a
        clamped text is cut off, a wide table in a scroller is not, and like
        parts with one odd gap sit unevenly. The same defects elsewhere on the
        page are not looked at."""
        try:
            from playwright.sync_api import sync_playwright
        except Exception:
            self.skipTest("Playwright not installed")
        page_html = Path(self.tmp) / "defects.html"
        block = ('<div class="%s" style="display:flex;width:300px">'
                 '<div class="c" style="flex:1 1 0;min-width:0"><span style="white-space:nowrap">No discount applied at all</span></div>'
                 '<div class="c" style="flex:1 1 0;min-width:0"><span style="background:#fff;position:relative">Next cell</span></div>'
                 '<div class="c new" style="flex:1 1 0;min-width:0">Discount</div></div>')
        page_html.write_text(
            '<body style="margin:0;font:16px sans-serif">' + block % "row changed-area" +
            '<p class="clamp" style="width:120px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
            'A long reference that does not fit</p>'
            '<div style="overflow-x:auto;width:200px"><div style="width:600px">wide but scrollable</div></div>'
            '<ul style="list-style:none;margin:0;padding:0"><li class="i" style="margin-bottom:8px">a</li>'
            '<li class="i" style="margin-bottom:8px">b</li><li class="i" style="margin-bottom:30px">c</li>'
            '<li class="i">d</li></ul>' + block % "row elsewhere" + '</body>')
        with sync_playwright() as pw:
            browser, _label = visual_qa.launch_browser(pw)
            page = browser.new_page(viewport={"width": 800, "height": 900})
            page.goto(page_html.as_uri())
            everywhere = visual_qa.detect_defects(page, {})
            scoped = visual_qa.detect_defects(page, {"changed": [".changed-area .new"]})
            nothing = visual_qa.detect_defects(page, {"changed": [".not-on-this-screen"]})
            browser.close()
        kinds = sorted(d["kind"] for d in everywhere["defects"])
        self.assertEqual(kinds, ["covered", "covered", "cut-off", "uneven-gaps"],
                         "both rows' overlaps, the clamp, the odd gap; never the scroller")
        cov = next(d for d in everywhere["defects"] if d["kind"] == "covered")
        self.assertIn("overlap by", cov["measured"])
        self.assertEqual([d["kind"] for d in scoped["defects"]], ["covered"],
                         "only the row the change sits in")
        self.assertTrue(scoped["scoped"] and scoped["impact"]["changed"] == 1)
        self.assertEqual((nothing["defects"], nothing["impact"]), ([], None),
                         "a screen the change is not on is not checked")

    def test_the_gallery_example_matches_the_page_element_state(self):
        """A checked gallery checkbox against an unchecked one on the page is a
        state difference, not a style one (Clef said "not the same" at 0.98
        on exactly that): the gallery example is picked (or, for a native
        checkbox, set) to match, and a state the gallery cannot show is not
        asked. A part's variant is its root's: the title inside
        .blank-slate--noresults is the noresults title."""
        try:
            from playwright.sync_api import sync_playwright
        except Exception:
            self.skipTest("Playwright not installed")
        gallery = Path(self.tmp) / "gallery.html"
        gallery.write_text('<input type="checkbox" class="checkbox" checked>'
                           '<span class="chip is-active">active chip</span>'
                           '<div class="blank-slate"><div class="blank-slate__title">plain</div></div>'
                           '<div class="blank-slate blank-slate--noresults" id="nr">'
                           '<div class="blank-slate__title">none found</div></div>')
        with sync_playwright() as pw:
            browser, _label = visual_qa.launch_browser(pw)
            g = browser.new_page()
            g.goto(gallery.as_uri())
            box = g.evaluate(visual_qa._GALLERY_PICK_JS, ["checkbox", "state-unchecked"])
            still = g.evaluate("document.querySelector('.checkbox').checked")
            chip = g.evaluate(visual_qa._GALLERY_PICK_JS, ["chip"])
            title = g.evaluate(visual_qa._GALLERY_PICK_JS, ["blank-slate__title", "blank-slate--noresults"])
            browser.close()
        self.assertTrue(box["set"] and box["exact"], "the gallery checkbox is unchecked to match")
        self.assertFalse(still)
        self.assertEqual(chip, {"stateMismatch": True, "seen": ["active"]})
        self.assertTrue(title["exact"] and title["selector"].startswith("#nr"))

    def test_a_state_the_gallery_cannot_show_is_not_asked(self):
        report = {"typedPass": {"settled": {"path": self.report["idleFrames"][0]["path"],
                                            "boxes": {"#chip": {"x": 5, "y": 5, "width": 40, "height": 20}}},
                                "refs": {}, "refNotes": {"chip": "the design-system gallery shows no .chip "
                                                                 "in the state default (it shows: active), so the "
                                                                 "comparison was not asked"}}}
        checks, rejected = visual_qa.parse_checks([{"id": "chip", "shape": "pair", "x": "Chip component",
                                                    "at": "page", "compare": "ref:chip", "selector": "#chip"}])
        self.assertEqual(rejected, [])
        asked = []
        block = visual_qa.run_visual_checks(report, checks, [], "shadow", 200,
                                            lambda *a, **k: asked.append(a))
        (row,) = block["checks"]
        self.assertEqual(asked, [])
        self.assertEqual(row["status"], "no-capture")
        self.assertIn("gallery shows no .chip", row["message"])

    def test_the_ds_check_lists_without_a_judge_call_when_asked_to(self):
        """scope.list: the unrecognised elements only (one per rule and look,
        counted), no judge call. Without it the same run compares them
        (visual_qa.ds_compare), and a gallery that cannot be opened is said."""
        shot = Path(self.tmp) / "d.png"
        shot.write_bytes(typed_judge.solid_png((13, 70, 191), size=200))
        el = {"selector": "#role", "source": "<style> .fa-role__btn", "box": {"x": 10, "y": 10, "width": 80, "height": 30},
              "props": {"fill": "rgba(0, 0, 0, 0)"}, "ev": {"code": "<button class=\"fa-role__btn\">", "style": "radius 8px"}}
        screens = [{"n": 0, "label": "the page", "path": str(shot), "found": {"off": [el, dict(el, selector="#role2")]}}]
        asked = []
        out = visual_qa.element_pass(None, "ds", screens, {"gallery": "http://x/gallery.html"}, 0, self.tmp, 200,
                                     lambda *a, **k: asked.append(a), {"states": [], "list": True})
        self.assertEqual(asked, [])
        (u,) = out["unrecognised"]
        self.assertEqual((u["source"], u["count"], u["code"]), ("<style> .fa-role__btn", 2, "<button class=\"fa-role__btn\">"))
        self.assertIn("1 unrecognised element(s) listed", out["message"])
        self.assertEqual(out["scopeStatus"], "checked")
        out = visual_qa.element_pass(None, "ds", screens, {"gallery": "http://x/gallery.html"}, 0, self.tmp, 200,
                                     lambda *a, **k: asked.append(a), {"states": []})
        self.assertEqual(asked, [])
        self.assertEqual(len(out["unrecognised"]), 1)
        self.assertIn("gallery unavailable", out["message"])

    def test_a_scope_that_matches_nothing_says_not_checked(self):
        """A changed selector on no captured screen is NOT CHECKED, never "0
        findings": that read as a pass (sample-portal, 2026-10-20)."""
        shot = Path(self.tmp) / "n.png"
        shot.write_bytes(typed_judge.solid_png((200, 200, 200), size=50))
        miss = {"off": [], "scoped": True, "impact": None}
        hit = {"off": [], "scoped": True, "impact": {"changed": 1, "moved": 0, "root": "#pane"}}
        screens = [{"n": 0, "label": "the page", "path": str(shot), "found": dict(miss)},
                   {"n": 1, "label": "scheme", "path": str(shot), "found": dict(miss)}]
        out = visual_qa.element_pass(None, "ds", screens, {"gallery": "http://x/gallery.html"}, 0, self.tmp, 200,
                                     lambda *a, **k: None, {"changed": [".x"], "states": []})
        self.assertEqual((out["scopeStatus"], out["notChecked"]), ("not checked", ["the page", "scheme"]))
        self.assertTrue(out["message"].startswith("NOT CHECKED:"))
        screens[1]["found"] = dict(hit)
        out = visual_qa.element_pass(None, "ds", screens, {"gallery": "http://x/gallery.html"}, 0, self.tmp, 200,
                                     lambda *a, **k: None, {"changed": [".x"], "states": []})
        self.assertEqual((out["scopeStatus"], out["notChecked"]), ("partly checked", ["the page"]))
        self.assertFalse(out["message"].startswith("NOT CHECKED"))
        report = {"typedPass": {"elements": out}}
        block = visual_qa.run_visual_checks(report, [], [], "shadow", 200, lambda *a, **k: None)
        self.assertEqual((block["scopeStatus"], block["notChecked"]), ("partly checked", ["the page"]))

    def test_a_state_written_as_text_is_reported_not_dropped(self):
        from types import SimpleNamespace
        png = typed_judge.solid_png((200, 200, 200), size=50)

        class Page:
            def goto(self, *a, **k): pass
            def wait_for_timeout(self, ms): pass
            def close(self): pass
            def click(self, sel, **kw): raise RuntimeError("no element matches %s\nmore" % sel)
            def screenshot(self, path, **kw): Path(path).write_bytes(png)
            def evaluate(self, js, arg=None):
                if js == visual_qa._SCREEN_SIG_JS:
                    return "/x|H1:Assessment"
                return {"nodes": [], "scoped": False, "impact": None}
        scope = {"states": ['click [data-chip="scheme"]',
                            {"label": "open", "steps": [{"type": "click", "selector": "#chip"}]}]}
        tp = visual_qa.typed_capture_pass(SimpleNamespace(new_page=Page), "file:///x", 0, self.tmp, [], [],
                                          what="page", scope=scope)
        self.assertEqual(len(tp["scopeNotes"]), 2)
        self.assertIn("state 1 ignored", tp["scopeNotes"][0])
        self.assertTrue(tp["scopeNotes"][1].startswith("open: step"))
        self.assertIn("no element matches #chip", tp["scopeNotes"][1])

    def test_a_missing_element_is_reported_without_a_model_call(self):
        calls = []
        checks = [{"id": "menu_idle", "statement": "A dropdown menu is open.",
                   "at": "idle:start", "selector": "#menu"}]
        _v, _r, report, _l = self._run("pass", "confirms", "pass", "flag", calls, checks)
        self.assertEqual(calls, [])
        self.assertEqual(report["typedChecks"]["checks"][0]["status"], "element-missing")
        self.assertEqual([f["check"] for f in report["findings"]], ["menu_idle"])

    def test_no_checks_means_no_typed_question(self):
        calls = []
        _v, _r, report, _l = self._run("pass", "confirms", "pass", "flag", calls, [])
        self.assertEqual(calls, [])
        self.assertNotIn("typedChecks", report)

    def test_checks_run_without_any_judge_prose(self):
        import copy
        report = copy.deepcopy(self.report)
        args = self._args("shadow")
        args.judge = None
        v = visual_qa.apply_frame_judges(
            report, "pass", [], self.tmp, args,
            checks_fn=lambda rep, c, rj, m, w: visual_qa.run_visual_checks(rep, c, rj, m, w, self._judge("pass")),
            shadow_log=lambda e: None)
        self.assertEqual(v, "pass")
        self.assertEqual(report["typedChecks"]["summary"]["confidentPass"], 2)
        self.assertNotIn("judge", report)

    # Posture ------------------------------------------------------------------

    def test_shadow_changes_nothing(self):
        for pixel in self.PIXEL:
            for llm in self.LLM:
                for typed in self.TYPED:
                    off = self._run(pixel, llm, typed, None)
                    shadow = self._run(pixel, llm, typed, "shadow")
                    case = (pixel, llm, typed)
                    self.assertEqual(shadow[0], off[0], case)
                    self.assertEqual(visual_qa.exit_code(shadow[0]), visual_qa.exit_code(off[0]), case)
                    self.assertEqual(shadow[1], off[1], case)
                    self.assertEqual(shadow[2]["judge"].get("ok"), off[2]["judge"].get("ok"), case)
                    self.assertNotIn("findings", shadow[2], case)
                    self.assertIn("typedChecks", shadow[2], case)

    def test_flag_adds_findings_and_nothing_else(self):
        for pixel in self.PIXEL:
            for llm in self.LLM:
                for typed in self.TYPED:
                    off = self._run(pixel, llm, typed, None)
                    flag = self._run(pixel, llm, typed, "flag")
                    case = (pixel, llm, typed)
                    self.assertEqual(flag[0], off[0], case)
                    self.assertEqual(flag[1], off[1], case)
                    findings = flag[2].get("findings") or []
                    self.assertEqual(len(findings), 2 if typed == "fail" else 0, case)
                    self.assertTrue(all(f["rule"] == "typed-judge" for f in findings))

    def test_answers_are_logged_unpaired_for_labelling(self):
        """The LLM frame judge answers a different question (the whole prose
        effect), so a check is never logged as agreeing or disagreeing with it."""
        _v, _r, _report, logged = self._run("pass", "confirms", "fail", "shadow")
        self.assertEqual(len(logged), 2)
        self.assertTrue(all(e["llmOk"] is None and e["kind"] == "frame_check" for e in logged))

    def test_only_a_calibrated_trust_pass_on_every_check_in_flag_mode_skips_the_llm(self):
        def trusted(state, questions, **kw):
            qid = next(iter(questions))
            th = dict(typed_judge.thresholds("frame_check", "clef"), trustPass=True)
            return {"answers": {qid: {"type": "noul", "noul": 0.99}},
                    "provider": "clef", "model": "clef", "thresholds": th}
        for mode, expect_calls in (("shadow", 1), ("flag", 0)):
            calls = []

            def llm(r, o, a):
                calls.append(1)
                return dict(self.LLM["confirms"])
            import copy
            report = copy.deepcopy(self.report)
            verdict = visual_qa.apply_frame_judges(
                report, "pass", [], self.tmp, self._args(mode), llm_judge=llm,
                checks_fn=lambda rep, c, rj, m, w: visual_qa.run_visual_checks(rep, c, rj, m, w, trusted),
                shadow_log=lambda e: None)
            self.assertEqual(len(calls), expect_calls, mode)
            self.assertEqual(verdict, "pass")


if __name__ == "__main__":
    unittest.main()

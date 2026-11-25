"""Component design system tooling: editor/tools/ds/{ds_model,ds_page,ds_check,build_ds}.py.

Runs against the fixture DS in editor/tools/ds/fixtures/mini-project and against
broken temp copies of it. The browser side lives in test-component-ds-runtime.cjs.
"""

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "ds")
sys.path.insert(0, os.path.abspath(TOOLS))

import build_ds  # noqa: E402
import ds_check  # noqa: E402
import ds_model  # noqa: E402

PROJECT = os.path.join(os.path.abspath(TOOLS), "fixtures", "mini-project")
DS_DIR = os.path.join(PROJECT, "design-systems", "mini")


def codes(findings, level=None):
    return sorted(set(f.code for f in findings if level is None or f.level == level))


class FixtureBuilds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds, wrote = build_ds.build(DS_DIR)
        assert wrote

    def test_clean(self):
        self.assertEqual([f.fmt() for f in self.ds.findings if f.level != "info"], [])

    def test_outputs(self):
        for f in ("ds.css", "ds-runtime.js", "manifest.json", "CATALOG.md", "gallery.html"):
            self.assertTrue(os.path.isfile(os.path.join(DS_DIR, "build", f)), f)

    def test_css_order(self):
        css = open(os.path.join(DS_DIR, "build", "ds.css")).read()
        self.assertNotIn("@layer", css, "one plain stylesheet: specificity + order like a hand-written file")
        order = [css.index(m) for m in ("tokens/tokens.css", "foundations/base.css", "components/stack/style.css",
                                        "components/button/style.css", "components/card/style.css", "shells/app/style.css", "themes/dark.css")]
        self.assertEqual(order, sorted(order), "tokens, foundations, blocks by layer rank, themes")
        # contains comes first: button (atom) contains icon (atom)
        self.assertLess(css.index("components/icon/style.css"), css.index("components/button/style.css"))
        # a parent's context rule lands after the child it styles: card contains button
        self.assertLess(css.index(".btn--primary {"), css.index(".card__actions .btn {"))

    def test_runtime_payload_is_script_safe(self):
        js = open(os.path.join(DS_DIR, "build", "ds-runtime.js")).read()
        self.assertIn("DS.__load(", js)
        self.assertIn('DS.behavior("filter-chip"', js)
        self.assertIn('DS.service("toast"', js)
        self.assertTrue(js.rstrip().endswith("DS.__boot();"))
        payload = js[js.index("DS.__load(") + len("DS.__load("):]
        self.assertNotIn("</script", payload.lower())

    def test_catalog_signatures(self):
        cat = open(os.path.join(DS_DIR, "build", "CATALOG.md")).read()
        self.assertIn("<ds-filter-chip label! count:number size:m|s=m>", cat)
        self.assertIn("<ds-card title> slots: default(any), actions(button)", cat)
        self.assertIn("Replaces <select>.", cat)
        self.assertIn("`DS.toast` Toast messages.", cat)
        self.assertIn("## Icons (2; styles: filled, outline; default filled)", cat)

    def test_manifest(self):
        man = json.load(open(os.path.join(DS_DIR, "build", "manifest.json")))
        self.assertEqual(man["blocks"]["button"]["rootClass"], "btn")
        self.assertEqual(man["blocks"]["filter-bar"]["kind"], "patterns")
        self.assertIn("edit", man["icons"]["outline"])
        self.assertNotIn("fill=", man["icons"]["filled"]["edit"]["b"], "icon colour comes from currentColor")


class PageChecks(unittest.TestCase):
    def test_class_roots_catch_hand_built_parts(self):
        tmp = tempfile.mkdtemp()
        try:
            proj = os.path.join(tmp, "p")
            shutil.copytree(PROJECT, proj, ignore=shutil.ignore_patterns("build"))
            d = os.path.join(proj, "design-systems", "mini", "components", "select", "component.json")
            spec = json.load(open(d)); spec["classRoots"] = ["select-panel"]; json.dump(spec, open(d, "w"))
            page = os.path.join(proj, "source", "main", "x.html")
            open(page, "w").write('<link rel="stylesheet" href="../../design-systems/mini/build/ds.css">'
                                  '<script src="../../design-systems/mini/build/ds-runtime.js"></script>'
                                  '<div class="select-panel">hand</div>')
            ds, fs = ds_check.run(pages=[page])
            self.assertIn("hand-built-block", codes(fs, "error"))
        finally:
            shutil.rmtree(tmp)


    def test_good_page(self):
        ds, fs = ds_check.run(pages=[os.path.join(PROJECT, "source", "main", "index.html")])
        self.assertIsNotNone(ds)
        self.assertEqual(codes(fs, "error"), [])
        self.assertEqual(codes(fs, "info"), ["ds-custom"])

    def test_bad_page(self):
        ds, fs = ds_check.run(pages=[os.path.join(PROJECT, "source", "main", "bad.html")])
        self.assertEqual(codes(fs, "error"), sorted([
            "bad-enum", "bad-prop-type", "custom-without-reason", "hand-built-block", "inline-style-on-block",
            "missing-required", "missing-runtime", "page-css-touches-ds", "raw-replaced-element",
            "slot-not-allowed", "unknown-block", "unknown-prop"]))
        self.assertEqual(codes(fs, "warn"), ["hand-built-in-js", "raw-replaced-in-js", "unknown-token"])

    def test_features_page_clean(self):
        ds, fs = ds_check.run(pages=[os.path.join(PROJECT, "source", "main", "features.html")])
        self.assertEqual([f.fmt() for f in fs if f.level != "info"], [])

    def test_part_and_template_slot_errors(self):
        tmp = tempfile.mkdtemp()
        try:
            page = os.path.join(PROJECT, "source", "main", "_tmp_parts.html")
            open(page, "w").write('<link rel="stylesheet" href="../../design-systems/mini/build/ds.css">'
                                  '<script src="../../design-systems/mini/build/ds-runtime.js"></script>'
                                  '<ds-input-affix nope:id="x" input:style="color:red" input:onclick="go()"></ds-input-affix>'
                                  '<ds-table columns="A"><template slot="body"><tr><td>x</td></tr></template></ds-table>'
                                  '<ds-select options=\'["a", "b,c"]\'></ds-select><ds-select options="[broken"></ds-select>')
            ds, fs = ds_check.run(pages=[page])
            got = codes(fs, "error")
            self.assertNotIn("reserved-id", codes(fs))
            self.assertIn("unknown-part", got)
            self.assertIn("slot-not-allowed", got)
            self.assertIn("bad-prop-type", got)
            self.assertIn("bad-part-attr", got, "inline style on a part is an error, like on a block")
            self.assertEqual(sum(1 for f in fs if f.code == "bad-part-attr"), 1, "on* handlers are allowed on a part")
        finally:
            os.remove(page)
            shutil.rmtree(tmp)

    def test_own_classes_only_inside_the_slot(self):
        page = os.path.join(PROJECT, "source", "main", "_tmp_own.html")
        try:
            open(page, "w").write('<link rel="stylesheet" href="../../design-systems/mini/build/ds.css">'
                                  '<script src="../../design-systems/mini/build/ds-runtime.js"></script>'
                                  '<ds-table columns="A"><template slot="rows"><tr><td class="tbl__cell">ok</td></tr></template></ds-table>'
                                  '<div class="tbl__cell">outside</div>')
            ds, fs = ds_check.run(pages=[page])
            self.assertEqual(sum(1 for f in fs if f.code == "hand-built-block"), 1)
        finally:
            os.remove(page)

    def test_reserved_id_prefix(self):
        page = os.path.join(PROJECT, "source", "main", "_tmp_ids.html")
        try:
            open(page, "w").write('<link rel="stylesheet" href="../../design-systems/mini/build/ds.css">'
                                  '<script src="../../design-systems/mini/build/ds-runtime.js"></script>'
                                  '<ds-button label="x" id="ds-mine"></ds-button><p id="ds-p">x</p>')
            ds, fs = ds_check.run(pages=[page])
            self.assertEqual(sum(1 for f in fs if f.code == "reserved-id"), 2)
        finally:
            os.remove(page)

    def test_resolution_from_page_link(self):
        self.assertEqual(os.path.normpath(ds_check.resolve_ds_dir(os.path.join(PROJECT, "source", "main", "index.html"))), os.path.normpath(DS_DIR))

    def test_cli_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ds_check.main(["--page", os.path.join(PROJECT, "source", "main", "index.html")]), 0)
            self.assertEqual(ds_check.main(["--page", os.path.join(PROJECT, "source", "main", "bad.html"), "--json"]), 1)

    def test_document_ds_is_skipped(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, "design-systems", "doc"))
            json.dump({"id": "doc"}, open(os.path.join(tmp, "design-systems", "doc", "meta.json"), "w"))
            os.makedirs(os.path.join(tmp, "source", "main"))
            page = os.path.join(tmp, "source", "main", "a.html")
            open(page, "w").write("<p>hi</p>")
            ds, reason = ds_check.run(pages=[page])
            self.assertIsNone(ds)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ds_check.main(["--page", page]), 2)
        finally:
            shutil.rmtree(tmp)


class BrokenDS(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ds_dir = os.path.join(self.tmp, "mini")
        shutil.copytree(DS_DIR, self.ds_dir, ignore=shutil.ignore_patterns("build"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def put(self, rel, text):
        with open(os.path.join(self.ds_dir, rel), "w") as f:
            f.write(text)

    def edit_json(self, rel, fn):
        p = os.path.join(self.ds_dir, rel)
        d = json.load(open(p))
        fn(d)
        json.dump(d, open(p, "w"))

    def found(self):
        return codes(ds_model.load(self.ds_dir).findings, "error")

    def test_template_errors(self):
        self.put("components/stack/template.html", '<div class="stack">{{#if gap}}<ds-slot></ds-slot></div>')
        self.assertIn("template-error", self.found())

    def test_unknown_template_name(self):
        self.put("components/stack/template.html", '<div class="stack stack--{{gapp}}"><ds-slot></ds-slot></div>')
        self.assertIn("template-unknown-name", self.found())

    def test_multi_root(self):
        self.put("components/stack/template.html", '<div class="stack"><ds-slot></ds-slot></div><div></div>')
        self.assertIn("template-not-single-root", self.found())

    def test_schema(self):
        self.edit_json("components/stack/component.json", lambda d: d.update({"colour": "red"}))
        self.assertIn("schema-invalid", self.found())

    def test_duplicate_root_class(self):
        self.edit_json("components/select/component.json", lambda d: d.update({"rootClass": "btn"}))
        self.assertIn("duplicate-root-class", self.found())

    def test_tokens_and_literals(self):
        self.put("components/stack/style.css", ".stack { gap: var(--space-9); color: #ff0000; }\n")
        f = self.found()
        self.assertIn("token-undefined", f)
        self.assertIn("raw-value-in-block-css", f)

    def test_slot_mismatch(self):
        self.put("components/stack/template.html", '<div class="stack stack--{{gap}}"></div>')
        self.assertIn("schema-invalid", self.found())

    def test_behavior_name(self):
        self.put("components/filter-chip/behavior.js", 'DS.behavior("chip", {});\n')
        self.assertIn("behavior-name", self.found())

    def test_template_hand_builds_other_block(self):
        # card does not list filter-chip in `contains`, so it may not write its classes
        self.put("components/card/template.html", '<section class="card"><span class="filter-chip">x</span><ds-stack><ds-slot></ds-slot></ds-stack><ds-slot name="actions"></ds-slot></section>')
        self.assertIn("hand-built-block", self.found())

    def test_template_may_use_raw_replaced_elements(self):
        # filter-chip's root is a raw <button> while ds-button replaces <button>: allowed in DS code
        self.assertNotIn("raw-replaced-element", self.found())

    def test_css_outside_block_warns(self):
        self.put("components/stack/style.css", ".stack--s { gap: var(--space-2); }\n.stack .btn { margin: 0; }\n")
        fs = ds_model.load(self.ds_dir).findings
        self.assertIn("css-outside-block", codes(fs, "warn"))

    def test_keyboard_contract(self):
        # a role whose pattern needs keys declares them, and declared keys need a behavior to answer them
        self.put("components/stack/template.html", '<div class="stack stack--{{gap}}" role="menu"><ds-slot></ds-slot></div>')
        self.assertIn("keyboard-contract-missing", codes(ds_model.load(self.ds_dir).findings, "warn"))
        self.edit_json("components/stack/component.json", lambda d: d.update({"keyboard": {"ArrowDown": "Next item."}}))
        fs = ds_model.load(self.ds_dir).findings
        self.assertNotIn("keyboard-contract-missing", codes(fs, "warn"))
        self.assertIn("keyboard-without-behavior", codes(fs, "error"))
        self.put("components/stack/behavior.js", 'DS.behavior("stack", {});\n')
        self.assertNotIn("keyboard-without-behavior", self.found())
        self.edit_json("components/stack/component.json", lambda d: d.update({"keyboard": ["ArrowDown"]}))
        self.assertIn("schema-invalid", self.found())

    def test_plain_roles_need_no_keyboard_contract(self):
        self.put("components/stack/template.html", '<div class="stack stack--{{gap}}" role="group"><ds-slot></ds-slot></div>')
        self.assertNotIn("keyboard-contract-missing", codes(ds_model.load(self.ds_dir).findings, "warn"))

    def test_motion_preset_must_exist(self):
        self.edit_json("components/card/component.json", lambda d: d.update({"motion": "rise"}))
        self.assertIn("motion-preset-unknown", self.found())
        self.put("foundations/motion.css", '@keyframes ds-rise-in{from{opacity:0;}}\n[data-ds-motion="rise"].is-entering{animation:ds-rise-in var(--motion-enter, 1ms) both;}\n')
        self.assertNotIn("motion-preset-unknown", self.found())
        man = build_ds.manifest(ds_model.load(self.ds_dir), "v")
        self.assertEqual(man["blocks"]["card"]["motion"], "rise")

    def test_motion_scale_bans_hand_written_timings(self):
        timed = ".stack { display: flex; transition: gap .2s ease; }\n"
        self.put("components/stack/style.css", timed)
        # a DS with no motion scale has nothing to point at
        self.assertNotIn("raw-motion-in-block-css", codes(ds_model.load(self.ds_dir).findings, "warn"))
        with open(os.path.join(self.ds_dir, "tokens", "tokens.css"), "a") as f:
            f.write("\n:root{--duration-fast:120ms;--ease-standard:cubic-bezier(.3,0,.3,1);--motion-state:var(--duration-fast) var(--ease-standard);}\n")
        self.assertIn("raw-motion-in-block-css", codes(ds_model.load(self.ds_dir).findings, "warn"))
        # token references, the reduced-motion policy and an endless loop are not hand-written timings
        self.put("components/stack/style.css", ".stack { transition: gap var(--motion-state); animation: turn 1s linear infinite; }\n"
                 "@media (prefers-reduced-motion: reduce) {\n  .stack { transition-duration: .01ms; }\n}\n")
        self.assertNotIn("raw-motion-in-block-css", codes(ds_model.load(self.ds_dir).findings, "warn"))
        # a style (themes/) sets the scale, so literals are its job
        self.put("themes/slow.css", '[data-theme="slow"]{--duration-fast:300ms;}\n[data-theme="slow"] .stack{transition:gap 300ms ease;}\n')
        self.assertNotIn("raw-motion-in-block-css", codes(ds_model.load(self.ds_dir).findings, "warn"))

    def test_contains_allows_composition_in_templates(self):
        # same-element composition (.card on a stat block's root) and part reuse
        os.makedirs(os.path.join(self.ds_dir, "components", "stat"))
        json.dump({"name": "stat", "layer": "molecule", "oneLine": "Number tile.", "rootClass": "stat",
                   "props": {"value": {"type": "string"}}, "contains": ["card"]},
                  open(os.path.join(self.ds_dir, "components", "stat", "component.json"), "w"))
        self.put("components/stat/template.html", '<div class="card stat"><h3 class="card__title">{{value}}</h3></div>')
        json.dump([{"title": "x", "props": {"value": "3"}}], open(os.path.join(self.ds_dir, "components", "stat", "examples.json"), "w"))
        self.assertNotIn("hand-built-block", self.found())
        self.edit_json("components/stat/component.json", lambda d: d.update({"contains": []}))
        self.assertIn("hand-built-block", self.found())

    def test_class_roots(self):
        self.edit_json("components/select/component.json", lambda d: d.update({"classRoots": ["select-panel"]}))
        ds = ds_model.load(self.ds_dir)
        self.assertIs(ds.owner_of_class("select-panel__item"), ds.blocks["select"])
        self.assertEqual(codes(ds.findings, "error"), [])
        self.edit_json("components/card/component.json", lambda d: d.update({"classRoots": ["select-panel"]}))
        self.assertIn("duplicate-root-class", self.found())

    def test_templated_first_class_is_no_root_class(self):
        self.put("components/stack/template.html", '<div class="{{gap}} stack"><ds-slot></ds-slot></div>')
        self.edit_json("components/stack/component.json", lambda d: d.pop("rootClass"))
        ds = ds_model.load(self.ds_dir)
        self.assertIsNone(ds.blocks["stack"].root_class)
        self.assertIn("stack", ds.blocks["stack"].template_classes)

    def test_big_enum_needs_no_full_coverage(self):
        self.edit_json("components/icon/component.json", lambda d: d["props"]["style"].update({"values": ["filled", "outline"] + ["s" + str(i) for i in range(30)]}))
        fs = ds_model.load(self.ds_dir).findings
        self.assertNotIn("missing-example", codes(fs, "warn"))

    def test_parts_declared_and_marked(self):
        self.edit_json("components/input-affix/component.json", lambda d: d["parts"].update({"clear": "clear button"}))
        self.assertIn("schema-invalid", self.found())

    def test_slot_ref_must_exist(self):
        self.put("components/stack/template.html", '<div class="stack stack--{{gap}}">{{#if @slot.nope}}x{{/if}}<ds-slot></ds-slot></div>')
        self.assertIn("template-unknown-name", self.found())

    def test_comment_slot_point_counts(self):
        self.put("components/stack/template.html", '<div class="stack stack--{{gap}}"><!--ds-slot--></div>')
        self.assertEqual(self.found(), [])

    def test_else_if_inside_a_block_tag(self):
        self.edit_json("components/stack/component.json", lambda d: d.update({"contains": ["button"]}))
        self.put("components/stack/template.html", '<div class="stack stack--{{gap}}"><ds-button {{#if gap == "s"}}variant="text"{{else if gap == "m"}}variant="outline"{{/if}}></ds-button><ds-slot></ds-slot></div>')
        self.assertEqual(self.found(), [])

    def test_forwarding_needs_a_real_slot(self):
        self.put("patterns/section/template.html", '<section class="sect"><ds-card title="{{title}}"><ds-slot name="actions" slot="nope"></ds-slot><ds-slot></ds-slot></ds-card></section>')
        self.assertIn("slot-not-allowed", self.found())

    def test_slot_spec_fields(self):
        self.edit_json("components/stack/component.json", lambda d: d["slots"]["default"].update({"own": True}))
        self.assertIn("schema-invalid", self.found())

    def test_knob_fallback_is_allowed(self):
        self.put("components/stack/style.css", ".stack { display: grid; grid-template-columns: repeat(var(--stack-cols, 1), 1fr); }\n.stack--s { gap: var(--space-2); }\n.stack--m { gap: var(--space-3); }\n")
        self.assertNotIn("token-undefined", self.found())

    def test_strict_build_refuses(self):
        self.put("components/stack/template.html", "<div>")
        ds, wrote = build_ds.build(self.ds_dir, strict=True)
        self.assertFalse(wrote)
        self.assertFalse(os.path.exists(os.path.join(self.ds_dir, "build")))


class WovenIntegration(unittest.TestCase):
    """serve.py endpoints + hook registration, capabilities preamble branch."""

    @classmethod
    def setUpClass(cls):
        build_ds.build(DS_DIR)
        editor = os.path.join(os.path.abspath(TOOLS), "..", "..")
        for p in (editor, os.path.join(editor, "kinds")):
            if p not in sys.path:
                sys.path.insert(0, os.path.abspath(p))
        import serve
        import capabilities
        cls.serve, cls.cap = serve, capabilities

    def test_design_system_endpoints(self):
        h = self.serve.H.__new__(self.serve.H)
        out = {}
        h._reply = lambda code, body: out.update(code=code, body=body)
        orig = self.serve.resolve_project_root
        self.serve.resolve_project_root = lambda qs, **kw: PROJECT
        try:
            h._design_system_get({})
            item = out["body"]["items"][0]
            self.assertEqual((item["kind"], item["hasStyles"], item["hasGallery"]), ("component", True, True))
            h._design_system_get({"id": ["mini"]})
            self.assertEqual(out["code"], 200)
            self.assertEqual(out["body"]["kind"], "component")
            self.assertIn("/* ==== blocks ==== */", out["body"]["trio"]["stylesCss"])
        finally:
            self.serve.resolve_project_root = orig

    def test_hook_registered(self):
        tmp = tempfile.mkdtemp()
        orig = self.serve.INSTALL_ROOT
        try:
            os.makedirs(os.path.join(tmp, ".claude", "hooks"))
            for n in ("require-orchestrator.sh", "ds-check-on-write.py"):
                open(os.path.join(tmp, ".claude", "hooks", n), "w").write("#")
            self.serve.INSTALL_ROOT = tmp
            path = self.serve._ensure_harness_settings()
            post = json.load(open(path))["hooks"]["PostToolUse"]
            self.assertEqual(post[0]["matcher"], "Write|Edit|MultiEdit")
            self.assertTrue(post[0]["hooks"][0]["command"].endswith("ds-check-on-write.py"))
        finally:
            self.serve.INSTALL_ROOT = orig
            shutil.rmtree(tmp)

    def test_guard_toggle_reaches_hook(self):
        self.assertEqual(self.serve._apply_guard_env({}, {"dsGuard": False}).get("TH_DS_GUARD"), "0")
        self.assertNotIn("TH_DS_GUARD", self.serve._apply_guard_env({"TH_DS_GUARD": "0"}, {"dsGuard": True}))

    def test_preamble_branch(self):
        b = self.cap._resolve_ds_binding(PROJECT, "main")
        self.assertEqual(b["kind"], "component")
        self.assertEqual(b["catalog"], "design-systems/mini/build/CATALOG.md")
        cat = self.cap._design_system_catalog(PROJECT, "main")
        self.assertIn("<design-system-catalog>", cat)
        self.assertIn("<ds-filter-chip label!", cat)
        self.assertNotIn("styles.css", cat)
        guard = self.cap._ds_guard_stub(PROJECT, "main")
        self.assertIn("ds_check.py --page", guard)
        self.assertNotIn("ds-guardian", guard)

    def test_document_ds_unchanged(self):
        tmp = tempfile.mkdtemp()
        try:
            d = os.path.join(tmp, "design-systems", "doc")
            os.makedirs(d)
            open(os.path.join(d, "DESIGN.md"), "w").write("# Doc DS")
            json.dump({"id": "doc"}, open(os.path.join(d, "meta.json"), "w"))
            b = self.cap._resolve_ds_binding(tmp, None)
            self.assertEqual(b["kind"], "document")
            self.assertIn("<design-system-index>", self.cap._design_system_catalog(tmp, None))
            self.assertIn("ds-guardian", self.cap._ds_guard_stub(tmp, None))
        finally:
            shutil.rmtree(tmp)


class TemplateGrammar(unittest.TestCase):
    def test_render_matches_runtime_rules(self):
        nodes = ds_model.compile_template('<a class="x x--{{v}}">{{#if n == "2"}}two{{else}}other{{/if}}{{#each items as it}}[{{it.k}}{{@index}}]{{/each}}{{icon}}</a>')
        out = ds_model.render_template(nodes, {"v": "a", "n": 2, "items": [{"k": "p"}, {"k": "q"}], "icon": "<b>"})
        self.assertEqual(out, '<a class="x x--a">two[p0][q1]&lt;b&gt;</a>')

    def test_else_if_compare_json_first_last(self):
        nodes = ds_model.compile_template(
            '{{#each xs as x}}{{#if x == v}}[eq]{{else if @first}}[first]{{else if @last}}[last]{{else}}[mid]{{/if}}{{/each}}|{{json xs}}')
        out = ds_model.render_template(nodes, {"xs": ["a", "b", "c", "d"], "v": "c"})
        self.assertEqual(out, "[first][mid][eq][last]|[&quot;a&quot;,&quot;b&quot;,&quot;c&quot;,&quot;d&quot;]")

    def test_slot_flags(self):
        nodes = ds_model.compile_template('{{#if @slot.actions}}A{{/if}}{{#if @slot}}D{{/if}}')
        self.assertEqual(ds_model.render_template(nodes, {}, ctx={"slots": {"actions": True}}), "A")
        self.assertEqual(ds_model.render_template(nodes, {}, ctx={"slots": {"default": True}}), "D")

    def test_strings_have_no_members(self):
        nodes = ds_model.compile_template('{{#each cs as c}}{{#if c.sub}}S{{/if}}{{c}}{{/each}}')
        self.assertEqual(ds_model.render_template(nodes, {"cs": ["x", {"sub": "y"}]}), "xS")

    def test_double_else_rejected(self):
        with self.assertRaises(ds_model.TemplateError):
            ds_model.compile_template("{{#if a}}1{{else}}2{{else}}3{{/if}}")

    def test_icon_helper_needs_args(self):
        nodes = ds_model.compile_template('{{icon name "outline"}}')
        self.assertEqual(nodes[0]["t"], "icon")
        self.assertEqual(ds_model.compile_template("{{icon}}")[0]["t"], "var")

    def test_no_raw_output(self):
        with self.assertRaises(ds_model.TemplateError):
            ds_model.compile_template("{{{html}}}")


EDITOR = os.path.abspath(os.path.join(os.path.abspath(TOOLS), "..", ".."))
STARTER = os.path.join(EDITOR, "default-component-design-system")
PNG_3x1 = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00\x00\x01\x2c\x00\x00\x00\x64" + b"\x08\x06\x00\x00\x00" + b"\x00" * 20)


class ComponentStarter(unittest.TestCase):
    """editor/default-component-design-system: the bundled component-kind
    starter the new-project wizard seeds (its "Components" choice)."""

    def test_builds_clean_and_pages_check_clean(self):
        tmp = tempfile.mkdtemp()
        try:
            d = os.path.join(tmp, "default")
            shutil.copytree(STARTER, d)
            ds, wrote = build_ds.build(d)
            self.assertTrue(wrote)
            self.assertEqual([f.fmt() for f in ds.findings if f.level != "info"], [])
            pages = [os.path.join(d, "templates", n) for n in sorted(os.listdir(os.path.join(d, "templates")))]
            self.assertEqual(len(pages), 9)
            _, findings = ds_check.run(d, pages)
            self.assertEqual([f.fmt() for f in findings if f.level != "info"], [])
        finally:
            shutil.rmtree(tmp)

    def _page(self, d, name, head="", body=""):
        p = os.path.join(d, "templates", name)
        with open(p, "w") as f:
            f.write('<!doctype html><html><head><link rel="stylesheet" href="../build/ds.css">'
                    '<script src="../build/ds-runtime.js"></script>' + head + '</head><body>'
                    '<ds-button label="Go"></ds-button>' + body + '</body></html>')
        return p

    def test_interaction_rules_are_their_own_file(self):
        # the catalog keeps one pointer; the rules and the shared-behavior services ride apart
        cat = open(os.path.join(STARTER, "build", "CATALOG.md")).read()
        rules = open(os.path.join(STARTER, "build", "INTERACTION.md")).read()
        self.assertIn("build/INTERACTION.md", cat)
        self.assertNotIn("- `DS.overlay`", cat)       # block lines may still name it; its service entry moved
        self.assertIn("`DS.toast`", cat)
        for must in ('aria-haspopup="dialog"', 'aria-haspopup="menu"', "var(--motion-state)", "--duration-fast 120ms", "DS.motion.enter", "ds-modal"):
            self.assertIn(must, rules)
        self.assertLess(len(rules), 2400)
        # a design system with no motion scale and no shared behaviors gets neither
        self.assertFalse(os.path.exists(os.path.join(DS_DIR, "build", "INTERACTION.md")))
        self.assertNotIn("INTERACTION.md", open(os.path.join(DS_DIR, "build", "CATALOG.md")).read())

    def test_page_checks_for_motion_and_redone_behavior(self):
        tmp = tempfile.mkdtemp()
        try:
            d = os.path.join(tmp, "default")
            shutil.copytree(STARTER, d)
            bad = self._page(d, "bad.html",
                             head="<style>.pg-row{transition:opacity .3s ease;}\n.pg-ok{transition:opacity var(--motion-state);}</style>",
                             body="<script>document.addEventListener('keydown', function (e) {\n  if (e.key === 'Escape') closeIt();\n"
                                  "  if (e.key === 'Tab') trap(e);\n  if (e.key === 'Escape') again();\n});</script>")
            _, fs = ds_check.run(d, [bad])
            self.assertEqual(sorted(f.code for f in fs if f.level != "info"),
                             ["page-redoes-ds-behavior", "page-redoes-ds-behavior", "raw-motion-in-page-css"])
            self.assertEqual(codes(fs, "error"), [])
            good = self._page(d, "good.html", head="<style>.pg-ok{transition:opacity var(--motion-state);}</style>",
                              body="<script>document.addEventListener('ds:select', function (e) { go(e.detail.value); });</script>")
            _, fs = ds_check.run(d, [good])
            self.assertEqual([f.fmt() for f in fs if f.level != "info"], [])
        finally:
            shutil.rmtree(tmp)

    def test_a_ds_without_them_runs_no_motion_or_behavior_page_check(self):
        tmp = tempfile.mkdtemp()
        try:
            proj = os.path.join(tmp, "p")
            shutil.copytree(PROJECT, proj)
            page = os.path.join(proj, "source", "main", "timed.html")
            with open(page, "w") as f:
                f.write('<!doctype html><html><head><link rel="stylesheet" href="../../design-systems/mini/build/ds.css">'
                        '<script src="../../design-systems/mini/build/ds-runtime.js"></script>'
                        "<style>.pg-row{transition:opacity .3s ease;}</style></head><body><ds-button label=\"Go\"></ds-button>"
                        "<script>document.addEventListener('keydown', function (e) { if (e.key === 'Escape') x(); });</script></body></html>")
            _, fs = ds_check.run(os.path.join(proj, "design-systems", "mini"), [page])
            self.assertEqual([f.code for f in fs if f.code in ("raw-motion-in-page-css", "page-redoes-ds-behavior")], [])
        finally:
            shutil.rmtree(tmp)

    def test_committed_build_is_current(self):
        man = json.load(open(os.path.join(STARTER, "build", "manifest.json")))
        self.assertEqual(man["version"], ds_model.load(STARTER).version(),
                         "rebuild the starter: python3 editor/tools/ds/build_ds.py --ds-dir editor/default-component-design-system")

    def test_external_import_is_not_local(self):
        tmp = tempfile.mkdtemp()
        try:
            d = os.path.join(tmp, "mini")
            shutil.copytree(DS_DIR, d)
            tok = os.path.join(d, "tokens", "tokens.css")
            css = open(tok).read()
            open(tok, "w").write("@import url('https://fonts.googleapis.com/css2?family=Inter');\n" + css)
            self.assertNotIn("css-import", codes(ds_model.load(d).findings))
            open(tok, "w").write("@import url('extra.css');\n" + css)
            self.assertIn("css-import", codes(ds_model.load(d).findings))
        finally:
            shutil.rmtree(tmp)


class StarterSeeding(unittest.TestCase):
    """serve.py: _seed_default_ds bakes the customizer payload into either
    starter, and the global DS library accepts a component DS."""

    @classmethod
    def setUpClass(cls):
        for p in (EDITOR, os.path.join(EDITOR, "kinds")):
            if p not in sys.path:
                sys.path.insert(0, p)
        import serve
        cls.serve = serve

    def setUp(self):
        self.h = self.serve.H.__new__(self.serve.H)
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def body(self, **kw):
        import base64
        b = {"useDefaultDs": True, "dsLabel": "Sample - design system",
             "dsOverrideCss": ":root{\n  --primary-500:#AA00AA;\n  --primary-surface:#AA00AA;\n  --brand-extra:#123456;\n}",
             "dsDarkCss": ':root[data-theme="dark"]{\n  --on-primary:#111111;\n}',
             "dsSchemes": ["light", "dark"], "dsLogoDot": "#00AA00"}
        if kw.pop("png_logo", False):
            b["dsLogo"] = {"dataUrl": "data:image/png;base64," + base64.b64encode(PNG_3x1).decode(), "ext": "png"}
        b.update(kw)
        return b

    def read(self, *rel):
        with open(os.path.join(self.tmp, *rel), encoding="utf-8") as f:
            return f.read()

    def test_component_seed_bakes_sources_and_builds(self):
        ref = self.h._seed_default_ds(self.tmp, self.body(dsKind="component", dsStyleId="pastel", png_logo=True,
                                                          dsFont={"name": "Inter", "googleFontsUrl": "https://fonts.googleapis.com/css2?family=Inter"}))
        d = ("design-systems", "default")
        meta = json.loads(self.read(*d, "meta.json"))
        self.assertEqual((meta["kind"], meta["label"], meta["version"], ref["version"]), ("component", "Sample - design system", ref["version"], ref["version"]))
        tokens = self.read(*d, "tokens", "tokens.css")
        self.assertEqual(tokens.count("--primary-500:"), 1, "resolved in place, one clean token set")
        self.assertIn("--primary-500:#AA00AA;", tokens)
        self.assertIn("/* project customization */", tokens)   # --brand-extra had no slot
        self.assertIn("--logo-aspect:3.0;", tokens)
        self.assertIn("family=Inter", tokens)
        self.assertIn("--on-primary:#111111;", self.read(*d, "themes", "dark.css"))
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, *d, "themes"))), ["dark.css", "pastel.css"])
        self.assertNotIn('[data-theme="pastel"]', self.read(*d, "themes", "pastel.css"), "CSS-only style folded to :root")
        logo_css = self.read(*d, "components", "logo", "style.css")
        self.assertIn(".logo--mark{background:url(../../assets/logo.png)", logo_css, "an upload replaces the masked mark")
        self.assertIn(".logo--mark::before,.logo--mark::after{content:none;}", logo_css)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, *d, "assets", "logo.svg")))
        css = self.read(*d, "build", "ds.css")
        self.assertIn("#AA00AA", css)
        self.assertTrue(css.split("*/", 1)[1].lstrip().startswith("@import url('https://fonts.googleapis.com/css2?family=Inter')"))
        self.assertIn("window.EDITOR_DS_default", self.read("editor", "design-systems", "default.js"))
        self.assertEqual(meta["defaultStyleContract"]["requires"]["link"], "build/ds.css")

    def test_component_seed_js_style_and_light_only(self):
        self.h._seed_default_ds(self.tmp, self.body(dsKind="component", dsStyleId="glassmorphism", dsSchemes=["light"]))
        d = os.path.join(self.tmp, "design-systems", "default")
        self.assertEqual(sorted(os.listdir(os.path.join(d, "themes"))), ["glassmorphism.css"])
        self.assertIn('[data-theme="glassmorphism"]', self.read("design-systems", "default", "themes", "glassmorphism.css"), "JS-backed style stays scoped")
        self.assertIn('DS.service("style"', self.read("design-systems", "default", "build", "ds-runtime.js"))
        meta = json.loads(self.read("design-systems", "default", "meta.json"))
        self.assertTrue(meta["defaultStyleContract"]["jsBacked"])
        self.assertEqual(meta["schemes"], ["light"])
        # the mark is a currentColor mask; its dot is --logo-dot (baked from dsLogoDot), no svg to recolour
        self.assertIn("--logo-dot:#00AA00;", self.read("design-systems", "default", "tokens", "tokens.css"))
        assets = os.listdir(os.path.join(d, "assets"))
        self.assertIn("logo-mark.svg", assets)
        self.assertNotIn("logo.svg", assets)
        self.assertIn("mask:url(../../assets/logo-mark.svg)", self.read("design-systems", "default", "components", "logo", "style.css"))

    def test_document_seed_unchanged(self):
        self.h._seed_default_ds(self.tmp, self.body(png_logo=True))
        styles = self.read("design-systems", "default", "styles.css")
        root = styles[styles.index(":root"):styles.index("}", styles.index(":root"))]
        self.assertIn("--primary-500:#AA00AA;", root)
        self.assertEqual(root.count("--primary-500:"), 1)
        self.assertIn("/* project customization */", root)
        dark = styles[styles.index(':root[data-theme="dark"]'):]
        self.assertIn("--on-primary:#111111;", dark[:dark.index("}")])
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "design-systems", "default", "assets", "logo.png")))
        self.assertNotIn("logo.svg", self.read("design-systems", "default", "gallery.html"))
        meta = json.loads(self.read("design-systems", "default", "meta.json"))
        self.assertNotIn("kind", meta)

    def test_global_library_lists_and_imports_a_component_ds(self):
        self.h._seed_default_ds(self.tmp, self.body(dsKind="component"))
        gdir = os.path.join(self.tmp, "ws", "design-systems", "sample")
        shutil.copytree(os.path.join(self.tmp, "design-systems", "default"), gdir)
        self.assertTrue(self.serve._gds_trio_built(gdir))
        self.assertFalse(os.path.exists(os.path.join(gdir, "styles.css")))
        orig = self.serve.WORKSPACE_DIR
        self.serve.WORKSPACE_DIR = os.path.join(self.tmp, "ws")
        try:
            out = {}
            self.h._reply = lambda code, body: out.update(code=code, body=body)
            self.h._global_ds_list({}) if hasattr(self.h, "_global_ds_list") else None
            dest = os.path.join(self.tmp, "proj")
            ref = self.h._seed_global_ds(dest, {"globalDsId": "sample", "id": "proj"})
            mirror = open(os.path.join(dest, "editor", "design-systems", "sample.js"), encoding="utf-8").read()
            self.assertIn("/* ==== blocks ==== */", mirror, "the mirror's stylesCss is build/ds.css")
            self.assertEqual(json.load(open(os.path.join(dest, "design-systems", "sample", "meta.json")))["kind"], "component")
            self.assertTrue(ref["version"])
        finally:
            self.serve.WORKSPACE_DIR = orig

    def post_design_system(self, ds_id, body):
        raw = json.dumps(body).encode("utf-8")
        self.h.headers = {"Content-Length": str(len(raw))}
        self.h.rfile = io.BytesIO(raw)
        out = {}
        self.h._reply = lambda code, value: out.update(code=code, body=value)
        with mock.patch.object(self.serve, "resolve_project_root", lambda qs: self.tmp):
            self.h._design_system_save({"id": [ds_id]})
        return out["code"], out["body"]

    TRIO = {"trio": {"stylesCss": ":root{--x:1}", "galleryHtml": "<p>g</p>", "designMd": "# D"}, "label": "v2"}

    def test_design_system_post_refuses_a_component_ds(self):
        self.h._seed_default_ds(self.tmp, self.body(dsKind="component"))
        d = os.path.join(self.tmp, "design-systems", "default")
        before = self.read("design-systems", "default", "meta.json")
        code, body = self.post_design_system("default", self.TRIO)
        self.assertEqual(code, 409)
        self.assertIn("component design system", body["error"])
        self.assertIn("build_ds.py", body["error"])
        self.assertEqual(self.read("design-systems", "default", "meta.json"), before, "meta untouched")
        self.assertFalse(os.path.exists(os.path.join(d, "styles.css")))
        self.assertFalse(os.path.exists(os.path.join(d, ".staging")))
        self.assertEqual(self.post_design_system("default", dict(self.TRIO, kind="component"))[0], 400)

    def test_design_system_post_replaces_a_component_ds_on_purpose(self):
        self.h._seed_default_ds(self.tmp, self.body(dsKind="component"))
        code, body = self.post_design_system("default", dict(self.TRIO, kind="document"))
        self.assertEqual(code, 200, body)
        meta = json.loads(self.read("design-systems", "default", "meta.json"))
        for k in ("kind", "componentFormat", "files"):
            self.assertNotIn(k, meta)
        self.assertEqual(self.read("design-systems", "default", "styles.css"), ":root{--x:1}")

    def test_design_system_post_still_writes_a_document_ds(self):
        self.h._seed_default_ds(self.tmp, self.body())
        code, body = self.post_design_system("default", self.TRIO)
        self.assertEqual(code, 200, body)
        self.assertEqual(self.read("design-systems", "default", "styles.css"), ":root{--x:1}")
        self.assertEqual(json.loads(self.read("design-systems", "default", "meta.json"))["label"], "v2")
        self.assertEqual(self.post_design_system("fresh", self.TRIO)[0], 200, "a new DS id has no kind yet")

    def test_writer_guard_covers_every_caller(self):
        self.h._seed_default_ds(self.tmp, self.body(dsKind="component"))
        with self.assertRaises(self.serve._DsKindConflict):
            self.h._ds_write_into_project(self.tmp, "default", "a", "b", "c", "v2")
        res = self.h._ds_write_into_project(self.tmp, "default", "a", "b", "c", "v2", replace_kind=True)
        self.assertNotIn("kind", res["meta"])

    def test_global_status_reports_kind(self):
        proj, ws = os.path.join(self.tmp, "proj"), os.path.join(self.tmp, "ws")
        self.h._seed_default_ds(proj, self.body(dsKind="component"))
        self.h._seed_default_ds(proj, self.body(), "doc")
        d = os.path.join(proj, "design-systems", "default")
        out = {}
        self.h._reply = lambda code, value: out.update(code=code, body=value)

        def status(ds_id):
            with mock.patch.object(self.serve, "WORKSPACE_DIR", ws), \
                 mock.patch.object(self.serve, "resolve_project_root", lambda qs: proj):
                self.h._global_ds_status({"project": ["proj"], "dsId": [ds_id]})
            self.assertEqual(out["code"], 200, out["body"])
            return out["body"]

        self.assertEqual((status("default")["linked"], status("default")["kind"]), (False, "component"))
        self.assertEqual(status("doc")["kind"], "document")
        shutil.copytree(d, os.path.join(ws, "design-systems", "sample"))
        meta = json.loads(self.read("proj", "design-systems", "default", "meta.json"))
        meta["globalRef"] = {"id": "sample", "globalBaseVersion": "old", "projectBaseVersion": "old"}
        with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f)
        body = status("default")
        self.assertEqual((body["linked"], body["globalExists"], body["kind"]), (True, True, "component"))
        self.assertEqual(body["projectDsPath"], d)

    def test_pull_of_a_document_global_replaces_a_component_ds(self):
        proj, ws = os.path.join(self.tmp, "proj"), os.path.join(self.tmp, "ws")
        self.h._seed_default_ds(proj, self.body(dsKind="component"))
        self.h._seed_default_ds(ws, self.body(), "sample")
        meta_path = os.path.join(proj, "design-systems", "default", "meta.json")
        meta = json.loads(self.read("proj", "design-systems", "default", "meta.json"))
        meta["globalRef"] = {"id": "sample", "globalBaseVersion": "old", "projectBaseVersion": "old"}
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        out = {}
        self.h._reply = lambda code, value: out.update(code=code, body=value)
        self.h._read_json_body = lambda *a, **k: {"dsId": "default", "force": "global"}
        with mock.patch.object(self.serve, "WORKSPACE_DIR", ws), \
             mock.patch.object(self.serve, "resolve_project_root", lambda qs: proj):
            self.h._global_ds_op("pull", {"project": ["proj"]})
        self.assertEqual(out["code"], 200, out["body"])
        d = os.path.join(proj, "design-systems", "default")
        self.assertNotIn("kind", json.loads(self.read("proj", "design-systems", "default", "meta.json")))
        self.assertTrue(os.path.isfile(os.path.join(d, "styles.css")))
        self.assertFalse(os.path.exists(os.path.join(d, "build")), "the whole tree is the global's")

    def bootstrap(self):
        """GET /__ds_bootstrap for self.tmp, as {id: the value the editor ends up with}."""
        buf = io.BytesIO()
        self.h.wfile = buf
        self.h.send_response = self.h.send_header = self.h.end_headers = lambda *a: None
        with mock.patch.object(self.serve, "resolve_project_root", lambda qs: self.tmp):
            self.h._ds_bootstrap({})
        js = buf.getvalue().decode("utf-8")
        return {m.group(1): json.JSONDecoder().raw_decode(js, m.end())[0]
                for m in re.finditer(r"window\.EDITOR_DS_(\w+) = ", js)}

    def test_bootstrap_serves_the_current_component_build(self):
        self.h._seed_default_ds(self.tmp, self.body(dsKind="component"))
        self.h._seed_default_ds(self.tmp, self.body(), "doc")
        d = os.path.join(self.tmp, "design-systems", "default")
        tokens = self.read("design-systems", "default", "tokens", "tokens.css")
        with open(os.path.join(d, "tokens", "tokens.css"), "w", encoding="utf-8") as f:
            f.write(tokens.replace("--primary-500:#AA00AA;", "--primary-500:#00CCDD;"))
        build_ds.build(d)
        self.assertNotIn("#00CCDD", self.read("editor", "design-systems", "default.js"), "the seed-time mirror is stale")
        with open(os.path.join(self.tmp, "editor", "design-systems", "doc.js"), "w", encoding="utf-8") as f:
            f.write('window.EDITOR_DS_doc = {"id": "doc", "trio": {"stylesCss": "/* mirror */"}};\n')
        out = self.bootstrap()
        css = out["default"]["trio"]["stylesCss"]
        self.assertIn("#00CCDD", css)
        self.assertEqual(css, self.read("design-systems", "default", "build", "ds.css"))
        self.assertEqual(out["doc"]["trio"]["stylesCss"], "/* mirror */", "a document DS mirror still wins")
        self.assertEqual(out["REGISTRY"], ["default", "doc"])

    def test_image_aspect(self):
        self.assertEqual(self.serve._image_aspect(PNG_3x1, "png"), 3.0)
        self.assertEqual(self.serve._image_aspect(b'<svg xmlns="x" viewBox="0 0 160 40"></svg>', "svg"), 4.0)
        self.assertIsNone(self.serve._image_aspect(b"nope", "webp"))


if __name__ == "__main__":
    unittest.main()

"""ds_paste: snippets from a document DS gallery, <ds-paste> expansion, check and update.

editor/tools/ds/ds_paste.py, run against a small gallery written into a temp project.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "ds")
sys.path.insert(0, os.path.abspath(TOOLS))

import ds_paste  # noqa: E402

GALLERY = """<!doctype html><html><head><link rel="stylesheet" href="styles.css"></head><body>
<section class="comp" id="c-button"><div class="comp__bar"><h3>Button</h3><code>.btn .btn--*</code></div>
  <div class="vgroup"><h5>Variant x state</h5>
    <table class="matrix"><thead><tr><th>Variant</th><th>Default</th><th>Hover</th><th>Disabled</th></tr></thead><tbody>
      <tr><th>Primary</th><td><button class="btn btn--primary">Button</button></td><td><button class="btn btn--primary is-hover">Button</button></td><td><button class="btn btn--primary" disabled>Button</button></td></tr>
      <tr><th>Outline</th><td><button class="btn btn--outline">Button</button></td><td><button class="btn btn--outline is-hover">Button</button></td><td><button class="btn btn--outline" disabled>Button</button></td></tr>
    </tbody></table>
  </div>
  <div class="vgroup"><h5>Icon</h5><div class="vcells">
    <div class="vcell"><button class="btn btn--primary"><svg class="i" viewBox="0 0 24 24"><path d="M12 5v14"/></svg>Add</button><span class="lbl">icon + text</span></div>
  </div></div>
</section>
<section class="comp" id="c-card"><div class="comp__bar"><h3>Card</h3><code>.card .card__*</code></div>
  <div class="vcell"><article class="card"><h4 class="card__title">Title</h4><div class="card__body"><p>Body copy</p></div><a class="card__link" href="#">More</a><img class="card__logo" src="assets/logo.png" alt=""></article><span class="lbl">default</span></div>
</section>
<section class="comp" id="c-nav"><div class="comp__bar"><h3>Side nav</h3><code>.sidenav</code></div>
  <div class="vcell"><nav class="sidenav">
    <a class="sidenav__item is-active" href="#">Overview</a>
    <a class="sidenav__item" href="#">Details</a>
    <a class="sidenav__item" href="#">Members</a>
  </nav><span class="lbl">default</span></div>
</section>
<section class="ds-section" id="pills"><h2>Pills</h2>
  <div class="ds-sample"><div class="ds-sample-row"><span class="pill pill--info">Info</span><span class="pill pill--warn">Warn</span></div><div class="ds-caption">Tones</div></div>
</section>
</body></html>
"""

PAGE = """<!doctype html>
<html><head><link rel="stylesheet" href="../../design-systems/kit/styles.css"></head>
<body>
  <p>Before the markers, untouched &amp; byte-exact.</p>
  {body}
  <p>After.</p>
</body></html>
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ds-paste-test-")
        self.ds = os.path.join(self.tmp, "design-systems", "kit")
        os.makedirs(os.path.join(self.ds, "assets"))
        os.makedirs(os.path.join(self.tmp, "source", "main"))
        self.write(os.path.join(self.ds, "gallery.html"), GALLERY)
        self.write(os.path.join(self.ds, "meta.json"), '{"id": "kit", "label": "Kit"}')
        self.store = ds_paste.build_snippets(self.ds, chrome=False)
        self.page = os.path.join(self.tmp, "source", "main", "index.html")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, p, text):
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read()

    def expand(self, body):
        self.write(self.page, PAGE.format(body=body))
        n, findings = ds_paste.expand_file(self.page, self.store)
        return n, findings, self.read(self.page)

    def tree(self, html):
        return ds_paste.parse(html)


class Snippets(Base):
    def test_ids_and_state_dedupe(self):
        ids = sorted(self.store.items)
        self.assertIn("c-button/primary", ids)
        self.assertIn("c-button/outline", ids)
        self.assertIn("c-button/icon-text", ids)
        self.assertIn("c-card/default", ids)
        self.assertIn("pills/tones-info", ids)
        self.assertIn("pills/tones-warn", ids)
        # hover / disabled columns are the same specimen in another state
        self.assertFalse([i for i in ids if "hover" in i or "disabled" in i])

    def test_outputs_and_tool_copy(self):
        paste = os.path.join(self.ds, "paste")
        for f in ("snippets.json", "SNIPPETS.md", "ds_paste.py"):
            self.assertTrue(os.path.isfile(os.path.join(paste, f)), f)
        md = self.read(os.path.join(paste, "SNIPPETS.md"))
        self.assertIn("`c-nav/default` item[x3]", md)
        self.assertIn("ds-paste", md)

    def test_ensure_rebuilds_on_gallery_change(self):
        before = self.store.get("c-button/primary")["hash"]
        self.write(os.path.join(self.ds, "gallery.html"), GALLERY.replace('class="btn btn--primary">Button', 'class="btn btn--primary btn--v2">Button', 1))
        store = ds_paste.ensure_snippets(self.ds, chrome=False)
        self.assertNotEqual(store.get("c-button/primary")["hash"], before)
        self.assertIn(before, store.history)


class Expand(Base):
    def test_text_attrs_classes_and_splice(self):
        n, f, out = self.expand('<ds-paste ref="c-button/primary" root="Save &amp; close" class="fa-save" root.type="submit"></ds-paste>')
        self.assertEqual((n, f), (1, []))
        self.assertIn('<button class="btn btn--primary fa-save" type="submit" data-ds-paste="c-button/primary@', out)
        self.assertIn(">Save &amp; close</button>", out)
        self.assertIn("<p>Before the markers, untouched &amp; byte-exact.</p>", out)
        self.assertTrue(out.endswith("<p>After.</p>\n</body></html>\n"))

    def test_fill_nested_remove_and_urls(self):
        n, f, out = self.expand(
            '<ds-paste ref="c-card/default" title="Orders" link.href="/orders" remove="logo.alt">'
            '<template part="body"><p>Two open</p><ds-paste ref="c-button/outline" root="Open"></ds-paste></template>'
            '</ds-paste>')
        self.assertEqual(f, [])
        self.assertIn('<div class="card__body" data-ds-fill="body"><p>Two open</p><button class="btn btn--outline" data-ds-paste="c-button/outline@', out)
        self.assertIn('<a class="card__link" href="/orders">More</a>', out)
        self.assertIn('<img class="card__logo" src="../../design-systems/kit/assets/logo.png">', out)
        self.assertIn('<h4 class="card__title">Orders</h4>', out)

    def test_repeat_copies_start_fresh(self):
        n, f, out = self.expand(
            '<ds-paste ref="c-nav/default">'
            '<template part="item" item.href="/a" item.class="is-active">A</template>'
            '<template part="item" item.href="/b">B</template>'
            '</ds-paste>')
        self.assertEqual(f, [])
        self.assertIn('<a class="sidenav__item is-active" href="/a">A</a>', out)
        self.assertIn('<a class="sidenav__item" href="/b">B</a>', out)
        self.assertNotIn("Members", out)

    def test_remove_part_and_icon_swap(self):
        n, f, out = self.expand(
            '<ds-paste ref="c-button/icon-text" root="New"><template part="icon"><svg viewBox="0 0 16 16"><circle r="4"/></svg></template></ds-paste>'
            '<ds-paste ref="c-card/default" remove="link logo"></ds-paste>')
        self.assertEqual(f, [])
        self.assertIn('<svg viewBox="0 0 16 16"><circle r="4"/></svg>New</button>', out)
        self.assertNotIn("card__link", out)

    def test_errors_leave_the_marker(self):
        cases = {
            '<ds-paste ref="c-buton/primary"></ds-paste>': "did you mean c-button/primary",
            '<ds-paste ref="c-button/primary" heading="x"></ds-paste>': "has no part 'heading'",
            '<ds-paste ref="c-nav/default" item="x"></ds-paste>': "repeats",
            '<ds-paste ref="c-card/default" body.role="x"></ds-paste>': "not a content attribute",
            '<ds-paste ref="c-card/default" title.class="big"></ds-paste>': "only state classes",
            '<ds-paste ref="c-card/default"><p>loose</p></ds-paste>': "only <template part",
        }
        for marker, msg in cases.items():
            n, f, out = self.expand(marker)
            self.assertEqual(n, 0, marker)
            self.assertIn(msg, f[0].msg, marker)
            self.assertIn(marker, out)

    def test_unclosed_marker_keeps_the_page(self):
        n, f, out = self.expand('<ds-paste ref="c-button/primary" root="Go">\n  <p>Still here</p>')
        self.assertEqual(n, 1)
        self.assertIn(">Go</button>\n  <p>Still here</p>", out)

    def test_svg_case_survives(self):
        n, f, out = self.expand('<ds-paste ref="c-button/icon-text"></ds-paste>')
        self.assertIn('viewBox="0 0 24 24"', out)


class Check(Base):
    def test_clean_and_content_edits_are_fine(self):
        self.expand('<ds-paste ref="c-card/default" title="Orders"></ds-paste>')
        src = self.read(self.page).replace(">Orders<", ">Orders this week<").replace('href="#"', 'href="/x"')
        self.write(self.page, src)
        self.assertEqual([x.msg for x in ds_paste.check_file(self.page, self.store)], [])

    def test_drift_is_an_error(self):
        self.expand('<ds-paste ref="c-card/default"></ds-paste>')
        self.write(self.page, self.read(self.page).replace('class="card__title"', 'class="card__heading"'))
        f = ds_paste.check_file(self.page, self.store)
        self.assertEqual([x.level for x in f], ["error"])
        self.assertIn("part 'title' classes changed: card__title -> card__heading", f[0].msg)
        self.write(self.page, self.read(self.page).replace("</article>", "<span class=\"x\">extra</span></article>"))
        self.assertTrue(any("is not in the snippet" in x.msg for x in ds_paste.check_file(self.page, self.store)))

    def test_unexpanded_and_hand_built(self):
        self.write(self.page, PAGE.format(body='<ds-paste ref="c-button/primary"></ds-paste><button class="btn btn--outline">Hi</button>'))
        f = ds_paste.check_file(self.page, self.store)
        self.assertEqual([x.level for x in f], ["error", "warn"])
        self.assertIn('e.g. <ds-paste ref="c-button/outline">', f[1].msg)
        src = self.read(self.page)
        start = src.index("<button")
        self.assertEqual(len(ds_paste.check_file(self.page, self.store, regions=[(0, start)])), 1)

    def test_hand_built_inside_fill_but_not_inside_instance(self):
        self.expand('<ds-paste ref="c-card/default"><template part="body"><button class="btn btn--primary">x</button></template></ds-paste>')
        f = ds_paste.check_file(self.page, self.store)
        self.assertEqual(len([x for x in f if "hand-written" in x.msg]), 1)


class Update(Base):
    def change_gallery(self, old, new):
        g = os.path.join(self.ds, "gallery.html")
        self.write(g, self.read(g).replace(old, new))
        self.store = ds_paste.ensure_snippets(self.ds, chrome=False)

    def test_update_keeps_page_content(self):
        self.expand(
            '<ds-paste ref="c-nav/default"><template part="item" item.href="/a" item.class="is-active">A</template>'
            '<template part="item" item.href="/b">B</template></ds-paste>'
            '<ds-paste ref="c-card/default" title="Orders" class="fa-card"><template part="body">'
            '<ds-paste ref="c-button/primary" root="Open"></ds-paste></template></ds-paste>')
        # an editor-style hand edit of text, after the paste
        self.write(self.page, self.read(self.page).replace(">B<", ">Bee<"))
        self.change_gallery('<a class="sidenav__item', '<a role="menuitem" class="sidenav__item')
        self.change_gallery('class="btn btn--primary">Button', 'class="btn btn--primary btn--v2">Button')
        warn = ds_paste.check_file(self.page, self.store)
        self.assertTrue(any("predate" in x.msg for x in warn))
        n, f = ds_paste.update_file(self.page, self.store)
        self.assertEqual(f, [])
        out = self.read(self.page)
        self.assertIn('<a role="menuitem" class="sidenav__item is-active" href="/a">A</a>', out)
        self.assertIn('<a role="menuitem" class="sidenav__item" href="/b">Bee</a>', out)
        self.assertIn('class="btn btn--primary btn--v2" data-ds-paste="c-button/primary@', out)
        self.assertIn('<article class="card fa-card"', out)
        self.assertIn(">Orders</h4>", out)
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])

    def test_drift_blocks_update(self):
        self.expand('<ds-paste ref="c-card/default"></ds-paste>')
        self.write(self.page, self.read(self.page).replace('class="card__title"', 'class="card__heading"'))
        self.change_gallery('<article class="card">', '<article class="card card--v2">')
        before = self.read(self.page)
        n, f = ds_paste.update_file(self.page, self.store)
        self.assertEqual(n, 0)
        self.assertIn("not updated", f[0].msg)
        self.assertEqual(self.read(self.page), before)


CRUMBS = """<section class="comp" id="c-crumbs"><div class="comp__bar"><h3>Breadcrumbs</h3><code>.crumbs</code></div>
  <div class="vcell"><nav class="crumbs"><a href="#">Home</a><span class="sep">/</span><a href="#">Docs</a><span class="sep">/</span><span class="current">Page</span></nav><span class="lbl">default</span></div>
</section>
"""


class Interleaved(Base):
    """Repeat copies that alternate with other parts (links and separators)."""

    def setUp(self):
        Base.setUp(self)
        g = os.path.join(self.ds, "gallery.html")
        self.write(g, self.read(g).replace("</body>", CRUMBS + "</body>"))
        self.store = ds_paste.ensure_snippets(self.ds, chrome=False)

    def test_unedited_paste_is_clean(self):
        self.expand('<ds-paste ref="c-crumbs/default"></ds-paste>')
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])

    def test_update_keeps_the_order_and_the_text(self):
        self.expand('<ds-paste ref="c-crumbs/default"></ds-paste>')
        self.write(self.page, self.read(self.page).replace(">Docs<", ">Guides<"))
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])
        g = os.path.join(self.ds, "gallery.html")
        self.write(g, self.read(g).replace('<nav class="crumbs">', '<nav class="crumbs crumbs--v2">'))
        self.store = ds_paste.ensure_snippets(self.ds, chrome=False)
        n, f = ds_paste.update_file(self.page, self.store)
        self.assertEqual((n, f), (1, []))
        self.assertIn('<nav class="crumbs crumbs--v2" data-ds-paste="c-crumbs/default@' + self.store.get("c-crumbs/default")["hash"] +
                      '"><a href="#">Home</a><span class="sep">/</span><a href="#">Guides</a>'
                      '<span class="sep">/</span><span class="current">Page</span></nav>', self.read(self.page))
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])


def editor_instance(snip, svg=False):
    """A pasted instance as the Woven editor inserts it: serialized by a browser,
    with the editor's component link, part keys, element ids and replay key."""
    ref = snip["id"] + "@" + snip["hash"]
    definition = '{"id":"kit:' + snip["id"] + '","paste":"' + ref + '","html":"<b class=\\"x\\">&amp;</b>"}'
    root = ('<button class="btn btn--primary" data-woven-part="part-0" data-woven-id="w1" data-woven-component="kit:' +
            snip["id"] + '" data-woven-instance="w2" data-woven-definition="' + definition.replace("&", "&amp;").replace('"', "&quot;") +
            '" data-woven-overrides="{}" data-ds-paste="' + ref + '" data-th-ins="k1" disabled="">')
    if svg:
        return (root + '<svg class="i" viewBox="0 0 24 24" data-woven-part="part-1" data-woven-id="w3">'
                '<path d="M12 5v14" data-woven-part="part-2" data-woven-id="w4"></path></svg>Add</button>')
    return root + "Save &#8594;</button>"


class EditorInstances(Base):
    """What the editor's Insert component writes: same stamp, browser serialization, editor attributes."""

    def setUp(self):
        Base.setUp(self)
        g = os.path.join(self.ds, "gallery.html")
        # a disabled specimen of its own, so disabled="" meets a valueless attribute
        self.write(g, self.read(g).replace(
            '<span class="lbl">icon + text</span></div>',
            '<span class="lbl">icon + text</span></div><div class="vcell"><button class="btn btn--primary" disabled>Save &#8594;</button>'
            '<span class="lbl">locked</span></div>'))
        self.store = ds_paste.ensure_snippets(self.ds, chrome=False)

    def test_check_is_clean(self):
        body = editor_instance(self.store.get("c-button/locked")) + editor_instance(self.store.get("c-button/icon-text"), svg=True)
        self.write(self.page, PAGE.format(body=body))
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])

    def test_update_carries_the_editor_attributes(self):
        self.write(self.page, PAGE.format(body=editor_instance(self.store.get("c-button/icon-text"), svg=True)))
        g = os.path.join(self.ds, "gallery.html")
        self.write(g, self.read(g).replace('<path d="M12 5v14"/>', '<path d="M5 12h14"/>'))
        self.store = ds_paste.ensure_snippets(self.ds, chrome=False)
        n, f = ds_paste.update_file(self.page, self.store)
        self.assertEqual((n, f), (1, []))
        out = self.read(self.page)
        self.assertIn('<path d="M5 12h14"/>', out)       # the icon follows the snippet
        for attr in ('data-woven-component="kit:c-button/icon-text"', 'data-woven-instance="w2"', 'data-th-ins="k1"', 'data-woven-id="w1"'):
            self.assertIn(attr, out)
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])


def saved_edits(ops):
    """The editor's replay block, shaped like editor/app.js _injectInspectorPatch writes it."""
    return ('<script data-th-patch="1">(function(){var OPS=' + json.dumps(ops, separators=(",", ":")).replace("<", "\\u003c") +
            ';if(!OPS||!OPS.length)return;})();</script>')


class SavedEdits(Base):
    """Inserted components live in the editor's saved edits until they are folded into the markup."""

    def page_with(self, html):
        ops = [{"type": "style", "selector": "body", "styles": {"color": "red"}},
               {"type": "insert", "anchor": "body > p", "position": "after", "key": "k1", "html": html}]
        self.write(self.page, PAGE.format(body="").replace("</body>", saved_edits(ops) + "</body>"))

    def test_check_reads_inserted_instances(self):
        self.page_with(editor_instance(self.store.get("c-button/icon-text"), svg=True))
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])
        self.page_with(editor_instance(self.store.get("c-button/icon-text"), svg=True).replace('class="btn btn--primary"', 'class="btn btn--big"'))
        f = ds_paste.check_file(self.page, self.store)
        self.assertEqual([x.level for x in f], ["error"])
        self.assertIn("in the editor's saved edits: c-button/icon-text: the root lost class btn--primary", f[0].msg)

    def test_update_rewrites_the_saved_edit(self):
        self.page_with(editor_instance(self.store.get("c-button/icon-text"), svg=True))
        g = os.path.join(self.ds, "gallery.html")
        self.write(g, self.read(g).replace('<button class="btn btn--primary"><svg', '<button class="btn btn--primary btn--icon"><svg'))
        self.store = ds_paste.ensure_snippets(self.ds, chrome=False)
        self.assertTrue(any("predate" in x.msg for x in ds_paste.check_file(self.page, self.store)))
        n, f = ds_paste.update_file(self.page, self.store)
        self.assertEqual((n, f), (1, []))
        m, ops = ds_paste.saved_edits(self.read(self.page))
        self.assertNotIn("<", m.group(2))                # still safe inside <script>
        self.assertEqual(ops[0], {"type": "style", "selector": "body", "styles": {"color": "red"}})
        self.assertIn('class="btn btn--primary btn--icon"', ops[1]["html"])
        self.assertIn('data-ds-paste="c-button/icon-text@' + self.store.get("c-button/icon-text")["hash"] + '"', ops[1]["html"])
        self.assertIn('data-th-ins="k1"', ops[1]["html"])  # the replay still knows it already ran
        self.assertEqual(ds_paste.check_file(self.page, self.store), [])


class Portable(Base):
    def test_ds_copy_runs_without_woven(self):
        self.write(self.page, PAGE.format(body='<ds-paste ref="c-button/primary" root="Hi"></ds-paste>'))
        tool = os.path.join(self.ds, "paste", "ds_paste.py")
        r = subprocess.run([sys.executable, "-I", tool, "expand", self.page], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('data-ds-paste="c-button/primary@', self.read(self.page))
        r = subprocess.run([sys.executable, "-I", tool, "check", self.page], stdout=subprocess.PIPE)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()

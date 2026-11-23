"""The outline of an agent's file write, drawn above the working avatar.

Run: python3 -m unittest discover -s editor/tests -p test_write_outline.py -v
"""

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import write_outline as wo

PAGE = """<!doctype html><html><head><title>t</title><style>.a{}</style></head><body>
<nav><a href="#">Home</a></nav><h1>Orders <span>3</span></h1>
<form><label>Name</label><input name=q><input type="checkbox"><select><option>a</option></select>
<button class="b">Save the order now please</button></form>
<h2>${title}</h2><img src=x><!-- <table> --><script>var a = "<div>";</script></body></html>"""


class OutlineTest(unittest.TestCase):
    def test_html_write(self):
        tags = wo.outline("Write", {"file_path": "/p/source/sample/a.html", "content": PAGE})
        self.assertEqual(tags, [["nav", ""], ["a", "Home"], ["h1", "Orders"], ["form", ""], ["label", "Name"],
                                ["input", "text"], ["input", "checkbox"], ["select", ""],
                                ["button", "Save the order now"], ["h2", ""], ["img", ""]])

    def test_edit_and_multiedit(self):
        self.assertEqual(wo.outline("Edit", {"file_path": "a.html", "old_string": "<p>", "new_string": "<button>Go</button>"}), [["button", "Go"]])
        self.assertEqual(wo.outline("MultiEdit", {"file_path": "a.html", "edits": [{"new_string": "<h3>A</h3>"}, {"new_string": "<p>b</p>"}]}),
                         [["h3", "A"], ["p", ""]])

    def test_other_files(self):
        self.assertEqual(wo.outline("Write", {"file_path": "s/styles.css", "content": ".a{}"}), [["css", ""]])
        # Markup built in a script still names its elements.
        self.assertEqual(wo.outline("Write", {"file_path": "s/app.js", "content": "el.innerHTML = '<div><button>Add</button></div>';"}),
                         [["div", ""], ["button", "Add"]])
        self.assertEqual(wo.outline("Write", {"file_path": "s/app.js", "content": "if (a < b) run();"}), [["js", ""]])
        self.assertEqual(wo.outline("Read", {"file_path": "a.html"}), [])
        self.assertEqual(wo.outline("Write", {"file_path": "Makefile", "content": "x"}), [])

    def test_long_write_is_whole(self):
        # The caller keeps the tail and the count.
        tags = wo.outline("Write", {"file_path": "a.html", "content": "<p>x</p>" * 500})
        self.assertEqual(len(tags), 500)


def frames(name, tool_input, size=7, parent=None, index=1):
    """The CLI's partial frames for one tool call: the input's JSON text in
    pieces of `size` characters, the way the model types it."""
    raw = json.dumps(tool_input)
    wrap = lambda ev: {"type": "stream_event", "event": ev, "parent_tool_use_id": parent}
    out = [wrap({"type": "content_block_start", "index": index,
                 "content_block": {"type": "tool_use", "id": "toolu_1", "name": name, "input": {}}})]
    for i in range(0, len(raw), size):
        out.append(wrap({"type": "content_block_delta", "index": index,
                         "delta": {"type": "input_json_delta", "partial_json": raw[i:i + size]}}))
    out.append(wrap({"type": "content_block_stop", "index": index}))
    return out


class StreamTest(unittest.TestCase):
    def run_frames(self, fr, step=1.0):
        t, now, ups = wo.stream_new(), 0.0, []
        for f in fr:
            now += step
            u = wo.stream_feed(t, f, now)
            if u:
                ups.append(u)
        return t, ups

    def test_write_grows_and_names_the_half_typed_element(self):
        t, ups = self.run_frames(frames("Write", {"file_path": "/p/source/sample/a.html", "content": PAGE}))
        self.assertTrue(len(ups) > 6)
        counts = [len(u["tags"]) for u in ups]
        self.assertEqual(counts, sorted(counts), "elements are only added")
        self.assertEqual(ups[-1]["tags"], wo.outline("Write", {"file_path": "a.html", "content": PAGE}),
                         "the typed write ends as the complete write")
        self.assertEqual(ups[-1]["partial"], "")
        self.assertEqual(ups[-1]["path"], "/p/source/sample/a.html")
        self.assertEqual({u["toolUseId"] for u in ups}, {"toolu_1"})
        partials = [u["partial"] for u in ups]
        self.assertIn("button", partials, "a button is named while its tag or label is still open")
        self.assertIn("input", partials)
        # Text that is still being typed is never shown as a finished label.
        for u in ups[:-1]:
            for tag, hint in u["tags"]:
                if tag == "button":
                    self.assertEqual(hint, "Save the order now")
        self.assertEqual(t["blocks"], {}, "a finished call is dropped")

    def test_escapes_cut_in_the_middle(self):
        text = '<p class="a">line\n\u00e9 "q"</p><button>Go</button>'
        for size in (1, 2, 3, 5):
            _, ups = self.run_frames(frames("Write", {"file_path": "a.html", "content": text}, size=size))
            self.assertEqual(ups[-1]["tags"], [["p", ""], ["button", "Go"]], size)

    def test_edit_multiedit_and_throttle(self):
        _, ups = self.run_frames(frames("Edit", {"file_path": "a.html", "old_string": "<h1>Old</h1>", "new_string": "<h2>New</h2><p>x</p>"}))
        self.assertEqual(ups[-1]["tags"], [["h2", "New"], ["p", ""]], "old_string is not read")
        _, ups = self.run_frames(frames("MultiEdit", {"file_path": "a.html", "edits": [
            {"old_string": "a", "new_string": "<h3>A</h3>"}, {"old_string": "b", "new_string": "<img src=x>"}]}))
        self.assertEqual(ups[-1]["tags"], [["h3", "A"], ["img", ""]])
        # Pieces that arrive faster than the read interval are read once, at the end.
        _, ups = self.run_frames(frames("Write", {"file_path": "a.html", "content": PAGE}), step=0.001)
        self.assertLessEqual(len(ups), 3)
        self.assertEqual(len(ups[-1]["tags"]), 11)

    def test_other_frames_are_ignored(self):
        t = wo.stream_new()
        for f in frames("Read", {"file_path": "a.html"}) + [{"type": "stream_event", "event": {"type": "message_start"}},
                                                             {"type": "stream_event"}, {"type": "assistant"}]:
            self.assertIsNone(wo.stream_feed(t, f, 1.0))
        # A subagent's write is its own block, and a new message clears stale ones.
        sub = frames("Write", {"file_path": "a.html", "content": "<h1>Hi</h1><p>x</p>"}, parent="toolu_parent")
        wo.stream_feed(t, sub[0], 1.0)
        self.assertEqual(len(t["blocks"]), 1)
        wo.stream_feed(t, {"type": "stream_event", "event": {"type": "message_start"}, "parent_tool_use_id": "toolu_parent"}, 2.0)
        self.assertEqual(t["blocks"], {})


if __name__ == "__main__":
    unittest.main()


class PreviewTest(unittest.TestCase):
    """The real markup the card draws: the page's styles and the end of the body."""

    def test_page_write(self):
        html = wo.preview("Write", {"file_path": "/p/source/sample/a.html", "content": PAGE.replace("<body>", '<body class="app dark">')
                                    .replace("<head>", '<head><link rel="stylesheet" href="styles.css">')})
        self.assertEqual(html["head"], '<link rel="stylesheet" href="styles.css"><style>.a{}</style>')
        self.assertEqual(html["bodyClass"], "app dark")
        self.assertIn('<button class="b">Save the order now please</button>', html["body"])
        self.assertNotIn("<script", html["body"])
        self.assertNotIn("<table>", html["body"], "comments are removed")
        self.assertNotIn("</body>", html["body"])

    def test_long_body_keeps_its_end_inside_its_ancestors(self):
        page = '<html><head></head><body><main class="wrap"><ul class="list">' + "<li><p>row</p></li>" * 2000 + '</ul><section class="card"><h2>Tiers</h2>'
        html = wo._preview_of("a.html", page + '<button class="btn">Add ti', True)
        self.assertLess(len(html["body"]), 12500)
        self.assertTrue(html["body"].startswith('<main class="wrap"><ul class="list">'), html["body"][:60])
        self.assertTrue(html["body"].endswith('<section class="card"><h2>Tiers</h2><button class="btn">Add ti'))
        # A tag that is still being typed is left out.
        html = wo._preview_of("a.html", page + '<button class="bt', True)
        self.assertTrue(html["body"].endswith("<h2>Tiers</h2>"))

    def test_fragment_head_only_and_other_files(self):
        self.assertEqual(wo.preview("Edit", {"file_path": "a.html", "new_string": "<button>Go</button>"}),
                         {"head": "", "body": "<button>Go</button>", "bodyClass": ""})
        self.assertIsNone(wo._preview_of("a.html", "<!doctype html><html><head><style>.a{}</sty", True), "still in the head")
        self.assertIsNone(wo.preview("Write", {"file_path": "a.css", "content": ".a{}"}))
        self.assertIsNone(wo.preview("Read", {"file_path": "a.html"}))

    def test_stream_carries_it(self):
        _, ups = StreamTest().run_frames(frames("Write", {"file_path": "a.html", "content": PAGE}))
        self.assertIn("<h1>Orders", ups[-1]["html"]["body"])
        self.assertTrue(any(u["html"] and u["html"]["body"].endswith("<h1>Orders ") or (u["html"] and "<h1>Or" in u["html"]["body"]) for u in ups))


class DaemonTest(unittest.TestCase):
    """How serve.py keeps a run's write: one id from the first typed piece to
    the complete call, project-relative, and only the tail of a long write."""

    def test_run_writing_set(self):
        import types
        import serve
        st = types.SimpleNamespace(writing=None, project_root="/p", project_id=None, run_id="r1")
        serve._run_writing_set(st, "toolu_1", "/p/source/sample/a.html", [["nav", ""]], "button")
        self.assertEqual(st.writing, {"path": "source/sample/a.html", "toolUseId": "toolu_1", "id": 1,
                                      "tags": [["nav", ""]], "n": 1, "partial": "button", "done": False})
        # The complete call of the same tool use keeps the id, and is done.
        serve._run_writing_set(st, "toolu_1", "/p/source/sample/a.html", [["p", ""]] * 200, "", None, True)
        self.assertEqual((st.writing["id"], st.writing["n"], len(st.writing["tags"]), st.writing["done"]), (1, 200, wo.MAX_TAGS, True))
        serve._run_writing_set(st, "toolu_2", "/p/source/sample/b.html", [["h1", "B"]], "")
        self.assertEqual(st.writing["id"], 2)
        # Outside the project, or nothing to draw: unchanged.
        serve._run_writing_set(st, "toolu_3", "/elsewhere/c.html", [["h1", "C"]], "")
        serve._run_writing_set(st, "toolu_3", "/p/source/sample/c.html", [], "")
        self.assertEqual(st.writing["id"], 2)

    def test_cli_is_asked_for_partial_frames(self):
        import serve
        self.assertIn("--include-partial-messages", serve.AGENT_DEFS["claude"]["args"])

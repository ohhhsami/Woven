"""The <updated-screens> block an agent ends a reply with, folded out of a
run's events one at a time.

Run: python3 -m unittest discover -s editor/tests -p test_updated_screens.py -v
"""

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updated_screens as us

BLOCK = """Done.
<updated-screens>
[{"page": "source/sample-portal/orders.html", "label": "Orders, filter open",
  "search": "role=manager", "hash": "open",
  "steps": [{"t": "click", "sel": "#filter-toggle"}, {"t": "key", "sel": "#q", "key": "Tab"},
            {"t": "select", "sel": "#status", "value": "late"}, {"t": "hover", "sel": "#x"}]},
 {"page": "source/sample-portal/.detached-n1-orders.html", "label": "copy"},
 {"page": "../secrets.html", "label": "outside"},
 {"page": "source/sample-portal/styles.css", "label": "not a page"}]
</updated-screens>"""


class ParseTest(unittest.TestCase):
    def test_cleans_and_drops(self):
        screens = us.parse(BLOCK)
        self.assertEqual(len(screens), 1)
        s = screens[0]
        self.assertEqual(s["page"], "source/sample-portal/orders.html")
        self.assertEqual(s["search"], "?role=manager")
        self.assertEqual(s["hash"], "#open")
        # An unknown key and an unknown step kind are dropped, the rest kept.
        self.assertEqual(s["steps"], [{"t": "click", "sel": "#filter-toggle"},
                                      {"t": "select", "sel": "#status", "value": ["late"]}])

    def test_last_block_wins_and_bad_json_is_no_block(self):
        two = BLOCK + '\n<updated-screens>[{"page":"source/sample-portal/b.html","label":"B"}]</updated-screens>'
        self.assertEqual([s["page"] for s in us.parse(two)], ["source/sample-portal/b.html"])
        self.assertEqual(us.parse("<updated-screens>[{oops</updated-screens>"), [])
        self.assertEqual(us.parse("no block here"), [])

    def test_fenced_body_and_duplicates(self):
        text = '<updated-screens>\n```json\n[{"page":"source/sample/a.html"},{"page":"source/sample/a.html"}]\n```\n</updated-screens>'
        self.assertEqual([s["page"] for s in us.parse(text)], ["source/sample/a.html"])


class FeedTest(unittest.TestCase):
    def test_turn(self):
        t = us.new_tracker()
        half = len(BLOCK) // 2
        # A tag split across two deltas still reads; a subagent's text does not count.
        t = us.feed(t, "agent", {"type": "text_delta", "delta": BLOCK[:half]})
        t = us.feed(t, "agent", {"type": "text_delta", "delta": "<updated-screens>[]</updated-screens>", "sidechain": True})
        t = us.feed(t, "agent", {"type": "text_delta", "delta": BLOCK[half:]})
        self.assertEqual(t["screens"], [])
        t = us.feed(t, "agent", {"type": "status", "label": "done", "sidechain": True})
        self.assertEqual(t["screens"], [])
        t = us.feed(t, "agent", {"type": "status", "label": "done"})
        self.assertEqual([s["page"] for s in t["screens"]], ["source/sample-portal/orders.html"])
        self.assertEqual(t["buf"], "")
        # The next message starts a new turn: the old list is gone.
        t = us.feed(t, "user_message", {"text": "more"})
        self.assertEqual(t["screens"], [])
        t = us.feed(t, "agent", {"type": "status", "label": "done", "result": "Changed nothing."})
        self.assertEqual(t["screens"], [])

    def test_result_only_runtime(self):
        t = us.feed(us.new_tracker(), "agent", {"type": "status", "label": "done", "result": BLOCK})
        self.assertEqual(len(t["screens"]), 1)


class OpenedTest(unittest.TestCase):
    def test_tool_calls_record_the_address_each_page_was_opened_at(self):
        t = us.new_tracker()
        # A subagent's check counts, Woven's own query keys do not.
        t = us.feed(t, "agent", {"type": "tool_use", "sidechain": True, "parentToolUseId": "x",
                                 "input": {"url": "/source/sample-portal/orders.html?project=sample-portal&id=o1&edit=1"}})
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"command": 'curl --data-urlencode "page=sample-portal/list.html?role=manager#open" x'}})
        # No query and no hash is not an address worth keeping.
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"file_path": "/x/source/sample-portal/plain.html"}})
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"url": "/source/sample-portal/only.html?project=sample-portal"}})
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"url": "/source/sample-portal/.detached-n1-a.html?id=1"}})
        self.assertEqual(us.opened(t), [
            {"path": "sample-portal/orders.html", "search": "?id=o1&edit=1", "hash": ""},
            {"path": "sample-portal/list.html", "search": "?role=manager", "hash": "#open"}])
        # The last address wins and moves to the end; the turn's end keeps them.
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"url": "/source/sample-portal/orders.html?id=o2"}})
        t = us.feed(t, "agent", {"type": "status", "label": "done"})
        self.assertEqual([o["path"] + o["search"] for o in us.opened(t)],
                         ["sample-portal/list.html?role=manager", "sample-portal/orders.html?id=o2"])
        # A new turn starts clean.
        self.assertEqual(us.opened(us.feed(t, "user_message", {})), [])


    def test_a_check_keeps_the_state_the_change_shows_in(self):
        t = us.new_tracker()
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"url": "/source/sample-portal/orders.html?id=o1"}})
        us.note_check(t, "source/sample-portal/orders.html", "project=sample-portal&id=o1&edit=1", [
            "click #x",
            {"label": "plain", "query": "id=o9"},
            {"label": "Notes tab, add dialog", "query": "id=o2", "steps": [
                {"type": "click", "selector": ".tab[data-pane='notes']"}, {"type": "hover", "selector": "#tip"},
                {"type": "fill", "selector": "#q", "value": "late"}, {"type": "check", "selector": "#all"},
                {"type": "key", "selector": "#q", "key": "Tab"}]},
            {"label": "second", "steps": [{"type": "click", "selector": "#other"}]}])
        # The first state with steps; its query wins key by key; a check's
        # entry replaces the plain address of the same page.
        self.assertEqual(us.opened(t), [{
            "path": "sample-portal/orders.html", "search": "?id=o2&edit=1", "hash": "", "label": "Notes tab, add dialog",
            "steps": [{"t": "click", "sel": ".tab[data-pane='notes']"}, {"t": "input", "sel": "#q", "value": "late"},
                      {"t": "click", "sel": "#all"}]}])
        # No state with steps: the address alone. A later tool call does not undo it.
        us.note_check(t, "sample-portal/list.html", "role=manager", None)
        t = us.feed(t, "agent", {"type": "tool_use", "input": {"url": "/source/sample-portal/orders.html?id=o7"}})
        self.assertEqual([(o["path"], o["search"], len(o.get("steps") or [])) for o in us.opened(t)],
                         [("sample-portal/orders.html", "?id=o2&edit=1", 3), ("sample-portal/list.html", "?role=manager", 0)])
        us.note_check(t, "source/sample-portal/.detached-n1-a.html", "id=1", None)
        us.note_check(t, "source/sample-portal/styles.css", "id=1", None)
        self.assertEqual(len(us.opened(t)), 2)


class NotesTest(unittest.TestCase):
    def test_flow_edges_follow_the_kept_screens(self):
        # `to` names a position in the block: entries dropped or merged move
        # the positions, so each edge is mapped to the screen it became.
        block = "<updated-screens>" + json.dumps([
            {"page": "source/sample-portal/list.html", "label": "List",
             "flow": [{"sel": "#open", "to": 2, "text": "Open order"}, {"sel": "#self", "to": 0},
                      {"sel": "#gone", "to": 1}, {"to": 9}, {"to": True}, {"sel": "#x", "to": "2"}]},
            {"page": "nope.html"},
            {"page": "source/sample-portal/order.html", "label": "Order",
             "flow": [{"sel": "", "to": 3, "text": "Back"}]},
            {"page": "source/sample-portal/list.html", "label": "List again"},
        ]) + "</updated-screens>"
        first, second = us.parse(block)
        self.assertEqual(first["flow"], [{"sel": "#open", "to": 1, "text": "Open order"}])
        self.assertEqual(second["flow"], [{"sel": "", "to": 0, "text": "Back"}])
        self.assertIn("`flow`", us.FLOW_MESSAGE)

    def test_canvas_parts(self):
        self.assertEqual(us.canvas_parts(True), {"notes"})
        self.assertEqual(us.canvas_parts("1"), {"notes"})
        self.assertEqual(us.canvas_parts("0"), set())
        self.assertEqual(us.canvas_parts("flow, notes,junk"), {"flow", "notes"})
        self.assertEqual(us.canvas_parts(None), set())
        self.assertEqual(us.canvas_message({"flow"}), us.FLOW_MESSAGE)

    def test_notes_are_kept_clean(self):
        notes = [{"sel": "#a", "text": " One. "}, {"sel": "", "text": "Page wide."}, {"sel": "#b"}, "x",
                 {"text": "t" * 900}] + [{"sel": "#n", "text": "more"}] * 9
        block = "<updated-screens>" + __import__("json").dumps(
            [{"page": "source/sample-portal/orders.html", "label": "Orders", "notes": notes},
             {"page": "source/sample-portal/list.html", "label": "List", "notes": []}]) + "</updated-screens>"
        first, second = us.parse(block)
        self.assertEqual(first["notes"][:2], [{"sel": "#a", "text": "One."}, {"sel": "", "text": "Page wide."}])
        # A note with no text is dropped, a long one is cut, and six is the most.
        self.assertEqual(len(first["notes"]), 6)
        self.assertEqual(len(first["notes"][2]["text"]), 400)
        self.assertNotIn("notes", second)

    def test_the_message_names_the_field(self):
        self.assertIn("`notes`", us.NOTES_MESSAGE)
        self.assertIn("<updated-screens>", us.NOTES_MESSAGE)
        self.assertNotIn("\u2014", us.NOTES_MESSAGE)


if __name__ == "__main__":
    unittest.main()

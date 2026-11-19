"""The outline of an agent's file write, drawn above the working avatar.

Run: python3 -m unittest discover -s editor/tests -p test_write_outline.py -v
"""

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

    def test_cap(self):
        tags = wo.outline("Write", {"file_path": "a.html", "content": "<p>x</p>" * 500})
        self.assertEqual(len(tags), wo.MAX_TAGS)


if __name__ == "__main__":
    unittest.main()

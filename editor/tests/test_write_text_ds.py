"""POST /__write_text writes the design-system files a page loads, so the code
panel can save a page's CSS wherever it lives (serve.H._write_ds_text):

- a component DS's build/ (and its mirrored root gallery) is generated and refused;
- a component DS's block file is written and build/ is rebuilt from it;
- a document DS's styles.css goes through the trio writer (new version, mirror);
- any other DS file (a legacy sheet) is written as is.

Runs the production handler on a throwaway in-process server against a temp
project in single-project mode; the daemon itself is never started.
"""

import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

EDITOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, EDITOR)
import serve  # noqa: E402  - module guards its startup on __main__


class Quiet(serve.H):
    def log_message(self, *args):
        pass


class WriteDesignSystemText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="write-text-ds-")
        self.addCleanup(shutil.rmtree, self.root, True)
        for p in (patch.object(serve, "WORKSPACE_DIR", None), patch.object(serve, "DEFAULT_PROJECT_ROOT", self.root)):
            p.start()
            self.addCleanup(p.stop)

    def read(self, rel):
        with open(os.path.join(self.root, rel), encoding="utf-8") as f:
            return f.read()

    def put(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def write(self, rel, text):
        url = "http://127.0.0.1:%d/__write_text?project=fixture" % self.server.server_address[1]
        req = urllib.request.Request(url, data=json.dumps({"path": rel, "text": text}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def component_ds(self, ds_id="kit"):
        dest = os.path.join(self.root, "design-systems", ds_id)
        shutil.copytree(serve.DEFAULT_COMPONENT_DS_DIR, dest,
                        ignore=shutil.ignore_patterns("build", "__pycache__", ".DS_Store"))
        sys.path.insert(0, os.path.join(EDITOR, "tools", "ds"))
        import build_ds
        _ds, wrote = build_ds.build(dest)
        self.assertTrue(wrote, "the bundled component DS builds")
        return "design-systems/" + ds_id

    def test_component_block_rebuilds_the_generated_sheet(self):
        ds = self.component_ds()
        block = ds + "/components/alert/style.css"
        text = self.read(block) + "\n.alert { outline: 3px dotted rgb(1, 2, 3); }\n"
        status, body = self.write(block, text)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.read(block), text)
        self.assertIn("rgb(1, 2, 3)", self.read(ds + "/build/ds.css"), "build/ds.css follows the block")
        self.assertIn(ds + "/build/ds.css", body.get("rebuilt") or [])

    def test_component_generated_files_are_refused(self):
        ds = self.component_ds()
        before = self.read(ds + "/build/ds.css")
        for rel in (ds + "/build/ds.css", ds + "/gallery.html"):
            status, body = self.write(rel, "/* hand edit */")
            self.assertEqual(status, 400, rel)
            self.assertIn("block", body.get("error", ""))
        self.assertEqual(self.read(ds + "/build/ds.css"), before)

    def test_legacy_sheet_is_written_as_is(self):
        ds = self.component_ds()
        status, body = self.write(ds + "/_legacy/styles.css", ".x { color: red; }\n")
        self.assertEqual(status, 200, body)
        self.assertEqual(self.read(ds + "/_legacy/styles.css"), ".x { color: red; }\n")
        self.assertEqual(body.get("rebuilt"), [], "a legacy sheet is not a block: no rebuild")

    def test_document_trio_file_goes_through_the_trio_writer(self):
        self.put("design-systems/doc/styles.css", ".a { color: red; }\n")
        self.put("design-systems/doc/gallery.html", "<!doctype html><p>gallery</p>\n")
        self.put("design-systems/doc/DESIGN.md", "# Doc\n")
        self.put("design-systems/doc/meta.json", json.dumps({"id": "doc", "version": "old", "label": "v3"}))
        status, body = self.write("design-systems/doc/styles.css", ".a { color: blue; }\n")
        self.assertEqual(status, 200, body)
        self.assertEqual(self.read("design-systems/doc/styles.css"), ".a { color: blue; }\n")
        self.assertEqual(self.read("design-systems/doc/gallery.html"), "<!doctype html><p>gallery</p>\n")
        meta = json.loads(self.read("design-systems/doc/meta.json"))
        self.assertNotEqual(meta.get("version"), "old")
        self.assertEqual(meta.get("version"), body.get("version"))
        self.assertIn("color: blue", self.read("editor/design-systems/doc.js"), "the editor mirror follows")

    def test_document_other_file_is_written_as_is(self):
        self.put("design-systems/doc/meta.json", json.dumps({"id": "doc"}))
        status, body = self.write("design-systems/doc/shells/app.css", ".shell {}\n")
        self.assertEqual(status, 200, body)
        self.assertEqual(self.read("design-systems/doc/shells/app.css"), ".shell {}\n")

    def test_bad_paths_are_refused(self):
        self.put("design-systems/doc/meta.json", json.dumps({"id": "doc"}))
        for rel in ("design-systems/doc/../../x.css", "design-systems/doc/a.png", "design-systems/Bad/x.css",
                    "design-systems/none/x.css", "design-systems/doc", "editor/app.js"):
            status, _body = self.write(rel, "x")
            self.assertIn(status, (400, 404), rel)
        self.assertFalse(os.path.exists(os.path.join(self.root, "x.css")))

    def test_same_source_text_leaves_the_file_alone(self):
        # A node re-syncs its canonical file on every mount; the same text
        # must not move the file's mtime (the file watcher would see a change).
        rel = "source/sample/palette-n1.json"
        status, body = self.write(rel, '{"swatches": []}')
        self.assertEqual(status, 200, body)
        p = os.path.join(self.root, rel)
        os.utime(p, ns=(1_000_000_000, 1_000_000_000))
        status, body = self.write(rel, '{"swatches": []}')
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("unchanged"), body)
        self.assertEqual(os.stat(p).st_mtime_ns, 1_000_000_000)
        status, body = self.write(rel, '{"swatches": [1]}')
        self.assertEqual(status, 200, body)
        self.assertFalse(body.get("unchanged"), body)
        self.assertEqual(self.read(rel), '{"swatches": [1]}')


if __name__ == "__main__":
    unittest.main()

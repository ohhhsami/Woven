"""GET /design-systems/<id>/paste/snippets.json builds a document DS's paste
snippets on demand (serve.H._ensure_paste_snippets), so the editor's Insert
component stamps data-ds-paste in projects no agent has pasted into yet.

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
sys.path.insert(0, os.path.join(EDITOR, "tools", "ds"))
import serve      # noqa: E402  - module guards its startup on __main__
import ds_paste   # noqa: E402

GALLERY = """<!doctype html><html><head><link rel="stylesheet" href="styles.css"></head><body>
<section class="comp" id="c-button"><div class="comp__bar"><h3>Button</h3><code>.btn .btn--*</code></div>
  <div class="vcell"><button class="btn btn--primary">Button</button><span class="lbl">primary</span></div>
</section></body></html>
"""


class Quiet(serve.H):
    def log_message(self, *args):
        pass


class PasteSnippetsOnDemand(unittest.TestCase):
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
        self.root = tempfile.mkdtemp(prefix="ds-paste-serve-")
        self.addCleanup(shutil.rmtree, self.root, True)
        for p in (patch.object(serve, "WORKSPACE_DIR", None), patch.object(serve, "DEFAULT_PROJECT_ROOT", self.root)):
            p.start()
            self.addCleanup(p.stop)

    def ds(self, ds_id, gallery=GALLERY, meta=None):
        d = os.path.join(self.root, "design-systems", ds_id)
        os.makedirs(d)
        if gallery is not None:
            with open(os.path.join(d, "gallery.html"), "w", encoding="utf-8") as f:
                f.write(gallery)
        with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta or {"id": ds_id}, f)
        return d

    def get(self, ds_id):
        url = "http://127.0.0.1:%d/design-systems/%s/paste/snippets.json?project=fixture" % (self.server.server_address[1], ds_id)
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.status, r.headers.get("Content-Type", ""), json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), None

    def test_builds_when_missing(self):
        d = self.ds("kit")
        status, ctype, data = self.get("kit")
        self.assertEqual(status, 200)
        self.assertIn("json", ctype)
        self.assertEqual([s["id"] for f in data["families"] for s in f["snippets"]], ["c-button/primary"])
        for name in ("snippets.json", "SNIPPETS.md", "ds_paste.py"):
            self.assertTrue(os.path.isfile(os.path.join(d, "paste", name)), name)

    def test_rebuilds_after_a_gallery_change(self):
        d = self.ds("kit")
        before = self.get("kit")[2]["families"][0]["snippets"][0]["hash"]
        with open(os.path.join(d, "gallery.html"), "w", encoding="utf-8") as f:
            f.write(GALLERY.replace('class="btn btn--primary"', 'class="btn btn--primary btn--v2"'))
        after = self.get("kit")[2]["families"][0]["snippets"][0]
        self.assertNotEqual(after["hash"], before)
        self.assertIn("btn--v2", after["html"])
        self.assertIn(before, ds_paste.Store(d).history)

    def test_no_gallery_or_component_ds_stays_404(self):
        bare = self.ds("bare", gallery=None)
        comp = self.ds("blocks", meta={"id": "blocks", "kind": "component"})
        self.assertEqual(self.get("bare")[0], 404)
        self.assertEqual(self.get("blocks")[0], 404)
        self.assertFalse(os.path.exists(os.path.join(bare, "paste")))
        self.assertFalse(os.path.exists(os.path.join(comp, "paste")))
        self.assertEqual(self.get("missing")[0], 404)

    def test_a_failed_build_never_fails_the_request(self):
        self.ds("kit")
        with patch.object(ds_paste, "ensure_snippets", side_effect=RuntimeError("chrome crashed")):
            self.assertEqual(self.get("kit")[0], 404)     # nothing built yet: the editor falls back to the gallery
        self.assertEqual(self.get("kit")[0], 200)


if __name__ == "__main__":
    unittest.main()

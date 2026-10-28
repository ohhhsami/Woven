"""POST /__native_file_picker?images=attach copies a picked image into the
project's attachments/ (the chat composer's one "Attach files" row shows it
as an image pill) and leaves every other file as a by-reference entry.
Without the flag nothing is copied. /__attachment still stores pasted bytes
through the same helper, with byte-identical re-sends deduped.

Runs the production handler on a throwaway in-process server against a temp
project in single-project mode, with osascript stubbed to return the picked
paths; the daemon itself is never started.
"""

import base64
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest.mock import patch

EDITOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, EDITOR)
import serve  # noqa: E402  - module guards its startup on __main__

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


class Quiet(serve.H):
    def log_message(self, *args):
        pass


class PickerAttachesImages(unittest.TestCase):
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
        self.root = tempfile.mkdtemp(prefix="picker-attach-proj-")
        self.disk = tempfile.mkdtemp(prefix="picker-attach-disk-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(shutil.rmtree, self.disk, True)
        self.png = os.path.join(self.disk, "Screen Shot.png")
        self.md = os.path.join(self.disk, "notes.md")
        with open(self.png, "wb") as f:
            f.write(PNG)
        with open(self.md, "w") as f:
            f.write("# notes\n")
        real_run = subprocess.run
        picked = self.png + "\n" + self.md + "\n"

        def fake_run(args, *a, **kw):
            if args and args[0] == "osascript":
                return subprocess.CompletedProcess(args, 0, stdout=picked.encode(), stderr=b"")
            return real_run(args, *a, **kw)

        for p in (
            patch.object(serve, "WORKSPACE_DIR", None),
            patch.object(serve, "DEFAULT_PROJECT_ROOT", self.root),
            patch.object(serve.sys, "platform", "darwin"),
            patch.object(serve.subprocess, "run", side_effect=fake_run),
        ):
            p.start()
            self.addCleanup(p.stop)

    def post(self, path, body=None):
        url = "http://127.0.0.1:%d%s" % (self.server.server_address[1], path)
        data = json.dumps(body).encode() if body is not None else b""
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def test_image_becomes_attachment_other_file_stays_reference(self):
        j = self.post("/__native_file_picker?images=attach")
        by_name = {f["name"]: f for f in j["files"]}
        self.assertEqual(set(by_name), {"Screen Shot.png", "notes.md"})
        att = by_name["Screen Shot.png"].get("attachment")
        self.assertIsNotNone(att)
        self.assertTrue(att["path"].startswith("attachments/"), att)
        self.assertEqual(att["mime"], "image/png")
        with open(os.path.join(self.root, att["path"]), "rb") as f:
            self.assertEqual(f.read(), PNG)
        self.assertEqual(by_name["Screen Shot.png"]["path"], self.png)
        self.assertNotIn("attachment", by_name["notes.md"])
        # Picking the same image again reuses the stored copy.
        again = self.post("/__native_file_picker?images=attach")
        att2 = next(f for f in again["files"] if f["name"] == "Screen Shot.png")["attachment"]
        self.assertEqual(att2["path"], att["path"])
        self.assertEqual(len(os.listdir(os.path.join(self.root, "attachments"))), 1)

    def test_without_flag_nothing_is_copied(self):
        j = self.post("/__native_file_picker")
        self.assertTrue(all("attachment" not in f for f in j["files"]))
        self.assertFalse(os.path.exists(os.path.join(self.root, "attachments")))

    def test_pasted_bytes_still_store_and_dedup(self):
        uri = "data:image/png;base64," + base64.b64encode(PNG).decode()
        a = self.post("/__attachment", {"name": "paste.png", "data_uri": uri})
        self.assertTrue(a["path"].startswith("attachments/") and a["path"].endswith("-paste.png"), a)
        b = self.post("/__attachment", {"name": "paste.png", "data_uri": uri})
        self.assertEqual(b["path"], a["path"])
        self.assertTrue(b.get("deduped"))


if __name__ == "__main__":
    unittest.main()

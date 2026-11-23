"""POST /__fs_stamps: one stamp per URL path, for the frame cache.

A stamp changes when the file is written, a path with no file is null, a
folder stands for its index.html, and "@components" is the project library.

Run: python3 -m unittest discover -s editor/tests -p test_fs_stamps.py -v
"""
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import serve


class FsStampsTests(unittest.TestCase):
    def setUp(self):
        self.ws = os.path.realpath(tempfile.mkdtemp())
        self.root = Path(self.ws) / "projects" / "sample-portal"
        (self.root / "source" / "main").mkdir(parents=True)
        (self.root / "editor").mkdir()
        (self.root / "source" / "main" / "index.html").write_text("<html></html>")
        (self.root / "source" / "main" / "my style.css").write_text("body{}")

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def ask(self, paths):
        got = {}
        fake = SimpleNamespace(headers={}, _read_json_body=lambda max_bytes=0: {"paths": paths},
                               _reply=lambda code, body: got.update(code=code, **body))
        fake.translate_path = lambda p: serve.H.translate_path(fake, p)
        with patch.object(serve, "WORKSPACE_DIR", self.ws), patch.object(serve, "PROJECTS_DIR", os.path.join(self.ws, "projects")):
            serve.H._fs_stamps(fake, {"project": ["sample-portal"]})
        return got

    def test_stamps(self):
        paths = ["/source/main/index.html", "/source/main/", "/source/main/my style.css",
                 "/source/main/missing.js", "/source/../../etc/passwd", "@components"]
        got = self.ask(paths)
        self.assertEqual(got["code"], 200)
        s = got["stamps"]
        self.assertTrue(s["/source/main/index.html"])
        self.assertEqual(s["/source/main/"], s["/source/main/index.html"])
        self.assertTrue(s["/source/main/my style.css"])
        self.assertIsNone(s["/source/main/missing.js"])
        self.assertIsNone(s["/source/../../etc/passwd"])
        self.assertIsNone(s["@components"])
        (self.root / "source" / "main" / "index.html").write_text("<html><body>changed</body></html>")
        (self.root / "editor" / "components.json").write_text('{"definitions":[]}')
        again = self.ask(paths)["stamps"]
        self.assertNotEqual(again["/source/main/index.html"], s["/source/main/index.html"])
        self.assertEqual(again["/source/main/my style.css"], s["/source/main/my style.css"])
        self.assertTrue(again["@components"])

    def test_bad_body(self):
        self.assertEqual(self.ask("nope")["code"], 400)


if __name__ == "__main__":
    unittest.main()

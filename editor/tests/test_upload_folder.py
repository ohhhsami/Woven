"""Folder upload into source/<branch>/uploads/ (POST /__upload?dirs=1).

A folder picked in the composer arrives as its files, each named by its path
inside the folder. The daemon keeps that structure, suffixes a folder whose
name is taken, lets later batches merge into the named folder, and the chip's
delete removes the folder whole.

Run: python3 -m unittest discover -s editor/tests -p test_upload_folder.py -v
"""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import serve

BOUNDARY = "testboundary123"


def multipart(files):
    out = b""
    for i, (name, data) in enumerate(files):
        out += (f"--{BOUNDARY}\r\nContent-Disposition: form-data; name=\"file{i}\"; filename=\"{name}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
    return out + f"--{BOUNDARY}--\r\n".encode()


class UploadFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.realpath(self.tmp)
        self.uploads = os.path.join(self.root, "source", "main", "uploads")
        p = patch.object(serve, "resolve_project_root", lambda qs=None, **kw: self.root)
        p.start()
        self.addCleanup(p.stop)

    def call(self, method, qs, body=b""):
        h = object.__new__(serve.H)
        h.headers = {"Content-Type": f"multipart/form-data; boundary={BOUNDARY}", "Content-Length": str(len(body))}
        h.rfile = io.BytesIO(body)
        got = {}
        h._reply = lambda code, payload: got.update(code=code, **payload)
        getattr(h, method)({k: [v] for k, v in qs.items()})
        return got

    def upload(self, files, **qs):
        return self.call("_upload_files", qs, multipart(files))

    def test_folder_keeps_its_structure_and_reports_one_folder(self):
        got = self.upload([("brief/a.txt", b"A"), ("brief/sub/b.txt", b"BB")], dirs="1")
        self.assertEqual(got["code"], 200)
        self.assertEqual(got["folders"], [{"from": "brief", "name": "brief", "path": "uploads/brief", "files": 2, "bytes": 3}])
        with open(os.path.join(self.uploads, "brief", "sub", "b.txt"), "rb") as f:
            self.assertEqual(f.read(), b"BB")

    def test_taken_folder_name_is_suffixed_and_later_batches_merge(self):
        self.upload([("brief/a.txt", b"A")], dirs="1")
        got = self.upload([("brief/a.txt", b"new")], dirs="1")
        name = got["folders"][0]["name"]
        self.assertTrue(name.startswith("brief-"), name)
        got2 = self.upload([(name + "/c.txt", b"C")], dirs="1", merge="1")
        self.assertEqual(got2["folders"][0]["name"], name)
        self.assertEqual(sorted(os.listdir(os.path.join(self.uploads, name))), ["a.txt", "c.txt"])
        with open(os.path.join(self.uploads, "brief", "a.txt"), "rb") as f:
            self.assertEqual(f.read(), b"A")

    def test_traversal_never_leaves_uploads(self):
        got = self.upload([("brief/../../../evil.txt", b"x"), ("../evil2.txt", b"y")], dirs="1")
        self.assertFalse(os.path.exists(os.path.join(self.root, "evil.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "source", "evil2.txt")))
        for dirpath, _, names in os.walk(self.root):
            for n in names:
                self.assertTrue(os.path.join(dirpath, n).startswith(self.uploads), os.path.join(dirpath, n))
        self.assertEqual(got["folders"], [])

    def test_plain_upload_still_flattens_to_a_file(self):
        got = self.upload([("dir/plain.txt", b"P")])
        self.assertEqual(got["files"][0]["path"], "uploads/plain.txt")
        self.assertEqual(got["folders"], [])

    def test_delete_removes_the_folder_whole(self):
        self.upload([("brief/a.txt", b"A"), ("brief/sub/b.txt", b"B")], dirs="1")
        got = self.call("_upload_delete", {"name": "brief", "dir": "1"})
        self.assertEqual(got["code"], 200)
        self.assertFalse(os.path.exists(os.path.join(self.uploads, "brief")))
        self.assertTrue(os.path.isdir(self.uploads))
        self.assertEqual(self.call("_upload_delete", {"name": "brief", "dir": "1"})["code"], 404)


if __name__ == "__main__":
    unittest.main()

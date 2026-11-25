"""Permanent delete in Housekeeping answers at once and deletes in the
background, so a closed window or a repeated delete breaks nothing."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import serve


def _handler(body=None):
    h = object.__new__(serve.H)
    h.out = []
    h._reply = lambda code, payload: h.out.append((code, payload))
    h._read_json_body = lambda: dict(body or {})
    return h


def _wait_idle(timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        with serve._TRASH_PURGE_LOCK:
            if not serve._TRASH_PURGE_ACTIVE:
                return
        time.sleep(0.02)
    raise AssertionError("purge thread did not finish")


class TrashPurgeBackground(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp()
        self.projects = os.path.join(self.ws, "projects")
        self.trash = os.path.join(self.projects, ".trash")
        os.makedirs(self.trash)
        self.patches = [
            patch.object(serve, "WORKSPACE_DIR", self.ws),
            patch.object(serve, "PROJECTS_DIR", self.projects),
            patch.object(serve, "_list_projects", lambda: []),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        _wait_idle()
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.ws, ignore_errors=True)

    def _entry(self, name, code=""):
        d = os.path.join(self.trash, name, "source", "main")
        os.makedirs(d)
        with open(os.path.join(d, "index.html"), "w") as f:
            f.write(code or "<p>hi</p>")
        return os.path.join(self.trash, name)

    def _list(self):
        h = _handler()
        h._project_trash_list()
        return h.out[-1][1]

    def test_purge_hides_entry_at_once_and_deletes_it(self):
        self._entry("sample-20260101-120000")
        self._entry("other-20260101-120000")
        h = _handler({"names": ["sample-20260101-120000"]})
        h._project_trash_purge({})
        code, j = h.out[-1]
        self.assertEqual(code, 200)
        self.assertEqual(j["removed"], ["sample-20260101-120000"])
        self.assertEqual(j["errors"], [])
        # Out of the list straight away, even while the thread still runs.
        names = [it["name"] for it in self._list()["items"]]
        self.assertEqual(names, ["other-20260101-120000"])
        _wait_idle()
        self.assertEqual(sorted(os.listdir(self.trash)), ["other-20260101-120000"])
        self.assertEqual(self._list()["purging"], 0)

    def test_repeated_delete_is_not_a_failure(self):
        self._entry("sample-20260101-120000")
        _handler({"names": ["sample-20260101-120000"]})._project_trash_purge({})
        h = _handler({"names": ["sample-20260101-120000"]})
        h._project_trash_purge({})
        code, j = h.out[-1]
        self.assertEqual(code, 200)
        self.assertEqual(j["errors"], [])
        self.assertEqual(j["removed"], ["sample-20260101-120000"])

    def test_leftover_from_a_restart_is_picked_up(self):
        left = self._entry(serve._TRASH_PURGE_PREFIX + "sample-20260101-120000")
        j = self._list()
        self.assertEqual(j["items"], [])
        _wait_idle()
        self.assertFalse(os.path.exists(left))

    def test_storage_items_only_the_purged_code_names_come_back_once(self):
        self._entry("sample-20260101-120000",
                    "<script>localStorage.setItem('sample.draft', 1); localStorage.setItem('sample.cam.' + id, 1)</script>")
        with patch.object(serve, "EDITOR_DIR", os.path.join(self.ws, "no-editor")):
            h = _handler({"names": ["sample-20260101-120000"],
                          "keys": ["sample.draft", "sample.cam.42", "editor.layout"]})
            h._project_trash_purge({})
            _wait_idle()
        drops = self._list()["storageDrops"]
        self.assertEqual(sorted(drops), ["sample.cam.42", "sample.draft"])
        h = _handler({"keys": drops})
        h._project_trash_storage_done({})
        self.assertEqual(self._list()["storageDrops"], [])
        self.assertFalse(os.path.exists(os.path.join(self.trash, serve._TRASH_DROPS_FILE)))


if __name__ == "__main__":
    unittest.main()

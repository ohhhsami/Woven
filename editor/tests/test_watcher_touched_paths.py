"""The canvas worker badge lights a node whose file a mid-turn run touched.

touched_paths used to hear only of Write/Edit/MultiEdit/NotebookEdit tool
calls, so a run that rewrote a page through its shell (a python string
replace) touched nothing and no node showed the badge. The file watcher now
adds the files it sees change to every run that is mid-turn in that project.

Run: python3 -m unittest discover -s editor/tests -p test_watcher_touched_paths.py -v
"""
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import serve


def _run(root, **kw):
    base = dict(done=False, turn_done=False, process_running=True,
                project_root=root, touched_paths=[], lock=threading.Lock())
    base.update(kw)
    return SimpleNamespace(**base)


class WatcherAttributesWrites(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "sample-portal")
        self.other = os.path.join(self.tmp, "sample")
        os.makedirs(self.root)
        os.makedirs(self.other)

    def _attribute(self, runs, rels):
        with patch.dict(serve.RUNS, runs, clear=True):
            serve._file_watcher_attribute_to_runs(self.root, rels)

    def test_mid_turn_run_in_project_gets_paths(self):
        r = _run(self.root)
        self._attribute({"a": r}, ["source/prototype/page.html"])
        self.assertEqual(r.touched_paths, ["source/prototype/page.html"])

    def test_no_duplicates(self):
        r = _run(self.root, touched_paths=["source/prototype/page.html"])
        self._attribute({"a": r}, ["source/prototype/page.html", "source/prototype/page.css"])
        self.assertEqual(r.touched_paths, ["source/prototype/page.html", "source/prototype/page.css"])

    def test_skips_finished_idle_and_other_project_runs(self):
        done = _run(self.root, done=True)
        idle = _run(self.root, turn_done=True)
        dead = _run(self.root, process_running=False)
        elsewhere = _run(self.other)
        self._attribute({"d": done, "i": idle, "x": dead, "o": elsewhere},
                        ["source/prototype/page.html"])
        for r in (done, idle, dead, elsewhere):
            self.assertEqual(r.touched_paths, [])

    def test_capped(self):
        r = _run(self.root)
        rels = ["source/prototype/a%d.png" % i for i in range(serve._FILE_WATCHER_TOUCHED_CAP + 50)]
        self._attribute({"a": r}, rels)
        self.assertEqual(len(r.touched_paths), serve._FILE_WATCHER_TOUCHED_CAP)


if __name__ == "__main__":
    unittest.main()

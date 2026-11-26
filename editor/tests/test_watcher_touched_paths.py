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


class WatcherCreditsTheWriter(unittest.TestCase):
    """A changed file lights the badge for every mid-turn run, but it is
    credited (own_paths) only to the one run whose turn made a call that can
    write. /__runs names the rest as watchedPaths, and the canvas adds no
    Updated screens frame for them."""

    def setUp(self):
        self.root = os.path.join(tempfile.mkdtemp(), "sample-portal")
        os.makedirs(self.root)
        self.rels = ["source/sample/orders.html"]

    def _attribute(self, runs):
        with patch.dict(serve.RUNS, runs, clear=True):
            serve._file_watcher_attribute_to_runs(self.root, self.rels)

    def _run(self, **kw):
        base = dict(own_paths=set(), turns_completed=2, writer_turn=None)
        base.update(kw)
        return _run(self.root, **base)

    def test_talk_only_turn_is_not_credited(self):
        r = self._run()
        self._attribute({"a": r})
        self.assertEqual(r.touched_paths, self.rels)
        self.assertEqual(serve._runs_watched_paths(r), self.rels)

    def test_shell_call_in_an_earlier_turn_does_not_count(self):
        r = self._run(writer_turn=1)
        self._attribute({"a": r})
        self.assertEqual(serve._runs_watched_paths(r), self.rels)

    def test_the_one_writing_turn_is_credited(self):
        writer, talker = self._run(writer_turn=2), self._run()
        self._attribute({"a": writer, "b": talker})
        self.assertEqual(serve._runs_watched_paths(writer), [])
        self.assertEqual(serve._runs_watched_paths(talker), self.rels)

    def test_path_seen_before_the_shell_call_is_credited_on_the_next_change(self):
        r = self._run()
        self._attribute({"a": r})
        r.writer_turn = 2
        self._attribute({"a": r})
        self.assertEqual(serve._runs_watched_paths(r), [])

    def test_two_writing_turns_credit_nobody(self):
        a, b = self._run(writer_turn=2), self._run(writer_turn=2)
        self._attribute({"a": a, "b": b})
        self.assertEqual(serve._runs_watched_paths(a), self.rels)
        self.assertEqual(serve._runs_watched_paths(b), self.rels)

    def test_tool_names_across_runtimes(self):
        for name in ("Bash", "bash", "exec", "shell", "apply_patch", "Write", "edit", "MultiEdit", "run_shell_command"):
            self.assertTrue(serve._tool_may_write(name), name)
        for name in ("Read", "Grep", "Glob", "WebFetch", "Agent", "mcp__woven__qa_run", None, ""):
            self.assertFalse(serve._tool_may_write(name), name)


class EditorWritesLightNoNode(unittest.TestCase):
    """A node syncing its canonical sidecar (the editor's own write) while an
    agent is mid-turn used to land in that run's touched_paths, and the node
    showed the worker badge until the run ended. An editor write goes to no
    run; an agent's later write to the same file still does."""

    def setUp(self):
        self.root = os.path.join(tempfile.mkdtemp(), "sample-portal")
        self.rel = "source/sample/palette-n1.json"
        os.makedirs(os.path.join(self.root, "source", "sample"))
        self.abs = os.path.join(self.root, self.rel)

    def _write(self, text):
        with open(self.abs, "w", encoding="utf-8") as f:
            f.write(text)

    def _attribute(self, r):
        with patch.dict(serve.RUNS, {"a": r}, clear=True):
            serve._file_watcher_attribute_to_runs(self.root, [self.rel])

    def test_editor_write_goes_to_no_run(self):
        with serve._history_bracket(self.root, [self.rel], kind="ui-edit",
                                    label="t", source="editor"):
            self._write('{"swatches": []}')
        r = _run(self.root)
        self._attribute(r)
        self.assertEqual(r.touched_paths, [])

    def test_agent_write_after_editor_write_counts(self):
        with serve._history_bracket(self.root, [self.rel], kind="ui-edit",
                                    label="t", source="editor"):
            self._write('{"swatches": []}')
        st = os.stat(self.abs)
        self._write('{"swatches": [{"name": "--a", "value": "#fff"}]}')
        os.utime(self.abs, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
        r = _run(self.root)
        self._attribute(r)
        self.assertEqual(r.touched_paths, [self.rel])

    def test_non_editor_bracket_still_counts(self):
        with serve._history_bracket(self.root, [self.rel], kind="ui-edit",
                                    label="t", source="agent"):
            self._write('{"swatches": []}')
        r = _run(self.root)
        self._attribute(r)
        self.assertEqual(r.touched_paths, [self.rel])


class AvatarFollowsTheCurrentTurn(unittest.TestCase):
    """A chat thread is one run for all its turns, so touched_paths names
    every file it ever wrote. The avatar used to stay linked to a node an
    earlier turn edited. /__runs sends turnTouchedPaths: the files written
    in the turn the run is in now."""

    def setUp(self):
        self.root = os.path.join(tempfile.mkdtemp(), "sample-portal")
        os.makedirs(self.root)

    def test_earlier_turn_file_drops_out(self):
        r = _run(self.root, touch_turns={}, turns_completed=0)
        serve._run_touch(r, "source/sample/old.html")
        self.assertEqual(serve._runs_turn_paths(r), ["source/sample/old.html"])
        r.turns_completed = 1
        serve._run_touch(r, "source/sample/new.html")
        self.assertEqual(serve._runs_turn_paths(r), ["source/sample/new.html"])
        self.assertEqual(r.touched_paths, ["source/sample/old.html", "source/sample/new.html"])

    def test_rewrite_in_a_later_turn_links_again(self):
        r = _run(self.root, touch_turns={}, turns_completed=0)
        serve._run_touch(r, "source/sample/page.html")
        r.turns_completed = 2
        self.assertEqual(serve._runs_turn_paths(r), [])
        with patch.dict(serve.RUNS, {"a": r}, clear=True):
            serve._file_watcher_attribute_to_runs(self.root, ["source/sample/page.html"])
        self.assertEqual(serve._runs_turn_paths(r), ["source/sample/page.html"])
        self.assertEqual(r.touched_paths, ["source/sample/page.html"])

    def test_state_without_turn_map(self):
        r = _run(self.root, turns_completed=0)
        serve._run_touch(r, "source/sample/page.html")
        self.assertEqual(serve._runs_turn_paths(r), ["source/sample/page.html"])


if __name__ == "__main__":
    unittest.main()

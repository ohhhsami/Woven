"""Asset-versioning disk use: snapshot sharing and the orphan sweep.

Sharing: a new version copies only the files that changed; a file whose
bytes equal the same path in an earlier version of the node is a hardlink
to that earlier snapshot file, never to the live file.

Orphan sweep: workflow/runs/<id>/ and workflow/views/<id>/ go once no canvas
document owns <id> and it has been unowned for a day. Owners are the main
canvas (any depth) and scratchpad boards. Undo inside the day brings the
history back with the node; the undo ring does not extend the day.

Run: python3 -m unittest discover -s editor/tests -p test_version_history_gc.py -v
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
from kinds import versioning as V  # noqa: E402

DAY = 24 * 3600


def _write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")


def _inode(path):
    return os.stat(str(path)).st_ino


class _Project(unittest.TestCase):
    def setUp(self):
        self.ws = os.path.realpath(tempfile.mkdtemp())
        self.root = os.path.join(self.ws, "projects", "sample-portal")
        os.makedirs(os.path.join(self.root, "workflow"))
        self.addCleanup(shutil.rmtree, self.ws, ignore_errors=True)

    def src(self, rel):
        return os.path.join(self.root, "source", rel)

    def snap(self, node, version, rel):
        return os.path.join(V.runs_dir(self.root, node["id"], version["id"]), rel)

    def save_canvas(self, nodes, **extra):
        doc = {"nodes": nodes, "edges": [], "wb": []}
        doc.update(extra)
        _write(os.path.join(self.root, "workflow", "workflow.json"), json.dumps(doc))

    def runs(self, node_id):
        return os.path.join(self.root, "workflow", "runs", node_id)

    def views(self, node_id):
        return os.path.join(self.root, "workflow", "views", node_id)


class SnapshotSharingTests(_Project):
    def setUp(self):
        super().setUp()
        _write(self.src("main/index.html"), "<h1>one</h1>")
        _write(self.src("main/hero.png"), os.urandom(4096))
        _write(self.src("main/app.js"), "let a = 1;")
        self.node = {"id": "proto_main", "kind": "prototype"}

    def test_unchanged_file_shares_an_inode_and_a_changed_one_does_not(self):
        v1 = V.snapshot_asset(self.root, self.node)
        _write(self.src("main/index.html"), "<h1>two</h1>")
        _write(self.src("main/new.css"), "body{}")
        v2 = V.snapshot_asset(self.root, self.node)

        for rel in ("main/hero.png", "main/app.js"):
            self.assertEqual(_inode(self.snap(self.node, v1, rel)),
                             _inode(self.snap(self.node, v2, rel)), rel)
        self.assertNotEqual(_inode(self.snap(self.node, v1, "main/index.html")),
                            _inode(self.snap(self.node, v2, "main/index.html")))
        self.assertEqual(Path(self.snap(self.node, v1, "main/index.html")).read_text(), "<h1>one</h1>")
        self.assertEqual(Path(self.snap(self.node, v2, "main/index.html")).read_text(), "<h1>two</h1>")
        self.assertEqual(Path(self.snap(self.node, v2, "main/new.css")).read_text(), "body{}")

    def test_a_snapshot_never_links_to_the_live_file(self):
        v1 = V.snapshot_asset(self.root, self.node)
        v2 = V.snapshot_asset(self.root, self.node)
        for v in (v1, v2):
            for rel in ("main/index.html", "main/hero.png", "main/app.js"):
                self.assertNotEqual(_inode(self.snap(self.node, v, rel)), _inode(self.src(rel)), rel)
        # An in-place rewrite of the live file reaches no snapshot.
        with open(self.src("main/app.js"), "w", encoding="utf-8") as f:
            f.write("let a = 999;")
        for v in (v1, v2):
            self.assertEqual(Path(self.snap(self.node, v, "main/app.js")).read_text(), "let a = 1;")

    def test_same_size_different_bytes_is_copied(self):
        v1 = V.snapshot_asset(self.root, self.node)
        st = os.stat(self.src("main/app.js"))
        _write(self.src("main/app.js"), "let a = 2;")        # same length
        os.utime(self.src("main/app.js"), ns=(st.st_atime_ns, st.st_mtime_ns))
        v2 = V.snapshot_asset(self.root, self.node)
        self.assertNotEqual(_inode(self.snap(self.node, v1, "main/app.js")),
                            _inode(self.snap(self.node, v2, "main/app.js")))
        self.assertEqual(Path(self.snap(self.node, v1, "main/app.js")).read_text(), "let a = 1;")
        self.assertEqual(Path(self.snap(self.node, v2, "main/app.js")).read_text(), "let a = 2;")

    def test_deleting_the_older_version_leaves_the_newer_one_readable(self):
        hero = Path(self.src("main/hero.png")).read_bytes()
        v1 = V.snapshot_asset(self.root, self.node)
        v2 = V.snapshot_asset(self.root, self.node)
        shutil.rmtree(V.runs_dir(self.root, self.node["id"], v1["id"]))
        self.assertEqual(Path(self.snap(self.node, v2, "main/hero.png")).read_bytes(), hero)
        self.assertEqual(os.stat(self.snap(self.node, v2, "main/app.js")).st_size, len("let a = 1;"))

    def test_eviction_over_the_cap_keeps_every_kept_version_whole(self):
        hero = Path(self.src("main/hero.png")).read_bytes()
        for i in range(6):
            _write(self.src("main/index.html"), "<h1>%d</h1>" % i)
            V.snapshot_asset(self.root, self.node, max_unpinned_versions=2)
        kept = self.node["versions"]
        self.assertEqual(len(kept), 3)   # 2 unpinned + the active one
        on_disk = sorted(d for d in os.listdir(self.runs("proto_main")) if d != "index.json")
        self.assertEqual(on_disk, sorted(v["id"] for v in kept))
        for v in kept:
            self.assertEqual(Path(self.snap(self.node, v, "main/hero.png")).read_bytes(), hero)
        self.assertEqual(Path(self.snap(self.node, kept[-1], "main/index.html")).read_text(), "<h1>5</h1>")

    def test_revert_then_edit_touches_no_snapshot(self):
        v1 = V.snapshot_asset(self.root, self.node)
        _write(self.src("main/app.js"), "let a = 2;")
        v2 = V.snapshot_asset(self.root, self.node)
        self.node["activeVersionId"] = v1["id"]
        self.assertGreater(V.refresh_source_from_view(self.root, self.node), 0)
        self.assertEqual(Path(self.src("main/app.js")).read_text(), "let a = 1;")
        # Shared files stay shared, and revert copied out of them.
        self.assertEqual(_inode(self.snap(self.node, v1, "main/hero.png")),
                         _inode(self.snap(self.node, v2, "main/hero.png")))
        with open(self.src("main/hero.png"), "wb") as f:
            f.write(b"rewritten in place")
        with open(self.src("main/app.js"), "w", encoding="utf-8") as f:
            f.write("let a = 3;")
        self.assertEqual(os.stat(self.snap(self.node, v1, "main/hero.png")).st_size, 4096)
        self.assertEqual(os.stat(self.snap(self.node, v2, "main/hero.png")).st_size, 4096)
        self.assertEqual(Path(self.snap(self.node, v1, "main/app.js")).read_text(), "let a = 1;")
        self.assertEqual(Path(self.snap(self.node, v2, "main/app.js")).read_text(), "let a = 2;")

    def test_after_a_revert_the_next_version_shares_with_the_active_one(self):
        v1 = V.snapshot_asset(self.root, self.node)
        _write(self.src("main/app.js"), "let a = 2;")
        V.snapshot_asset(self.root, self.node)
        self.node["activeVersionId"] = v1["id"]
        V.refresh_source_from_view(self.root, self.node)
        v3 = V.snapshot_asset(self.root, self.node)
        self.assertEqual(_inode(self.snap(self.node, v1, "main/app.js")),
                         _inode(self.snap(self.node, v3, "main/app.js")))

    def test_view_is_materialised_from_a_shared_snapshot(self):
        V.snapshot_asset(self.root, self.node)
        v2 = V.snapshot_asset(self.root, self.node)
        view = V.view_dir(self.root, self.node["id"], v2["id"], v2["activeCompositionId"])
        self.assertEqual(_inode(os.path.join(view, "main/hero.png")),
                         _inode(self.snap(self.node, v2, "main/hero.png")))
        self.assertEqual(Path(view, "main/index.html").read_text(), "<h1>one</h1>")

    def test_daemon_written_names_are_never_shared(self):
        # An asset stored outside source/ lands at the version dir's own
        # thumb.png, which the thumb upload later rewrites in place.
        _write(os.path.join(self.root, "thumb.png"), b"scope file")
        node = {"id": "img_a", "kind": "asset", "path": "thumb.png"}
        v1 = V.snapshot_asset(self.root, node)
        v2 = V.snapshot_asset(self.root, node)
        self.assertNotEqual(_inode(self.snap(node, v1, "thumb.png")),
                            _inode(self.snap(node, v2, "thumb.png")))

    def test_falls_back_to_a_copy_when_hardlinks_are_refused(self):
        v1 = V.snapshot_asset(self.root, self.node)
        with patch.object(V.os, "link", side_effect=OSError("no hardlinks here")):
            v2 = V.snapshot_asset(self.root, self.node)
        self.assertNotEqual(_inode(self.snap(self.node, v1, "main/hero.png")),
                            _inode(self.snap(self.node, v2, "main/hero.png")))
        self.assertEqual(Path(self.snap(self.node, v2, "main/app.js")).read_text(), "let a = 1;")


class OrphanSweepTests(_Project):
    def setUp(self):
        super().setUp()
        _write(self.src("main/index.html"), "<h1>one</h1>")
        _write(self.src("img/a.png"), b"a" * 64)
        _write(self.src("img/b.png"), b"b" * 64)
        self.proto = {"id": "proto_main", "kind": "prototype"}
        self.img_a = {"id": "img_a", "kind": "asset", "path": "source/img/a.png"}
        self.img_b = {"id": "img_b", "kind": "asset", "path": "source/img/b.png"}
        for n in (self.proto, self.img_a, self.img_b):
            V.snapshot_asset(self.root, n)
            V.save_node_versions(self.root, n)
        self.t0 = 1_800_000_000.0

    def canvas(self, *nodes, **extra):
        self.save_canvas([{"id": n["id"], "kind": n["kind"]} for n in nodes], **extra)

    def sweep(self, after=0.0, **kw):
        return V.sweep_orphan_history(self.root, now=self.t0 + after, **kw)

    def test_live_nodes_are_kept_and_nothing_is_recorded(self):
        self.canvas(self.proto, self.img_a, self.img_b)
        res = self.sweep(after=10 * DAY)
        self.assertEqual(res, {"skipped": None, "pending": [], "removed": []})
        for nid in ("proto_main", "img_a", "img_b"):
            self.assertTrue(os.path.isdir(self.runs(nid)))
            self.assertTrue(os.path.isdir(self.views(nid)))
        self.assertFalse(os.path.exists(V._orphan_ledger_path(self.root)))

    def test_deleted_node_goes_after_the_grace_period_not_before(self):
        self.canvas(self.proto, self.img_a)          # img_b deleted
        res = self.sweep()
        self.assertEqual(res["pending"], ["img_b"])
        self.assertEqual(res["removed"], [])
        self.assertTrue(os.path.isdir(self.runs("img_b")))

        res = self.sweep(after=V.ORPHAN_GRACE_SEC - 60)
        self.assertEqual(res["removed"], [])
        self.assertTrue(os.path.isdir(self.views("img_b")))

        res = self.sweep(after=V.ORPHAN_GRACE_SEC + 60)
        self.assertEqual(res["removed"], ["img_b"])
        self.assertFalse(os.path.exists(self.runs("img_b")))
        self.assertFalse(os.path.exists(self.views("img_b")))
        for nid in ("proto_main", "img_a"):
            self.assertTrue(os.path.isfile(os.path.join(self.runs(nid), "index.json")))
            self.assertTrue(os.path.isdir(self.views(nid)))
        # Nothing left behind: no ledger, no trash.
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "workflow", "runs"))),
                         ["img_a", "proto_main"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "workflow", "views"))),
                         ["img_a", "proto_main"])

    def test_a_node_that_comes_back_keeps_its_history_and_restarts_the_clock(self):
        self.canvas(self.proto, self.img_a)
        self.sweep()
        self.canvas(self.proto, self.img_a, self.img_b)   # undo / rollback
        res = self.sweep(after=2 * DAY)
        self.assertEqual(res, {"skipped": None, "pending": [], "removed": []})
        self.assertFalse(os.path.exists(V._orphan_ledger_path(self.root)))
        self.canvas(self.proto, self.img_a)               # deleted again, later
        res = self.sweep(after=3 * DAY)
        self.assertEqual(res["pending"], ["img_b"])
        self.assertTrue(os.path.isdir(self.runs("img_b")))

    def test_scratchpad_nodes_are_owners(self):
        self.canvas(self.proto)
        _write(os.path.join(self.root, "workflow", "scratch", "sp_abcd1234.json"),
               json.dumps({"name": "Pad", "nodes": [{"id": "img_a", "kind": "asset"}], "wb": []}))
        self.sweep()
        res = self.sweep(after=2 * DAY)
        self.assertEqual(res["removed"], ["img_b"])
        self.assertTrue(os.path.isdir(self.runs("img_a")))

    def test_nodes_inside_an_embedded_subgraph_are_owners(self):
        self.save_canvas([
            {"id": "proto_main", "kind": "prototype"},
            {"id": "app_1", "kind": "custom-app",
             "subgraph": {"nodes": [{"id": "img_a", "kind": "asset"}], "edges": []}},
        ])
        self.sweep()
        res = self.sweep(after=2 * DAY)
        self.assertEqual(res["removed"], ["img_b"])
        self.assertTrue(os.path.isdir(self.runs("img_a")))

    def test_an_undo_snapshot_does_not_extend_the_day(self):
        self.canvas(self.proto)
        _write(os.path.join(self.root, ".history", "h1", "before", "workflow", "workflow.json"),
               json.dumps({"nodes": [{"id": "proto_main"}, {"id": "img_a"}, {"id": "img_b"}]}))
        self.assertEqual(self.sweep()["pending"], ["img_a", "img_b"])
        res = self.sweep(after=V.ORPHAN_GRACE_SEC + 60)
        self.assertEqual(res["removed"], ["img_a", "img_b"])
        self.assertFalse(os.path.exists(self.runs("img_a")))

    def test_the_clock_is_the_deletion_not_the_last_snapshot(self):
        # A node that last took a version long ago and is deleted now still
        # gets its full day.
        old = self.t0 - 30 * DAY
        for d, _, files in os.walk(self.runs("img_b")):
            for name in files + ["."]:
                os.utime(os.path.join(d, name), (old, old))
        self.canvas(self.proto, self.img_a)
        self.assertEqual(self.sweep()["pending"], ["img_b"])
        self.assertEqual(self.sweep(after=V.ORPHAN_GRACE_SEC - 60)["removed"], [])
        self.assertTrue(os.path.isdir(self.runs("img_b")))
        self.assertEqual(self.sweep(after=V.ORPHAN_GRACE_SEC + 60)["removed"], ["img_b"])

    def test_unreadable_canvas_skips_the_sweep(self):
        self.canvas(self.proto)
        self.sweep()
        wf = os.path.join(self.root, "workflow", "workflow.json")
        for broken in ('{"nodes": [', "<<<<<<< ours\n{}\n=======\n{}\n>>>>>>> theirs\n", "[]"):
            _write(wf, broken)
            res = self.sweep(after=5 * DAY)
            self.assertEqual(res["skipped"], "workflow-unreadable")
        os.remove(wf)
        self.assertEqual(self.sweep(after=5 * DAY)["skipped"], "workflow-unreadable")
        for nid in ("proto_main", "img_a", "img_b"):
            self.assertTrue(os.path.isdir(self.runs(nid)))
            self.assertTrue(os.path.isdir(self.views(nid)))

    def test_pinned_versions_of_a_deleted_node_go_with_it(self):
        idx = V.load_node_versions(self.root, "img_b")
        idx["versions"][0]["pinned"] = True
        V.save_node_versions(self.root, dict(idx, id="img_b"))
        self.canvas(self.proto, self.img_a)
        self.sweep()
        res = self.sweep(after=2 * DAY)
        self.assertEqual(res["removed"], ["img_b"])
        self.assertFalse(os.path.exists(self.runs("img_b")))

    def test_view_only_folder_and_stray_entries(self):
        self.canvas(self.proto, self.img_a, self.img_b)
        _write(os.path.join(self.views("gone_1"), "v", "c", "x.html"), "x")
        _write(os.path.join(self.root, "workflow", "runs", ".DS_Store"), "junk")
        _write(os.path.join(self.root, "workflow", "runs", "notes.txt"), "a plain file")
        self.assertEqual(self.sweep()["pending"], ["gone_1"])
        res = self.sweep(after=2 * DAY)
        self.assertEqual(res["removed"], ["gone_1"])
        self.assertFalse(os.path.exists(self.views("gone_1")))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "workflow", "runs", "notes.txt")))

    def test_removal_is_a_rename_until_the_purge(self):
        self.canvas(self.proto, self.img_a)
        self.sweep(purge=False)
        res = self.sweep(after=2 * DAY, purge=False)
        self.assertEqual(res["removed"], ["img_b"])
        self.assertFalse(os.path.exists(self.runs("img_b")))
        trash = os.path.join(self.root, "workflow", "runs", V.ORPHAN_TRASH_DIRNAME)
        self.assertEqual(len(os.listdir(trash)), 1)
        # The trash is not a node folder: a later sweep does not track it.
        self.assertEqual(self.sweep(after=3 * DAY, purge=False)["pending"], [])
        self.assertEqual(V.purge_orphan_trash(self.root), 2)   # runs + views
        self.assertFalse(os.path.exists(trash))

    def test_a_sub_asset_view_survives_the_sub_asset_going(self):
        # The prototype's view holds its own link to the sub-asset's file.
        v = self.proto["versions"][-1]
        comp = v["compositions"][0]
        sub_vid = self.img_b["versions"][-1]["id"]
        sub_file = os.path.join(V.runs_dir(self.root, "img_b", sub_vid), "img/b.png")
        V.materialise_view(self.root, self.proto, v, comp,
                           sub_asset_pins={"img_b": sub_vid},
                           sub_asset_mounts={"img_b": "mounted"},
                           resolve_sub_asset_files=lambda sid, svid: [("b.png", sub_file)])
        self.canvas(self.proto, self.img_a)
        self.sweep()
        self.sweep(after=2 * DAY)
        mounted = os.path.join(V.view_dir(self.root, "proto_main", v["id"], comp["id"]),
                               "mounted", "b.png")
        self.assertEqual(Path(mounted).read_bytes(), b"b" * 64)

    def test_project_without_history_is_a_no_op(self):
        shutil.rmtree(os.path.join(self.root, "workflow", "runs"))
        shutil.rmtree(os.path.join(self.root, "workflow", "views"))
        self.canvas(self.proto)
        self.assertEqual(self.sweep(), {"skipped": None, "pending": [], "removed": []})
        self.assertFalse(os.path.exists(os.path.join(self.root, "workflow", "runs")))


class DaemonSweepKickTests(_Project):
    def setUp(self):
        super().setUp()
        import serve
        self.serve = serve
        serve._VERSION_SWEEP_LAST.pop(self.root, None)
        self.addCleanup(serve._VERSION_SWEEP_LAST.pop, self.root, None)

    def test_kick_is_throttled_per_project(self):
        with patch.object(self.serve.threading, "Thread") as thread:
            self.assertTrue(self.serve._version_sweep_kick(self.root))
            self.assertFalse(self.serve._version_sweep_kick(self.root))
            self.assertEqual(thread.call_count, 1)
            self.assertEqual(thread.call_args.kwargs["args"], (self.root,))
            self.serve._VERSION_SWEEP_LAST[self.root] -= self.serve._VERSION_SWEEP_INTERVAL_S + 1
            self.assertTrue(self.serve._version_sweep_kick(self.root))

    def test_run_sweeps_and_purges(self):
        _write(self.src("img/a.png"), b"a" * 64)
        node = {"id": "img_a", "kind": "asset", "path": "source/img/a.png"}
        V.snapshot_asset(self.root, node)
        V.save_node_versions(self.root, node)
        self.save_canvas([])
        self.serve._version_sweep_run(self.root)            # first sight: recorded
        self.assertTrue(os.path.isdir(self.runs("img_a")))
        ledger = V._load_orphan_ledger(self.root)
        self.assertEqual(list(ledger), ["img_a"])
        V._save_orphan_ledger(self.root, {"img_a": ledger["img_a"] - V.ORPHAN_GRACE_SEC - 1})
        self.serve._version_sweep_run(self.root)
        self.assertEqual(os.listdir(os.path.join(self.root, "workflow", "runs")), [])
        self.assertEqual(os.listdir(os.path.join(self.root, "workflow", "views")), [])


if __name__ == "__main__":
    unittest.main()

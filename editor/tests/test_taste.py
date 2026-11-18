"""Taste and the catalog board: notes the user can open in any Markdown editor, scoped
marks, the digest agents read, own pins, removing cards (never a dislike)
and restoring them, and the page-only write guard."""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "editor"))
import caretaker
import serve
import taste

PNG_1x1 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


class Workspace(unittest.TestCase):
    """A temp install (a few catalog entries + PROTOTYPE.md) and workspace."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.install, self.work = base / "install", base / "work"
        lib = self.install / "catalog"
        lib.mkdir(parents=True)
        for name in ("aesthetic-sample-loud.md", "photo-sample-dawn.md"):
            shutil.copy(ROOT / "catalog" / "aesthetic-bauhaus.md", lib / name)
        (lib / "aesthetic-sample-loud-ui.png").write_bytes(PNG_1x1)
        (self.install / "PROTOTYPE.md").write_text(
            "**Loud:**\n- **sample-loud** `[cultural · loud]` - x. → [`aesthetic-sample-loud.md`](./catalog/aesthetic-sample-loud.md)\n"
            "- **other** `[calm]` - y. → [`aesthetic-other.md`](./catalog/aesthetic-other.md)\n", encoding="utf-8")
        self.work.mkdir()
        self.patches = [patch.object(serve, "INSTALL_ROOT", str(self.install)),
                        patch.object(serve, "WORKSPACE_DIR", str(self.work)),
                        patch.object(serve._caretaker, "_rebuild_indexes", return_value="")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class MarksTests(Workspace):
    def test_note_is_markdown_and_round_trips(self):
        taste.save_marks({"id": "e:aesthetic-sample-loud", "family": "aesthetic", "title": "Sample loud", "pol": 1,
                          "tags": [{"tag": "Warm Grain", "pol": 1}, "#print"],
                          "notes": "Love the #overprint, near [[photo-sample-dawn]]"})
        text = (self.work / "taste" / "pins" / "e--aesthetic-sample-loud.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nid: \"e:aesthetic-sample-loud\"\n"))
        self.assertIn("Love the #overprint", text.split("---\n", 2)[2])
        note = taste.note_view(taste.load_note("e:aesthetic-sample-loud"))
        self.assertEqual([(t["tag"], t["pol"], t["scope"]) for t in note["tags"]],
                         [("warm-grain", 1, "aesthetic"), ("print", 0, "aesthetic")])
        self.assertIn({"tag": "overprint", "pol": 0, "scope": "aesthetic", "fromNotes": True}, note["tagsAll"])
        self.assertEqual(note["links"], ["photo-sample-dawn"])
        self.assertEqual(taste.backlinks("e:photo-sample-dawn")[0]["id"], "e:aesthetic-sample-loud")

    def test_scope_defaults_to_the_family_and_can_widen(self):
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo",
                          "tags": [{"tag": "glossy", "pol": -1}, {"tag": "neon", "pol": -1, "scope": "global"},
                                   {"tag": "grain", "pol": 1, "scope": "vibe"}, {"tag": "x", "scope": "nonsense"}]})
        scopes = {t["tag"]: t["scope"] for t in taste.load_note("e:photo-sample-dawn")["tags"]}
        self.assertEqual(scopes, {"glossy": "photo", "neon": "global", "grain": "vibe", "x": "photo"})

    def test_clearing_every_mark_deletes_the_note(self):
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo", "pol": 1})
        r = taste.save_marks({"id": "e:photo-sample-dawn", "pol": 0})
        self.assertTrue(r.get("deleted"))
        self.assertFalse((self.work / "taste" / "pins" / "e--photo-sample-dawn.md").exists())

    def test_regions_are_clamped_fractions(self):
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo",
                          "regions": [{"box": [0.1, 0.2, 0.5, 2], "tag": "Ink", "pol": 1},
                                      {"box": [0, 0, 0, 0.3]}]})
        regions = taste.load_note("e:photo-sample-dawn")["regions"]
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["box"], [0.1, 0.2, 0.5, 1.0])
        self.assertEqual((regions[0]["tag"], regions[0]["scope"]), ("ink", "photo"))

    def test_bad_ids_are_refused(self):
        for bad in ("aesthetic-x", "e:../x", "z:thing", ""):
            with self.assertRaises(ValueError):
                taste.save_marks({"id": bad})


class DigestTests(Workspace):
    def test_a_family_scoped_no_stays_out_of_other_families(self):
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo",
                          "tags": [{"tag": "glossy", "pol": -1}, {"tag": "neon", "pol": -1, "scope": "global"}]})
        photo, aesthetic = taste.digest("photo"), taste.digest("aesthetic")
        self.assertIn("glossy (photo)", photo)
        self.assertIn("neon", photo)
        self.assertNotIn("glossy", aesthetic)
        self.assertIn("neon", aesthetic)

    def test_digest_is_capped(self):
        long = " ".join("word%d" % i for i in range(2000))
        for i in range(10):
            taste.save_marks({"id": "e:photo-sample-dawn" if i == 0 else "o:%010d" % i, "family": "photo",
                              "pol": 1, "notes": long})
        self.assertLessEqual(len(taste.digest()), 1504)


class OwnPinTests(Workspace):
    def test_image_pin_saves_the_file_and_shows_on_the_board(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        with patch.object(serve._caretaker, "pins_added", create=True) as hook:
            item = taste.create_own({"image": data_url, "title": "Sample ref"})["item"]
        hook.assert_called_once_with([item["id"]])
        self.assertTrue(item["id"].startswith("o:"))
        self.assertEqual(item["images"][0]["w"], 1)
        self.assertTrue(taste.resolve_src(item["images"][0]["src"]))
        ids = [i["id"] for i in taste.board()["items"]]
        self.assertIn(item["id"], ids)

    def test_non_images_are_refused(self):
        with self.assertRaises(ValueError):
            taste.create_own({"image": "data:image/png;base64," + base64.b64encode(b"not an image").decode()})
        with self.assertRaises(ValueError):
            taste.create_own({"url": "file:///etc/passwd"})

    def test_page_preview_image_is_found(self):
        html = '<html><head><meta property="og:image" content="/img/a.png"><title>Sample</title></head></html>'
        self.assertEqual(taste._page_image(html, "https://example.com/post/1"), "https://example.com/img/a.png")
        self.assertEqual(taste._page_title(html), "Sample")


class RemoveTests(Workspace):
    def test_own_pin_goes_to_trash_and_comes_back(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        with patch.object(serve._caretaker, "pins_added", create=True):
            pid = taste.create_own({"image": data_url})["item"]["id"]
        self.assertEqual(taste.remove_cards([pid])["removed"], [pid])
        self.assertNotIn(pid, [i["id"] for i in taste.board()["items"]])
        self.assertIn(pid, [r["id"] for r in taste.board()["removed"]])
        taste.restore_cards([pid])
        self.assertIn(pid, [i["id"] for i in taste.board()["items"]])

    def test_entry_leaves_the_catalog_and_roster_then_restores(self):
        r = taste.remove_cards(["e:aesthetic-sample-loud"])
        self.assertTrue(r["ok"], r)
        self.assertFalse((self.install / "catalog" / "aesthetic-sample-loud.md").exists())
        self.assertFalse((self.install / "catalog" / "aesthetic-sample-loud-ui.png").exists())
        self.assertNotIn("aesthetic-sample-loud", (self.install / "PROTOTYPE.md").read_text(encoding="utf-8"))
        self.assertIn("Removed from the catalog", taste.digest())
        taste.restore_cards(["e:aesthetic-sample-loud"])
        self.assertTrue((self.install / "catalog" / "aesthetic-sample-loud-ui.png").exists())
        roster = (self.install / "PROTOTYPE.md").read_text(encoding="utf-8").split("\n")
        self.assertEqual(roster[1].split("→")[0].strip(), "- **sample-loud** `[cultural · loud]` - x.")

    def test_removal_is_applied_again_after_an_app_update(self):
        taste.remove_cards(["e:aesthetic-sample-loud"])
        # An update brings the install folder back whole.
        shutil.copy(ROOT / "catalog" / "aesthetic-bauhaus.md", self.install / "catalog" / "aesthetic-sample-loud.md")
        taste.reapply_removed()
        self.assertFalse((self.install / "catalog" / "aesthetic-sample-loud.md").exists())

    def test_removed_caretaker_entry_is_not_reinstalled(self):
        kept = self.work / ".caretaker" / "accepted" / "catalog"
        kept.mkdir(parents=True)
        shutil.copy(self.install / "catalog" / "aesthetic-sample-loud.md", kept / "aesthetic-sample-loud.md")
        taste.remove_cards(["e:aesthetic-sample-loud"])
        caretaker.reinstall_accepted()
        self.assertFalse((self.install / "catalog" / "aesthetic-sample-loud.md").exists())

    def test_dismissed_find_never_reaches_the_rejection_feed(self):
        d = self.work / ".caretaker" / "proposals" / "aesthetic-sample-new"
        d.mkdir(parents=True)
        (d / "proposal.json").write_text(json.dumps({"id": "aesthetic-sample-new", "kind": "entry", "status": "pending",
                                                     "family": "aesthetic", "title": "Sample"}), encoding="utf-8")
        self.assertTrue(taste.remove_cards(["p:aesthetic-sample-new"])["ok"])
        self.assertEqual(caretaker._load_prop("aesthetic-sample-new")["status"], "dismissed")
        self.assertFalse((self.work / ".caretaker" / "rejections.jsonl").exists())
        self.assertTrue((self.work / ".caretaker" / "dismissed.jsonl").exists())
        self.assertIn("p:aesthetic-sample-new", [r["id"] for r in taste.board()["removed"]])
        taste.restore_cards(["p:aesthetic-sample-new"])
        self.assertEqual(caretaker._load_prop("aesthetic-sample-new")["status"], "pending")


class FindListTests(Workspace):
    """Finds on the board's lists: waiting ones are Suggestions, turned-down
    ones stay on My taste as a "no", added ones carry their marks along."""

    def _find(self, pid="aesthetic-sample-new"):
        d = self.work / ".caretaker" / "proposals" / pid
        d.mkdir(parents=True)
        (d / "proposal.json").write_text(json.dumps({
            "id": pid, "kind": "entry", "status": "pending", "family": "aesthetic", "title": "Sample new",
            "file": pid + ".md", "images": []}), encoding="utf-8")
        shutil.copy(ROOT / "catalog" / "aesthetic-bauhaus.md", d / (pid + ".md"))
        return pid

    def test_turned_down_find_stays_on_the_board_as_a_no(self):
        pid = self._find()
        caretaker.reject(pid, "too glossy")
        it = next(i for i in taste.board()["items"] if i["id"] == "p:" + pid)
        self.assertEqual((it["status"], it["reason"], it["taste"]["pol"]), ("rejected", "too glossy", -1))
        # Tagging it keeps the "no"; taking the "no" back is the user's own mark.
        taste.save_marks({"id": "p:" + pid, "family": "aesthetic", "tags": [{"tag": "glossy", "pol": -1}]})
        it = next(i for i in taste.board()["items"] if i["id"] == "p:" + pid)
        self.assertEqual((it["taste"]["pol"], [t["tag"] for t in it["taste"]["tags"]]), (-1, ["glossy"]))
        taste.save_marks({"id": "p:" + pid, "family": "aesthetic", "pol": 1})
        it = next(i for i in taste.board()["items"] if i["id"] == "p:" + pid)
        self.assertEqual(it["taste"]["pol"], 1)

    def test_marks_follow_an_added_find_into_the_catalog(self):
        pid = self._find()
        taste.save_marks({"id": "p:" + pid, "family": "aesthetic", "title": "Sample new", "pol": 1,
                          "tags": [{"tag": "hairline", "pol": 1}]})
        self.assertTrue(caretaker.accept(pid)["ok"])
        self.assertFalse(taste.load_note("p:" + pid))
        note = taste.load_note("e:" + pid)
        self.assertEqual((note["pol"], [t["tag"] for t in note["tags"]]), (1, ["hairline"]))
        ids = [i["id"] for i in taste.board()["items"]]
        self.assertIn("e:" + pid, ids)
        self.assertNotIn("p:" + pid, ids)


class PartsTests(Workspace):
    """Parts of a card the user said yes or no to: kept as pins of their own,
    read by the digest and the Caretaker's workers, and left behind when the
    card they came from is removed."""

    DATA_URL = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()

    def _find(self, pid="aesthetic-sample-new"):
        d = self.work / ".caretaker" / "proposals" / pid
        d.mkdir(parents=True)
        (d / "proposal.json").write_text(json.dumps({
            "id": pid, "kind": "entry", "status": "pending", "family": "aesthetic", "title": "Sample new"}),
            encoding="utf-8")
        return "p:" + pid

    def _part(self, pol, tag="", note="", box=(0.1, 0.1, 0.4, 0.3)):
        return {"image": self.DATA_URL, "img": "/__caretaker/file/aesthetic-sample-new/cap-1.png", "box": list(box),
                "pol": pol, "tag": tag, "note": note, "scope": "aesthetic", "source": "https://studio.example/work"}

    def test_parts_stay_when_the_find_is_removed(self):
        cid = self._find()
        parts = [self._part(1, "hairline-grid", "the rule weight"), self._part(-1, "stock-photo", box=(0.5, 0.5, 0.4, 0.4))]
        taste.save_marks({"id": cid, "family": "aesthetic", "title": "Sample new",
                          "regions": [dict(p, image=None) for p in parts]})
        res = taste.keep_parts({"id": cid, "title": "Sample new", "family": "aesthetic", "parts": parts, "remove": True})
        self.assertEqual(res["removed"], [cid])
        self.assertEqual(caretaker._load_prop("aesthetic-sample-new")["status"], "dismissed")
        self.assertFalse((self.work / ".caretaker" / "rejections.jsonl").exists(), "letting a find go is not a no")
        self.assertEqual(taste.load_note(cid), {}, "its boxes moved to the parts")
        items = {i["id"]: i for i in taste.board()["items"]}
        self.assertNotIn(cid, items)
        kept = [items[i["id"]] for i in res["items"]]
        self.assertEqual([(k["part"]["of"], k["part"]["title"], k["family"], k["taste"]["pol"]) for k in kept],
                         [(cid, "Sample new", "aesthetic", 1), (cid, "Sample new", "aesthetic", -1)])
        self.assertEqual(kept[0]["title"], "Hairline grid, from Sample new")
        self.assertEqual(kept[0]["sourceUrl"], "https://studio.example/work")
        self.assertEqual(kept[0]["taste"]["tags"][0]["tag"], "hairline-grid")
        self.assertTrue(taste.resolve_src(kept[0]["images"][0]["src"]))

    def test_parts_reach_the_digest_and_the_workers(self):
        cid = self._find()
        taste.keep_parts({"id": cid, "title": "Sample new", "family": "aesthetic", "remove": True,
                          "parts": [self._part(1, "hairline-grid", "the rule weight"), self._part(-1, "", "too glossy")]})
        text = taste.digest()
        self.assertIn('Parts kept from references (only this part was wanted, the rest was thrown away): '
                      '#hairline-grid ("the rule weight") from "Sample new"', text)
        self.assertIn('Parts turned down on references: a part ("too glossy") from "Sample new"', text)
        self.assertIn("Liked tags: hairline-grid (aesthetic)", text)
        self.assertNotIn("Liked cards", text, "a part is not listed as a card too")
        self.assertNotIn("hairline-grid", taste.digest("photo"), "a part's scope holds like any mark's")
        worker = "\n".join(caretaker._memory_blocks(for_worker=True))
        self.assertIn("LIKED #hairline-grid", worker)
        self.assertIn("image-1.png", worker)
        self.assertNotIn("image-1.png", "\n".join(caretaker._memory_blocks()), "the manager never opens pictures")

    def test_parts_need_a_mark_a_box_and_a_picture(self):
        cid = self._find()
        with self.assertRaises(ValueError):
            taste.keep_parts({"id": cid, "parts": [self._part(0)]})
        with self.assertRaises(ValueError):
            taste.keep_parts({"id": cid, "parts": [dict(self._part(1), image="data:image/png;base64,AAAA")]})
        with self.assertRaises(ValueError):
            taste.keep_parts({"id": cid, "parts": [dict(self._part(1), box=[0, 0, 0, 0])]})
        self.assertEqual(caretaker._load_prop("aesthetic-sample-new")["status"], "pending")


class ImageTests(Workspace):
    def test_sizes_from_headers(self):
        d = Path(self.tmp.name)
        (d / "a.png").write_bytes(PNG_1x1)
        (d / "a.gif").write_bytes(b"GIF89a" + struct.pack("<HH", 7, 9) + b"\0" * 10)
        jpg = b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"\0" * 14 + b"\xff\xc0" + struct.pack(">HBHH", 17, 8, 30, 40) + b"\0" * 8
        (d / "a.jpg").write_bytes(jpg)
        self.assertEqual(taste.image_size(str(d / "a.png")), (1, 1))
        self.assertEqual(taste.image_size(str(d / "a.gif")), (7, 9))
        self.assertEqual(taste.image_size(str(d / "a.jpg")), (40, 30))

    def test_thumb_only_serves_known_places(self):
        self.assertEqual(taste.resolve_src("/catalog/../PROTOTYPE.md"), "")
        self.assertEqual(taste.resolve_src("/etc/passwd"), "")
        self.assertTrue(taste.resolve_src("/catalog/aesthetic-sample-loud-ui.png"))
        self.assertTrue(taste.thumb("/catalog/aesthetic-sample-loud-ui.png", 480))   # small: the original


class CaretakerTasteTests(Workspace):
    """The Caretaker side: own pins get a first look, a pin can become an
    entry, and taste reaches the manager and every worker."""

    def own_pin(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        return taste.create_own({"image": data_url, "title": "Untitled pin", "notes": "the #grain here"})["item"]["id"]

    def test_pins_wait_to_settle_then_start_one_assessor_run(self):
        pid = self.own_pin()
        self.assertIn(pid, caretaker.load()["state"]["pinQueue"])
        with patch.object(caretaker, "_member", return_value={"id": caretaker.PIN_ASSESSOR}), \
             patch.object(caretaker, "availability", return_value={"muse": {"ok": True}}), \
             patch.object(caretaker, "start_job", return_value={"ok": True, "runKey": "work-1"}) as start:
            caretaker._try_pin_assess()
            start.assert_not_called()                     # still settling
            with caretaker._LOCK:
                d = caretaker.load(); d["state"]["pinQueueAt"] = 0; caretaker.save(d)
            caretaker._try_pin_assess()
        job, trigger, focus = start.call_args[0]
        self.assertEqual((job, trigger), (caretaker.PIN_ASSESSOR, "pins"))
        self.assertIn("`%s`" % pid, focus)
        self.assertIn("image-1.png", focus)
        self.assertIn("the #grain here", focus)
        self.assertEqual(caretaker.load()["state"]["pinQueue"], [])

    def test_assessment_lands_as_suggestions_for_pins_of_its_run_only(self):
        pid = self.own_pin()
        with caretaker._LOCK:
            d = caretaker.load()
            d["state"]["runs"]["work-1"] = {"key": "work-1", "job": caretaker.PIN_ASSESSOR, "status": "running",
                                            "focus": "pins:\n- pin `%s`" % pid}
            caretaker.save(d)
        caretaker.save_assessment("work-1", {"pin": pid, "family": "material", "tags": ["Warm Grain", "riso"],
                                             "closest": ["material-risograph"], "note": "Two-ink print.",
                                             "title": "Riso poster"})
        note = taste.load_note(pid)
        self.assertEqual(note["suggested"]["tags"], ["warm-grain", "riso"])
        self.assertEqual(note["title"], "Riso poster")
        self.assertFalse(note.get("tags"), "suggestions never become the user's own tags")
        item = next(i for i in taste.board()["items"] if i["id"] == pid)
        self.assertEqual(item["family"], "material")
        with self.assertRaises(ValueError):
            caretaker.save_assessment("work-1", {"pin": "o:someoneelse"})

    def test_promote_starts_muse_on_the_pin(self):
        pid = self.own_pin()
        with patch.object(caretaker, "start_job", return_value={"ok": True, "runKey": "muse-9"}) as start:
            res = caretaker.promote_pin(pid)
        self.assertTrue(res["ok"])
        job, trigger, focus = start.call_args[0]
        self.assertEqual((job, trigger), ("muse", "pin"))
        self.assertIn(pid, focus)
        self.assertEqual(taste.load_note(pid)["proposal"], "muse-9")
        self.assertFalse(caretaker.promote_pin("e:aesthetic-sample-loud")["ok"])

    def test_taste_reaches_the_manager_and_custom_workers(self):
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo", "tags": [{"tag": "glossy", "pol": -1}]})
        blocks = "\n".join(caretaker._memory_blocks())
        self.assertIn("glossy (photo)", blocks)
        self.assertIn("taste board", caretaker.manager_prompt())
        with patch.object(caretaker, "load_worker", return_value={"id": "pin-assessor", "name": "Pin assessor",
                                                                  "delivers": ["assessment"]}), \
             patch.object(caretaker, "_worker_brief", return_value="Look at pins."):
            text = caretaker.custom_worker_text("work-1", {"job": "pin-assessor", "focus": "x"})
        self.assertIn("glossy (photo)", text)
        self.assertIn("/__caretaker/assessment?run=work-1", text)
        self.assertNotIn("Delivering a finding", text)


class MapTests(Workspace):
    def test_embeddings_are_kept_per_model_and_merged(self):
        vec = base64.b64encode(struct.pack("<3f", 1, 0, 0)).decode()
        taste.save_embeddings({"model": "sample/clip", "vectors": {"/__thumb?src=a&v=1": vec}})
        taste.save_embeddings({"model": "sample/clip", "vectors": {"font:Sample": vec}})
        self.assertEqual(sorted(taste.load_embeddings("sample/clip")), ["/__thumb?src=a&v=1", "font:Sample"])
        self.assertEqual(taste._vec(vec), [1.0, 0.0, 0.0])
        self.assertEqual(taste.load_embeddings("other"), {})

    def test_regions_reach_the_digest(self):
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo", "pol": 1, "tags": [{"tag": "dawn", "pol": 1}]})
        taste.save_region({"name": "Soft light", "members": ["e:photo-sample-dawn", "e:aesthetic-sample-loud", "bad id"], "pol": 1})
        self.assertEqual(taste.regions()[0]["members"], ["e:photo-sample-dawn", "e:aesthetic-sample-loud"])
        self.assertIn('Region "Soft light" (liked, 2 cards; tags dawn)', taste.digest())
        self.assertIn("Soft light", [r["name"] for r in taste.board()["regions"]])
        taste.save_region({"name": "Soft light", "delete": True})
        self.assertEqual(taste.regions(), [])

    def test_near_liked_lists_unmarked_cards_closest_to_the_liked_ones(self):
        enc = lambda *v: base64.b64encode(struct.pack("<%df" % len(v), *v)).decode()
        items = [{"id": "e:liked", "title": "L", "images": [{"thumb": "k1"}], "taste": {"pol": 1}},
                 {"id": "e:close", "title": "C", "images": [{"thumb": "k2"}], "taste": {}},
                 {"id": "e:far", "title": "F", "images": [{"thumb": "k3"}], "taste": {}},
                 {"id": "e:marked", "title": "M", "images": [{"thumb": "k4"}], "taste": {"pol": -1}}]
        taste.save_embeddings({"model": "m", "vectors": {"k1": enc(1, 0), "k2": enc(0.9, 0.1), "k3": enc(0, 1), "k4": enc(1, 0)}})
        self.assertEqual(taste._near_liked(items, "m"), ["close", "far"])


class GuardTests(Workspace):
    def test_writes_need_the_page(self):
        class H:
            headers = {"Content-Length": "2"}
            rfile = io.BytesIO(b"{}")
            def _reply(self, code, payload):
                self.code = code
        h = H()
        taste.handle_post(h, "/__taste/pin", {})
        self.assertEqual(h.code, 403)


if __name__ == "__main__":
    unittest.main()

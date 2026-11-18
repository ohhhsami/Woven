"""Brand tastes: named tastes apart from the user's own. Marks stay in their
own taste, a project follows one brand, its digest leads with the brand and
falls back to the user's taste where the brand says nothing, fonts follow
the brand once it has marked any, and brands can be renamed, deleted,
restored and linked to global design systems."""
import base64
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_taste import PNG_1x1, Workspace, serve, taste


class BrandWorkspace(Workspace):
    def setUp(self):
        super().setUp()
        self.projects = self.work / "projects"
        (self.projects / "sample-portal" / "source").mkdir(parents=True)
        (self.projects / "other" / "source").mkdir(parents=True)
        p = patch.object(serve, "PROJECTS_DIR", str(self.projects))
        p.start()
        self.patches.append(p)
        self.brand = taste.brand_op({"op": "create", "name": "Sample",
                                     "description": "A calm portal brand. No neon, ever."})["brand"]["slug"]


class StoreTests(BrandWorkspace):
    def test_a_part_kept_for_a_brand_is_that_brands_only(self):
        img = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        res = taste.keep_parts({"id": "e:aesthetic-sample-loud", "title": "Sample loud", "family": "aesthetic",
                                "taste": self.brand, "parts": [{"image": img, "img": "/catalog/aesthetic-sample-loud-ui.png",
                                                                "box": [0, 0, 0.5, 0.5], "pol": 1, "tag": "bold-rule"}]})
        pid = res["items"][0]["id"]
        self.assertEqual(res["removed"], [], "without remove the card stays")
        self.assertEqual(res["items"][0]["home"], self.brand)
        self.assertFalse(taste.load_note(pid).get("pol"), "the record holds no mark of the user's own")
        self.assertIn("#bold-rule", taste.digest("", taste=self.brand, with_mine=False))
        self.assertNotIn("bold-rule", taste.digest())

    def test_brand_marks_stay_apart_from_mine(self):
        taste.save_marks({"id": "e:aesthetic-sample-loud", "family": "aesthetic", "pol": 1, "taste": self.brand})
        self.assertFalse(taste.load_note("e:aesthetic-sample-loud"))
        self.assertTrue((self.work / "taste" / "brands" / self.brand / "pins" / "e--aesthetic-sample-loud.md").exists())
        mine = {i["id"]: i for i in taste.board()["items"]}
        self.assertEqual(mine["e:aesthetic-sample-loud"]["taste"], {})
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo", "pol": -1})
        b = taste.board(self.brand)
        self.assertEqual(b["active"], self.brand)
        items = {i["id"]: i for i in b["items"]}
        self.assertEqual(items["e:aesthetic-sample-loud"]["taste"]["pol"], 1)
        self.assertEqual(items["e:photo-sample-dawn"]["taste"], {})
        self.assertEqual(items["e:photo-sample-dawn"]["mine"]["pol"], -1, "the user's own marks ride along for gaps")
        self.assertIn("updatedAt", items["e:photo-sample-dawn"]["mine"], "the whole own view, for the Catalog")
        self.assertNotIn("mine", items["e:aesthetic-sample-loud"], "no own marks, nothing rides along")
        self.assertEqual((b["gtasteMine"], b["regionsMine"]), ({}, []), "the Catalog's own Google Fonts marks and regions")
        self.assertNotIn("gtasteMine", taste.board(), "the user's own board needs no second copy")
        self.assertIn(self.brand, [t["slug"] for t in b["tastes"]])

    def test_unknown_brand_is_refused_for_writes_and_ignored_for_reads(self):
        with self.assertRaises(ValueError):
            taste.save_marks({"id": "e:photo-sample-dawn", "pol": 1, "taste": "nope"})
        self.assertEqual(taste.board("nope")["active"], "mine")

    def test_names_never_collide_with_mine_or_each_other(self):
        self.assertNotEqual(taste.brand_op({"op": "create", "name": "Mine"})["brand"]["slug"], "mine")
        self.assertEqual(taste.brand_op({"op": "create", "name": "Sample"})["brand"]["slug"], self.brand + "-2")

    def test_own_pin_pinned_for_a_brand(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        with patch.object(serve._caretaker, "pins_added", create=True):
            pid = taste.create_own({"image": data_url, "taste": self.brand})["item"]["id"]
        self.assertEqual(taste.load_note(pid)["home"], self.brand, "the record stays in the vault root")
        own = next(i for i in taste.board(self.brand)["items"] if i["id"] == pid)
        self.assertEqual(own["home"], self.brand)
        taste.save_marks({"id": pid, "pol": 1, "taste": self.brand})
        taste.save_marks({"id": pid, "pol": 0, "taste": self.brand})
        self.assertFalse(taste.load_note(pid, self.brand), "a cleared marks-only note goes")
        self.assertTrue(taste.load_note(pid), "the pin itself stays")

    def test_rename_moves_marks_in_every_taste(self):
        taste.save_marks({"id": "p:aesthetic-sample-new", "family": "aesthetic", "pol": 1})
        taste.save_marks({"id": "p:aesthetic-sample-new", "family": "aesthetic", "pol": -1, "taste": self.brand})
        taste.rename_card("p:aesthetic-sample-new", "e:aesthetic-sample-new")
        self.assertEqual(taste.load_note("e:aesthetic-sample-new")["pol"], 1)
        self.assertEqual(taste.load_note("e:aesthetic-sample-new", self.brand)["pol"], -1)
        self.assertFalse(taste.load_note("p:aesthetic-sample-new", self.brand))

    def test_delete_and_restore(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        with patch.object(serve._caretaker, "pins_added", create=True):
            pid = taste.create_own({"image": data_url, "taste": self.brand})["item"]["id"]
        taste.set_project_brand("sample-portal", self.brand)
        taste.brand_op({"op": "delete", "slug": self.brand})
        self.assertFalse(taste.brand_exists(self.brand))
        self.assertEqual(taste.project_brand("sample-portal"), "", "a project on a deleted brand follows the user")
        self.assertEqual(next(i for i in taste.board()["items"] if i["id"] == pid)["home"], "mine")
        taste.brand_op({"op": "restore", "slug": self.brand})
        self.assertEqual(taste.project_brand("sample-portal"), self.brand)
        self.assertEqual(next(i for i in taste.board()["items"] if i["id"] == pid)["home"], self.brand)

    def test_rename_and_describe(self):
        taste.brand_op({"op": "rename", "slug": self.brand, "name": "Sample Portal"})
        taste.brand_op({"op": "describe", "slug": self.brand, "description": "Quiet and exact."})
        b = taste.load_brand(self.brand)
        self.assertEqual((b["name"], b["description"]), ("Sample Portal", "Quiet and exact."))
        with self.assertRaises(ValueError):
            taste.brand_op({"op": "rename", "slug": "mine", "name": "x"})


class ProjectTests(BrandWorkspace):
    def test_project_follows_one_brand(self):
        self.assertEqual(taste.project_brand("sample-portal"), "")
        taste.set_project_brand("sample-portal", self.brand)
        self.assertEqual(json.loads((self.projects / "sample-portal" / ".brand.json").read_text())["brand"], self.brand)
        self.assertEqual(taste.project_brand("sample-portal"), self.brand)
        self.assertEqual(taste.project_brand("other"), "")
        users = next(t for t in taste.list_tastes() if t["slug"] == self.brand)["projects"]
        self.assertEqual([u["id"] for u in users], ["sample-portal"])
        taste.set_project_brand("sample-portal", "")
        self.assertFalse((self.projects / "sample-portal" / ".brand.json").exists())
        with self.assertRaises(ValueError):
            taste.set_project_brand("sample-portal", "nope")

    def test_global_design_system_names_its_brand(self):
        gds = self.work / "design-systems" / "sample"
        gds.mkdir(parents=True)
        (gds / "meta.json").write_text(json.dumps({"id": "sample", "label": "Sample DS"}))
        taste.brand_op({"op": "link-ds", "slug": self.brand, "designSystems": ["sample"]})
        self.assertEqual(json.loads((gds / "meta.json").read_text())["brand"], self.brand)
        row = next(t for t in taste.list_tastes() if t["slug"] == self.brand)
        self.assertEqual(row["designSystems"], [{"id": "sample", "label": "Sample DS"}])
        taste.brand_op({"op": "link-ds", "slug": self.brand, "designSystems": []})
        self.assertNotIn("brand", json.loads((gds / "meta.json").read_text()))


class DigestTests(BrandWorkspace):
    def setUp(self):
        super().setUp()
        taste.save_marks({"id": "e:aesthetic-sample-loud", "family": "aesthetic", "pol": 1, "taste": self.brand,
                          "tags": [{"tag": "hairline", "pol": 1}]})
        taste.save_marks({"id": "e:photo-sample-dawn", "family": "photo", "pol": 1,
                          "tags": [{"tag": "golden-hour", "pol": 1}]})
        taste.set_project_brand("sample-portal", self.brand)

    def test_no_brand_reads_exactly_as_before(self):
        d = taste.digest("photo")
        self.assertTrue(d.startswith("# The user's taste for Photography\n"))
        self.assertNotIn("Brand", d)
        self.assertEqual(taste.digest("photo", project="other"), d)
        self.assertEqual(taste.digest("photo", project="no-such-project"), d)

    def test_brand_project_leads_with_the_brand(self):
        d = taste.digest("aesthetic", project="sample-portal")
        self.assertTrue(d.startswith("# Brand taste: Sample for Aesthetics (this project follows it)"), d[:80])
        self.assertIn("About the brand: A calm portal brand. No neon, ever.", d)
        self.assertLess(d.index("hairline"), d.index("# The user's own taste"))
        self.assertNotIn("has no marks for", d)

    def test_where_the_brand_is_silent_the_user_fills_the_gap(self):
        d = taste.digest("photo", project="sample-portal")
        self.assertIn("The brand has no marks for Photography yet: lean on the user's own taste below.", d)
        self.assertIn("golden-hour", d.split("# The user's own taste")[1])
        self.assertLessEqual(len(d), 2400 + 8)

    def test_explicit_brand_taste(self):
        self.assertTrue(taste.digest("", taste=self.brand).startswith("# Brand taste: Sample (a brand)"))

    def test_fonts_follow_the_brand_once_it_marks_a_font(self):
        self.assertEqual(taste.fonts_taste("sample-portal"), "mine")
        taste.save_marks({"id": "f:sample-sans", "family": "font", "pol": 1, "taste": self.brand})
        self.assertEqual(taste.fonts_taste("sample-portal"), self.brand)
        self.assertEqual(taste.font_taste("sample-sans", self.brand)["pol"], 1)
        self.assertEqual(taste.fonts_taste("other"), "mine")


class CaretakerBrandTests(BrandWorkspace):
    """The Caretaker searches for every brand: each brand's digest in its
    context, drafts and findings tagged with the taste they are for, and a
    brand's no kept apart from the user's own."""

    def setUp(self):
        super().setUp()
        import caretaker
        self.ck = caretaker
        taste.save_marks({"id": "e:aesthetic-sample-loud", "family": "aesthetic", "taste": self.brand,
                          "tags": [{"tag": "hairline", "pol": 1}]})
        self.second = taste.brand_op({"op": "create", "name": "Bolt"})["brand"]["slug"]

    def test_every_brand_reaches_the_manager_within_the_cap(self):
        block = self.ck._taste_block()
        self.assertTrue(block.startswith("## The user's taste"))
        self.assertIn("### Brand `%s`" % self.brand, block)
        self.assertIn("### Brand `%s`" % self.second, block)
        self.assertIn("hairline", block.split("### Brand `%s`" % self.brand)[1])
        self.assertLessEqual(len(block), self.ck.TASTE_BLOCK_CHARS + 400)
        self.assertIn("each brand", self.ck.manager_prompt())

    def test_drafts_say_which_taste_they_are_for(self):
        self.assertEqual(self.ck._taste_slug({}), "mine")
        self.assertEqual(self.ck._taste_slug({"taste": self.brand}), self.brand)
        with self.assertRaises(ValueError):
            self.ck._taste_slug({"taste": "nope"})

    def test_waiting_find_names_its_brand(self):
        d = self.work / ".caretaker" / "proposals" / "aesthetic-sample-for"
        d.mkdir(parents=True)
        (d / "proposal.json").write_text(json.dumps({"id": "aesthetic-sample-for", "kind": "entry", "status": "pending",
                                                     "family": "aesthetic", "title": "Sample signage", "taste": self.brand}))
        p = next(x for x in self.ck.list_proposals("pending") if x["id"] == "aesthetic-sample-for")
        self.assertEqual(p["tasteName"], "Sample")
        item = next(i for i in taste.board()["items"] if i["id"] == "p:aesthetic-sample-for")
        self.assertEqual(item["forTaste"], self.brand)
        self.ck.reject("aesthetic-sample-for", "too loud")
        rows = (self.work / ".caretaker" / "rejections.jsonl").read_text()
        self.assertEqual(json.loads(rows.strip().splitlines()[-1])["taste"], self.brand)
        self.assertIn("for brand `%s`: too loud" % self.brand, "\n".join(self.ck._memory_blocks()))
        # a brand's turned-down find reads as a no for that brand, not for the user
        self.assertEqual(next(i for i in taste.board()["items"] if i["id"] == "p:aesthetic-sample-for")["taste"], {})
        self.assertEqual(next(i for i in taste.board(self.brand)["items"]
                              if i["id"] == "p:aesthetic-sample-for")["taste"]["pol"], -1)

    def test_muse_spreads_a_run_across_tastes(self):
        with self.ck._LOCK:
            d = self.ck.load()
            d["state"]["runs"]["muse-1"] = {"key": "muse-1", "job": "muse", "status": "running"}
            self.ck.save(d)
        text = self.ck.worker_text("muse-1")
        self.assertIn("## Tastes this run", text)
        self.assertIn("`%s`" % self.brand, text.split("## Tastes this run")[1])
        self.assertIn('"taste": "mine"', text)

    def test_pin_for_a_brand_is_assessed_for_that_brand(self):
        data_url = "data:image/png;base64," + base64.b64encode(PNG_1x1).decode()
        with patch.object(serve._caretaker, "pins_added", create=True):
            pid = taste.create_own({"image": data_url, "taste": self.brand})["item"]["id"]
        brief = taste.pin_brief([pid])
        self.assertIn('pinned for the brand "Sample"', brief)
        self.assertIn("hairline", brief)


class GuardTests(BrandWorkspace):
    def test_brand_writes_need_the_page(self):
        import io
        class H:
            headers = {"Content-Length": "2"}
            rfile = io.BytesIO(b"{}")
            def _reply(self, code, payload):
                self.code = code
        for path in ("/__taste/brands", "/__taste/project-brand"):
            h = H()
            taste.handle_post(h, path, {})
            self.assertEqual(h.code, 403, path)


if __name__ == "__main__":
    unittest.main()

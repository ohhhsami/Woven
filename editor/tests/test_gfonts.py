"""Google Fonts on the catalog board: the metadata list (cached, one card per
superfamily), the description from google/fonts, and adding a family to the
workspace font library (latin files only, marks follow the family). No
network: the fetches are faked."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gfonts
import serve
import taste

META = ")]}'\n" + json.dumps({"familyMetadataList": [
    {"family": "Sample Grotesk", "category": "Sans Serif", "stroke": "Sans Serif", "designers": ["A. Type"],
     "dateAdded": "2026-10-01", "popularity": 5, "trending": 2, "axes": [{"tag": "wght", "min": 300, "max": 700}],
     "fonts": {"400": {"thickness": 5, "width": 6, "slant": 1}, "700": {}}},
    {"family": "Sample Serif 10", "category": "Serif", "stroke": "Serif", "dateAdded": "2026-10-20", "trending": 1,
     "fonts": {"400": {}, "400i": {}}},
    {"family": "Sample Serif 20", "category": "Serif", "stroke": "Serif", "dateAdded": "2026-10-20", "trending": 3,
     "fonts": {"400": {}}},
    {"family": "Noto Sans Sample", "category": "Sans Serif", "isNoto": True, "trending": 0, "fonts": {"400": {}}},
]})
CSS = """/* cyrillic */
@font-face { font-family: 'Sample Grotesk'; font-style: normal; font-weight: 300 700; src: url(https://fonts.gstatic.com/a-cyr.woff2) format('woff2'); }
/* latin */
@font-face { font-family: 'Sample Grotesk'; font-style: normal; font-weight: 300 700; src: url(https://fonts.gstatic.com/a-lat.woff2) format('woff2'); }
"""
ABOUT = "<p>Sample Grotesk is a <b>sturdy</b> sans for interfaces. It has a big x-height.</p>"


def fake_get(url, limit=0):
    if url == gfonts.META_URL:
        return META.encode()
    if "DESCRIPTION" in url:
        if "/ofl/samplegrotesk/" in url:
            return ABOUT.encode()
        raise OSError("404")
    if url.startswith("https://fonts.googleapis.com/css2"):
        assert ":wght@300..700" in url, url
        return CSS.encode()
    if url.endswith("a-lat.woff2"):
        return b"wOF2" + b"\0" * 64
    raise AssertionError("unexpected fetch " + url)


class GoogleFontsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        gfonts._MEM.clear()
        self.patches = [patch.object(serve, "WORKSPACE_DIR", self.tmp.name), patch.object(gfonts, "_get", side_effect=fake_get)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        gfonts._MEM.clear()
        self.tmp.cleanup()

    def test_listing_sorts_hides_noto_and_collapses_cuts(self):
        self.assertEqual([f["family"] for f in gfonts.listing("trending")], ["Sample Serif 10", "Sample Grotesk"])
        self.assertEqual([f["family"] for f in gfonts.listing("trending", q="sample serif")], ["Sample Serif 10", "Sample Serif 20"])
        row = gfonts.find("sample grotesk")
        self.assertEqual((row["weights"], row["metrics"]["thickness"]), ([400, 700], 5))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, ".cache", "gfonts", "metadata.json")))

    def test_stale_cache_is_used_when_google_is_unreachable(self):
        gfonts.metadata()
        gfonts._MEM.clear()
        with patch.object(gfonts, "_get", side_effect=OSError("offline")):
            self.assertEqual(len(gfonts.metadata(fresh=True)["families"]), 4)

    def test_about_is_plain_text_with_licence(self):
        a = gfonts.about("Sample Grotesk")
        self.assertEqual(a["licence"], "SIL Open Font License 1.1")
        self.assertTrue(a["text"].startswith("Sample Grotesk is a sturdy sans"))
        self.assertEqual(gfonts.about("Sample Serif 10")["text"], "")

    def test_install_takes_the_latin_file_and_carries_marks(self):
        taste.save_marks({"id": "g:Sample Grotesk", "family": "font", "pol": 1, "tags": [{"tag": "sturdy", "pol": 1}]})
        with patch.object(serve, "_rebuild_fontface_css") as css:
            res = gfonts.install("Sample Grotesk")
        self.assertEqual(res, {"ok": True, "slug": "sample-grotesk", "faces": 1})
        fonts = os.path.join(self.tmp.name, "fonts")
        self.assertEqual(sorted(os.listdir(fonts)), ["fonts.json", "sample-grotesk--300-700.woff2"])
        row = json.loads(Path(fonts, "fonts.json").read_text(encoding="utf-8"))["sample-grotesk"]
        self.assertEqual((row["family"], row["cat"], row["roles"]), ("Sample Grotesk", "sans", ["display", "text"]))
        self.assertIn("SIL Open Font License", row["note"])
        css.assert_called_once()
        self.assertEqual(taste.load_note("f:sample-grotesk")["pol"], 1)
        self.assertEqual(taste.load_note("g:Sample Grotesk"), {})
        self.assertEqual(taste.font_taste("sample-grotesk")["tags"], [{"tag": "sturdy", "pol": 1}])
        self.assertTrue(gfonts.install("Sample Grotesk")["already"])


if __name__ == "__main__":
    unittest.main()

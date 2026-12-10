"""preview_screenshot sends the model a shrunk image: what a screenshot costs
is its pixel count, not its file size."""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "qa"))
import preview_mcp  # noqa: E402

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


def png(w, h):
    out = io.BytesIO()
    Image.new("RGB", (w, h), (10, 120, 200)).save(out, "PNG")
    return out.getvalue()


@unittest.skipIf(Image is None, "Pillow missing")
class ShrinkTests(unittest.TestCase):
    def size(self, data):
        return Image.open(io.BytesIO(data)).size

    def test_a_viewport_shot_is_capped_on_the_long_edge(self):
        data, w, h, scaled = preview_mcp._shrink_for_model(png(1280, 800), 720)
        self.assertTrue(scaled)
        self.assertEqual(self.size(data), (720, 450))
        self.assertEqual((w, h), (720, 450))

    def test_a_small_image_is_left_alone(self):
        raw = png(500, 300)
        data, _w, _h, scaled = preview_mcp._shrink_for_model(raw, 720)
        self.assertFalse(scaled)
        self.assertEqual(data, raw)

    def test_a_full_page_shot_is_capped_in_height_too(self):
        data, _w, _h, scaled = preview_mcp._shrink_for_model(png(1280, 6000), 720, preview_mcp.SHOT_MAX_FULL_H)
        self.assertTrue(scaled)
        w, h = self.size(data)
        self.assertLessEqual(h, preview_mcp.SHOT_MAX_FULL_H)
        self.assertLessEqual(w, 720)

    def test_a_bigger_look_can_be_asked_for(self):
        data, *_ = preview_mcp._shrink_for_model(png(1280, 800), 1100)
        self.assertEqual(self.size(data)[0], 1100)

    def test_a_file_that_is_not_an_image_comes_back_as_it_was(self):
        data, _w, _h, scaled = preview_mcp._shrink_for_model(b"nope", 720)
        self.assertEqual((data, scaled), (b"nope", False))


if __name__ == "__main__":
    unittest.main()

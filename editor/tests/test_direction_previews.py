"""Direction card previews: generated mockups on the lightest keyed image model
by default, recoloured catalog images when turned off or with no key
(editor/serve.py _direction_preview_plan).

Run: python3 -m unittest discover -s editor/tests -p test_direction_previews.py -v
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import serve
from kinds.capabilities import _parse_media_models


def keys(*providers):
    return lambda p: "k" if p in providers else None


class PlanTests(unittest.TestCase):
    def plan(self, on=True, providers=("openai",)):
        cfg = dict(serve._compact_config(), directionPreviewImages=on)
        with patch.object(serve, "_compact_config", return_value=cfg), \
             patch.object(serve, "_resolve_provider_key", side_effect=keys(*providers)):
            return serve._direction_preview_plan()

    def test_on_by_default(self):
        self.assertIs(serve.COMPACT_DEFAULTS["directionPreviewImages"], True)

    def test_generates_on_the_light_model_of_a_keyed_provider(self):
        p = self.plan(providers=("openai",))
        self.assertEqual((p["mode"], p["provider"], p["model"]),
                         ("generate", "openai", "gpt-image-1-mini"))

    def test_skips_providers_without_a_key(self):
        p = self.plan(providers=("fal",))
        self.assertEqual((p["mode"], p["model"]), ("generate", "fal-ai/flux/schnell"))

    def test_recolours_when_turned_off(self):
        self.assertEqual(self.plan(on=False)["mode"], "recolor")

    def test_recolours_with_no_key(self):
        self.assertEqual(self.plan(providers=())["mode"], "recolor")

    def test_only_fast_models_are_marked_light(self):
        light = [m["id"] for m in _parse_media_models()["imageModels"] if m["light"]]
        self.assertIn("gpt-image-1-mini", light)
        self.assertNotIn("gpt-image-2", light)


if __name__ == "__main__":
    unittest.main()

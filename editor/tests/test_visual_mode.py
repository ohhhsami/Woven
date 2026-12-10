"""The visual check's look mode (`visualMode`: full / quick).

Quick drops the look-loop subagent from the end-of-turn checks and leaves the
screenshot QA, which the image judge scores. It only applies while an image
judge answers for the thread; otherwise it runs as full."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kinds import capabilities  # noqa: E402

VERIFIER_ROW = "`woven:visual-verifier` - the look-loop"
QUICK_NOTE = "Visual verification is in QUICK mode"


class VisualModeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def pre(self, guards, jev):
        return capabilities.capabilities_preamble(
            project_root=self.tmp, tier="normal", prototype="main", guards=guards, jev=jev)

    def test_normalize(self):
        n = capabilities.normalize_guards
        self.assertEqual(n({})["visualMode"], "full")
        self.assertEqual(n(None)["visualMode"], "full")
        self.assertEqual(n({"visualMode": "quick"})["visualMode"], "quick")
        self.assertEqual(n({"visualMode": "bogus"})["visualMode"], "full")
        self.assertEqual(n({"visualMode": 3})["visualMode"], "full")

    def test_block_full_by_default(self):
        text = capabilities.end_checks_block("main")
        self.assertIn(VERIFIER_ROW, text)
        self.assertNotIn(QUICK_NOTE, text)

    def test_block_quick_names_the_judge_and_drops_the_loop(self):
        text = capabilities.end_checks_block("main", visual_quick="Clef")
        self.assertNotIn(VERIFIER_ROW, text)
        self.assertIn(QUICK_NOTE, text)
        self.assertIn("Clef scores each changed screen", text)
        self.assertIn("`woven:visual-qa`", text)
        self.assertIn("## Visual QA: fixed", text)
        self.assertNotIn("## Visual verifier", text)

    def test_quick_applies_only_with_an_image_judge(self):
        quick = {"visualMode": "quick"}
        judged = self.pre(quick, {"text": None, "image": "Clef"})
        self.assertIn(QUICK_NOTE, judged)
        self.assertNotIn(VERIFIER_ROW, judged)
        # No image judge answering: quick runs as full.
        for jev in ({"text": "Jev", "image": None}, False):
            pre = self.pre(quick, jev)
            self.assertNotIn(QUICK_NOTE, pre)
            self.assertIn(VERIFIER_ROW, pre)

    def test_full_keeps_the_verifier_even_with_a_judge(self):
        pre = self.pre({"visualMode": "full"}, {"text": None, "image": "Clef"})
        self.assertIn(VERIFIER_ROW, pre)
        self.assertNotIn(QUICK_NOTE, pre)

    def test_visual_off_ignores_the_mode(self):
        pre = self.pre({"visual": False, "visualMode": "quick"}, {"text": None, "image": "Clef"})
        self.assertNotIn(QUICK_NOTE, pre)
        self.assertNotIn(VERIFIER_ROW, pre)


if __name__ == "__main__":
    unittest.main()

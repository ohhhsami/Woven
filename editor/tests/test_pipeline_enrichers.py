"""Pipeline ledger: style enrichers run before the visual pass and block
completion until they have run (editor/serve.py _pipeline_assemble).

Run: python3 -m unittest discover -s editor/tests -p test_pipeline_enrichers.py -v
"""
from pathlib import Path
import sys
import unittest

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import serve


class EnricherOrderTests(unittest.TestCase):
    def ids(self, picks):
        phases, _ = serve._pipeline_assemble(picks)
        return [p["id"] for p in phases]

    def test_enrichers_move_before_visual_whatever_the_pick_order(self):
        ids = self.ids(["art-director-orchestrator", "visual-orchestrator",
                        "photography-orchestrator", "illustration-orchestrator"])
        self.assertEqual(ids, ["art-director-orchestrator", "prototype",
                               "photography-orchestrator", "illustration-orchestrator",
                               "visual-orchestrator"])

    def test_later_phases_stay_after_visual(self):
        ids = self.ids(["visual-orchestrator", "material-orchestrator",
                        "shader-orchestrator"])
        self.assertEqual(ids, ["prototype", "shader-orchestrator",
                               "visual-orchestrator", "material-orchestrator"])

    def test_no_visual_pass_keeps_pick_order(self):
        ids = self.ids(["photography-orchestrator", "material-orchestrator"])
        self.assertEqual(ids, ["prototype", "photography-orchestrator",
                               "material-orchestrator"])


class EnricherBlocksTests(unittest.TestCase):
    def test_unrun_enrichment_keeps_the_build_open(self):
        phases, rec = serve._pipeline_assemble(["visual-orchestrator",
                                                "photography-orchestrator"])
        for ph in phases:
            for s in ph["steps"]:
                if ph["id"] != "photography-orchestrator":
                    s["status"] = "done"
        out = serve._pipeline_outstanding({"phases": phases, "reconciliation": rec})
        self.assertEqual([(o["phaseId"], o["stepId"]) for o in out],
                         [("photography-orchestrator", "enrich")])


if __name__ == "__main__":
    unittest.main()

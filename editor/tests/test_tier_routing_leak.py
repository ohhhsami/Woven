"""Setup-path routing must not leak into the leaf / scoped / normal tiers.

Those tiers are built by cutting the routing sections out of the setup
preamble, and two routing blocks used to survive the cut: the END-OF-WORK gate
(dispatch the polish orchestrator before saying done) and the vibe block's
"dispatch visual-orchestrator once per visual concept". A leaf was told to
dispatch polish while its own stub said it never routes, and a small CSS fix in
a working thread ran the polish checklist.

Run: python3 -m unittest discover -s editor/tests -p test_tier_routing_leak.py -v
"""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kinds import capabilities as caps


class TierRoutingLeakTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.tiers = {t: caps.capabilities_preamble(tmp, tier=t, guards={"dsGuard": False})
                         for t in ("setup", "normal", "scoped", "leaf")}
            cls.routing = caps.orchestrator_routing_text(tmp)

    def test_end_of_work_gate_is_setup_only(self):
        self.assertIn("END-OF-WORK GATE", self.tiers["setup"])
        for t in ("normal", "scoped", "leaf"):
            self.assertNotIn("END-OF-WORK GATE", self.tiers[t], t)
            # The gate pointed at sections only setup carries.
            self.assertNotIn("Dispatch template", self.tiers[t], t)

    def test_per_concept_visual_dispatch_lives_in_routing(self):
        for t in ("normal", "scoped", "leaf"):
            self.assertNotIn("one per visual concept", self.tiers[t], t)
            # The style rule itself still reaches every tier.
            self.assertIn("Every visual element matches the project's vibe", self.tiers[t], t)
        setup = self.tiers["setup"]
        image = setup.find("## Image creation: dispatch visual-orchestrator FIRST")
        self.assertGreater(setup.find("one per visual concept"), image)
        self.assertIn("one per visual concept", self.routing)

    def test_working_threads_get_the_short_orchestrator_note(self):
        for t in ("normal", "scoped"):
            self.assertIn("## Orchestrators from this thread", self.tiers[t], t)
            self.assertIn("does not run on its own after an edit", self.tiers[t], t)
        self.assertNotIn("## Orchestrators from this thread", self.tiers["leaf"])
        self.assertNotIn("## Orchestrators from this thread", self.tiers["setup"])

    def test_note_follows_the_disable_list(self):
        self.assertNotIn("interactive-polish-orchestrator",
                         caps._iteration_orchestrator_note({"visual-orchestrator"}))
        self.assertNotIn("visual-orchestrator`",
                         caps._iteration_orchestrator_note({"interactive-polish-orchestrator"}))
        self.assertEqual(caps._iteration_orchestrator_note(set()), "")

    def test_one_restrained_list_everywhere(self):
        polish = self.tiers["setup"].split("## Interactive polish: dispatch")[1].split("\n## ")[0]
        gate = self.tiers["setup"].split("END-OF-WORK GATE")[1]
        note = self.tiers["normal"].split("## Orchestrators from this thread")[1]
        for slug in caps.POLISH_RESTRAINED_SLUGS:
            for where, text in (("polish section", polish), ("gate", gate), ("note", note)):
                self.assertIn(slug, text, f"{slug} missing from {where}")

    def test_added_orchestrator_rules_reach_the_fetched_routing(self):
        # A manifest `hardRule` lands at the end of the setup preamble, outside
        # the region the routing doc slices, so it must be appended on its own.
        rule = "\n\n## Added rule: dispatch sample-orchestrator FIRST\n\nSAMPLE_RULE_BODY"
        real = caps._dynamic_hard_rule_sections
        caps._dynamic_hard_rule_sections = lambda ids: rule
        try:
            with tempfile.TemporaryDirectory() as tmp:
                setup = caps.capabilities_preamble(tmp, tier="setup")
                routing = caps.orchestrator_routing_text(tmp)
        finally:
            caps._dynamic_hard_rule_sections = real
        self.assertIn("SAMPLE_RULE_BODY", setup)
        self.assertIn("SAMPLE_RULE_BODY", routing)
        self.assertEqual(routing.count("SAMPLE_RULE_BODY"), 1)

    def test_polish_respects_the_approved_roster(self):
        # Mental-model step 8 runs polish only when the roster approved it; the
        # trigger table and the END-OF-WORK gate must say the same, checked
        # right after the explicit-ask row and before the DS / genre checks.
        setup = self.tiers["setup"]
        table = setup.split("### The trigger - gated, in order")[1].split("\n### ")[0]
        self.assertLess(table.find("The user explicitly asked for polish"),
                        table.find("Polish is not in this build's approved roster"))
        self.assertLess(table.find("Polish is not in this build's approved roster"),
                        table.find("`meta.dsRef` is set"))
        gate = setup.split("END-OF-WORK GATE")[1]
        self.assertIn("Skip the next three sub-checks", gate)
        self.assertLess(gate.find("in this build's approved roster"), gate.find("Is `meta.dsRef` set"))
        self.assertIn("(in the approved roster + no DS + expressive genre", gate)

    def test_no_long_dashes(self):
        for t, text in self.tiers.items():
            self.assertNotIn("—", text, t)
            self.assertNotIn("–", text, t)


if __name__ == "__main__":
    unittest.main()

"""Impact QA: the opt-in check that looks for OTHER screens and flows a change
broke (docs/agents/impact-qa.md). Off by default, rides only the interactive
tiers, never inherited by a child run its parent waits on, and never fixes
anything without asking the user."""
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
REPO = EDITOR.parent
sys.path.insert(0, str(EDITOR))
import run_jobs
import serve
from kinds import capabilities as caps

HEADER = "### IMPACT QA - mandatory gate"


class ImpactQaTests(unittest.TestCase):
    def test_off_unless_asked(self):
        self.assertFalse(caps.normalize_guards(None)["impactQa"])
        self.assertFalse(caps.normalize_guards({"visual": False})["impactQa"])
        self.assertTrue(caps.normalize_guards({"impactQa": True})["impactQa"])
        self.assertFalse(serve._normalize_chat_guards(None)["impactQa"])

    def test_rides_the_interactive_tiers_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            for tier in ("normal", "scoped", "setup"):
                on = caps.capabilities_preamble(tmp, tier=tier, prototype="main", guards={"impactQa": True})
                off = caps.capabilities_preamble(tmp, tier=tier, prototype="main", guards={"impactQa": False})
                self.assertEqual(on.count(HEADER), 1, tier)
                self.assertNotIn(HEADER, off, tier)
            leaf = caps.capabilities_preamble(tmp, tier="leaf", guards={"impactQa": True})
            self.assertNotIn(HEADER, leaf)

    def test_named_in_the_closing_checks_list(self):
        # The closing list is the set the agent dispatches; a check missing
        # from it was skipped even with its stub in the preamble.
        closing = "### The checks before you say a changed screen is done"
        with tempfile.TemporaryDirectory() as tmp:
            for visual in (True, False):
                for tier in ("normal", "scoped", "setup"):
                    on = caps.capabilities_preamble(tmp, tier=tier, prototype="main",
                                                    guards={"visual": visual, "impactQa": True, "reqQa": True})
                    tail = on[on.index(closing):]
                    self.assertIn("impact QA, a general-purpose subagent", tail, (tier, visual))
                    self.assertIn("requirement QA, a general-purpose subagent", tail, (tier, visual))
                    self.assertIn("so a skip is never silent", tail, (tier, visual))
                    # Reported as one `checks` block the chat draws as tabs.
                    self.assertIn("REPORT the checks in ONE fenced `checks` block", tail, (tier, visual))
                    self.assertIn("```checks\n", tail, (tier, visual))
                    self.assertIn("## Impact QA: ask", tail, (tier, visual))
                    self.assertEqual("## Visual QA:" in tail, visual, (tier, visual))
                    off = caps.capabilities_preamble(tmp, tier=tier, prototype="main", guards={"visual": visual})
                    self.assertNotIn("impact QA, a general-purpose subagent", off, (tier, visual))
                    self.assertNotIn("so a skip is never silent", off, (tier, visual))
                    self.assertEqual(closing in off, visual, (tier, visual))

    def test_stub_asks_before_any_fix(self):
        stub = caps.IMPACT_QA_STUB
        self.assertIn("docs/agents/impact-qa.md", stub)
        self.assertIn("Never apply an impact fix on your own", stub)
        self.assertIn('multiSelect="true"', stub)
        self.assertIn('id="impact-qa"', stub)
        self.assertNotIn("—", stub)
        self.assertNotIn("–", stub)
        spec = (REPO / "docs" / "agents" / "impact-qa.md").read_text()
        self.assertIn("You do NOT edit anything", spec)
        self.assertIn("IMPACT-QA <CLEAN|FINDINGS|SKIPPED>", spec)
        self.assertNotIn("—", spec)
        self.assertNotIn("–", spec)

    def test_kinds_of_change_are_walked_whole_and_shown_in_part(self):
        # One list of kinds of change (docs/agents/impact-types.md), walked in
        # full by impact QA and by Triage; the user sees only the kinds that
        # apply, never the walk.
        kinds_doc = (REPO / "docs" / "agents" / "impact-types.md").read_text()
        for d in ("—", "–"):
            self.assertNotIn(d, kinds_doc)
        names = set()
        for line in kinds_doc.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if line.startswith("| ") and len(cells) == 3 and cells[0] not in ("Type", "---"):
                self.assertTrue(cells[1] and cells[2], line)
                names.add(cells[0])
        self.assertGreaterEqual(len(names), 26)
        # Every type a signal or an example points at is a row of the list.
        for name in ("One becomes several", "A link gets its own details", "What makes it unique",
                     "Valid from a date", "A new status or stage", "Required becomes optional",
                     "Worked out or typed in", "A new rule", "The order of a list"):
            self.assertIn(name, names)
        self.assertIn("never name a type\n   that does not apply", kinds_doc)

        spec = (REPO / "docs" / "agents" / "impact-qa.md").read_text()
        self.assertIn("Read `impact-types.md`, in the same folder as this file", spec)
        self.assertIn("walked=<types walked>", spec)
        self.assertIn("types: <type name>", spec)
        self.assertIn("missing:\n  - [small|large]", spec)

        stub = caps.IMPACT_QA_STUB
        self.assertIn("Kinds of change: One becomes several, A new rule.", stub)
        self.assertIn("Never list the kinds that do not apply", stub)
        self.assertIn("breaks / degrades / missing finding", stub)

        triage = caps.TRIAGE_MODE_MESSAGE
        self.assertIn("docs/agents/impact-types.md", triage)
        self.assertIn("**Kind of change**", triage)
        self.assertIn("Never name a type that does not apply.", triage)
        self.assertIn("**One becomes several**", triage)

    def test_children_the_parent_waits_on_do_not_inherit_it(self):
        parent = SimpleNamespace(run_id="parent", project_root="/fixture/a", prototype="main",
                                 guards={"visual": True, "dsGuard": True, "reqQa": True, "impactQa": True},
                                 lock=threading.Lock())
        with patch.dict(serve.RUNS, {"parent": parent}, clear=True):
            child = serve._delegated_context("/fixture/a", {"parent": "parent"}, {})["guards"]
        self.assertFalse(child["impactQa"])
        self.assertTrue(child["reqQa"])
        # A plan-split thread is a thread the user works in: it keeps the check.
        self.assertTrue(serve._delegated_guards(parent.guards)["impactQa"])

    def test_dispatch_counts_as_a_qa_check(self):
        event = {"type": "tool_use", "id": "call", "name": "Agent",
                 "input": {"subagent_type": "general-purpose",
                           "prompt": "Read /x/docs/agents/impact-qa.md and execute it."}}
        self.assertEqual(run_jobs.observe({}, event, "claude")["qaCheck"], "impact QA")


if __name__ == "__main__":
    unittest.main()

"""Exercise the installed source-write hook with old and compact ledgers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


HOOK = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "require-orchestrator.sh"


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "hook needs Bash and jq")
class CompactOwnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.transcript = self.root / "chat.jsonl"
        self.transcript.write_text("")

    def check_write(self, relative, phases, *, pending=False, spawn=""):
        (self.root / "pipeline.json").write_text(json.dumps({
            "reconciliation": {"required": pending}, "phases": phases,
        }))
        return subprocess.run(
            ["bash", str(HOOK)], input=json.dumps({
                "tool_input": {"file_path": str(self.root / "source" / "sample" / relative)},
                "transcript_path": str(self.transcript),
            }), env=dict(os.environ, TH_PROJECT_ROOT=str(self.root), TH_SPAWN_KIND=spawn),
            text=True, capture_output=True)

    def test_compact_phase_owns_its_protected_output_while_host_html_and_node_run_pass(self):
        phases = [{"id": "simulation-orchestrator", "recipeVersion": 2,
                   "execution": {"procedure": "docs/agents/compact-build.md"}}]
        runtime = "simulations/place/runtime.html"
        blocked = self.check_write(runtime, phases)
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("/__workflow/surface", blocked.stderr)
        self.assertNotIn("dispatch the matching orchestrator via Task", blocked.stderr)
        self.assertEqual(self.check_write("index.html", phases).returncode, 0)
        self.assertEqual(self.check_write(runtime, phases, spawn="node-agent").returncode, 0)

    def test_visual_owner_message_follows_selected_resolved_phase(self):
        phase = {"id": "visual-orchestrator", "recipeVersion": 2,
                 "execution": {"procedure": "docs/agents/compact-build.md"}}
        active = self.check_write("images/mascot.png", [phase])
        self.assertEqual(active.returncode, 2)
        self.assertIn("selected compact phase", active.stderr)
        for phases, pending in (([], False), ([dict(phase, deferred=True)], False),
                                ([dict(phase, recipeVersion=1)], False), ([phase], True)):
            legacy = self.check_write("images/mascot.png", phases, pending=pending)
            self.assertEqual(legacy.returncode, 2)
            self.assertIn('Task(subagent_type: "visual-orchestrator"', legacy.stderr)

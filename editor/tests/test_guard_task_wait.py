"""guard-task-wait.py: open-ended waits on a background task's output file are
refused, and QA calls get the 10-minute Bash timeout.

Run: python3 -m unittest discover -s editor/tests -p test_guard_task_wait.py -v
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

HOOK = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "guard-task-wait.py"
_spec = importlib.util.spec_from_file_location("guard_task_wait", HOOK)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)

OUT = "/private/tmp/claude-501/x/tasks/bh2k1t888.output"


class DecideTests(unittest.TestCase):
    def test_refuses_a_wait_on_a_guessed_size(self):
        cmd = (f'\nuntil [ -s {OUT} ] && [ "$(wc -c < {OUT})" -gt 1000 ]; do sleep 5; done\n'
               f'echo "complete"\nhead -1 {OUT}\n')
        kind, reason = hook.decide({"command": cmd})
        self.assertEqual(kind, "deny")
        self.assertIn("[exited with code N]", reason)
        self.assertNotIn("—", reason)

    def test_refuses_any_open_ended_loop_on_a_task_file(self):
        cmd = f"while ! grep -q 'exited with code' {OUT}; do sleep 5; done"
        self.assertEqual(hook.decide({"command": cmd})[0], "deny")

    def test_the_bounded_wait_it_suggests_passes_with_the_long_timeout(self):
        cmd = (f"for i in $(seq 110); do grep -qE '^\\[(exited with code [0-9]+|killed)\\]' {OUT} "
               "&& break; sleep 5; done; cat " + OUT)
        kind, updated = hook.decide({"command": cmd, "description": "wait"})
        self.assertEqual(kind, "timeout")
        self.assertEqual(updated, {"command": cmd, "description": "wait", "timeout": 600000})

    def test_qa_calls_get_the_ten_minute_timeout(self):
        cmd = 'curl -sS -G "$TH_DAEMON_URL/__qa/run" --data-urlencode "project=$TH_PROJECT_ID"'
        self.assertEqual(hook.decide({"command": cmd, "timeout": 120000})[1]["timeout"], 600000)
        self.assertEqual(hook.decide({"command": cmd})[1]["timeout"], 600000)
        self.assertIsNone(hook.decide({"command": cmd, "timeout": 600000}))
        self.assertIsNone(hook.decide({"command": cmd, "run_in_background": True}))

    def test_leaves_other_commands_alone(self):
        self.assertIsNone(hook.decide({"command": "until curl -s localhost:5747; do sleep 1; done"}))
        self.assertIsNone(hook.decide({"command": f"cat {OUT}"}))
        heredoc = (f"python3 - <<'EOF'\ndoc = 'until [ -s {OUT} ]; do sleep 5; done'\nEOF\n")
        self.assertIsNone(hook.decide({"command": heredoc}))


class ScriptTests(unittest.TestCase):
    def run_hook(self, payload):
        out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                             capture_output=True, text=True, timeout=10)
        return json.loads(out.stdout)

    def test_payload_round_trip(self):
        deny = self.run_hook({"tool_name": "Bash", "tool_input": {
            "command": f"until [ -s {OUT} ]; do sleep 5; done"}})["hookSpecificOutput"]
        self.assertEqual((deny["hookEventName"], deny["permissionDecision"]), ("PreToolUse", "deny"))
        bump = self.run_hook({"tool_name": "Bash", "tool_input": {
            "command": "curl -s $TH_DAEMON_URL/__qa/run?x=1"}})["hookSpecificOutput"]
        self.assertEqual(bump["permissionDecision"], "allow")
        self.assertEqual(bump["updatedInput"]["timeout"], 600000)
        self.assertEqual(self.run_hook({"tool_name": "Read", "tool_input": {}}), {})
        self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "ls"}}), {})


if __name__ == "__main__":
    unittest.main()

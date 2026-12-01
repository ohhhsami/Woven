"""run_plan: every runtime's step list folds into one `plan` snapshot event.

Run: python3 -m unittest discover -s editor/tests -p test_run_plan.py -v
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_plan
import runtime_drivers


def subjects(ev):
    return [(i["id"], i["subject"], i["status"]) for i in ev["items"]]


class ClaudeTasks(unittest.TestCase):
    def test_create_update_delete(self):
        plan = run_plan.new_state()
        a = run_plan.observe(plan, {"type": "tool_use", "id": "t1", "name": "TaskCreate",
                                    "input": {"subject": "Read code", "activeForm": "Reading code",
                                              "description": "Find the strip reducer"}}, "claude")
        self.assertEqual(subjects(a), [("1", "Read code", "pending")])
        self.assertEqual(a["items"][0]["description"], "Find the strip reducer")
        self.assertIsNone(run_plan.observe(plan, {"type": "tool_result", "toolUseId": "t1",
                                                  "content": "Task #1 created successfully"}, "claude"))
        run_plan.observe(plan, {"type": "tool_use", "id": "t2", "name": "TaskCreate", "input": {"subject": "Fix"}}, "claude")
        b = run_plan.observe(plan, {"type": "tool_use", "id": "t3", "name": "TaskUpdate",
                                    "input": {"taskId": "1", "status": "in_progress"}}, "claude")
        self.assertEqual(b["items"][0]["status"], "in_progress")
        self.assertEqual(b["items"][0]["activeForm"], "Reading code")
        c = run_plan.observe(plan, {"type": "tool_use", "id": "t4", "name": "TaskUpdate",
                                    "input": {"taskId": "2", "status": "deleted"}}, "claude")
        self.assertEqual([i["id"] for i in c["items"]], ["1"])

    def test_harness_number_wins(self):
        plan = run_plan.new_state()
        run_plan.observe(plan, {"type": "tool_use", "id": "t1", "name": "TaskCreate", "input": {"subject": "A"}}, "claude")
        ev = run_plan.observe(plan, {"type": "tool_result", "toolUseId": "t1", "content": "Task #7 created"}, "claude")
        self.assertEqual(ev["items"][0]["id"], "7")
        upd = run_plan.observe(plan, {"type": "tool_use", "id": "t2", "name": "TaskUpdate",
                                      "input": {"taskId": 7, "status": "completed"}}, "claude")
        self.assertEqual(upd["items"][0]["status"], "completed")

    def test_subagent_list_is_not_the_threads(self):
        plan = run_plan.new_state()
        ev = {"type": "tool_use", "id": "s", "name": "TodoWrite", "sidechain": True, "parentToolUseId": "p",
              "input": {"todos": [{"content": "x", "status": "pending"}]}}
        self.assertIsNone(run_plan.observe(plan, ev, "claude"))
        self.assertEqual(plan["items"], [])

    def test_unchanged_list_publishes_nothing(self):
        plan = run_plan.new_state()
        ev = {"type": "tool_use", "id": "a", "name": "TodoWrite",
              "input": {"todos": [{"content": "x", "activeForm": "Doing x", "status": "in_progress"}]}}
        self.assertIsNotNone(run_plan.observe(plan, ev, "claude"))
        self.assertIsNone(run_plan.observe(plan, dict(ev, id="b"), "claude"))


class OtherRuntimes(unittest.TestCase):
    def test_gemini_write_todos(self):
        plan = run_plan.new_state()
        ev = run_plan.observe(plan, {"type": "tool_use", "id": "g", "name": "TodoWrite", "input": {"todos": [
            {"description": "Plan", "status": "completed"}, {"description": "Build", "status": "cancelled"}]}}, "gemini")
        self.assertEqual(subjects(ev), [("1", "Plan", "completed"), ("2", "Build", "cancelled")])

    def test_opencode_tool_without_arguments_keeps_plan(self):
        plan = run_plan.new_state()
        run_plan.observe(plan, {"type": "tool_use", "id": "o1", "name": "todowrite",
                                "input": {"todos": [{"content": "A", "status": "in_progress", "id": "x"}]}}, "opencode")
        self.assertIsNone(run_plan.observe(plan, {"type": "tool_use", "id": "o2", "name": "todowrite", "input": {}}, "opencode"))
        self.assertEqual(plan["items"][0]["id"], "x")

    def test_codex_plan_update(self):
        items = run_plan.from_codex([{"step": "Look", "status": "completed"}, {"step": "Fix", "status": "inProgress"}])
        self.assertEqual([i["status"] for i in items], ["completed", "in_progress"])

    def test_native_plan_event_sets_state_and_numbering(self):
        plan = run_plan.new_state()
        ev = run_plan.event("codex", run_plan.from_codex([{"step": "a", "status": "pending"},
                                                          {"step": "b", "status": "pending"}]))
        self.assertIsNone(run_plan.observe(plan, ev, "codex"))
        self.assertEqual(len(plan["items"]), 2)
        self.assertEqual(plan["seq"], 2)


class Drivers(unittest.TestCase):
    def capture(self, driver):
        out = []
        driver.emit = out.append
        return out

    def test_codex_driver_emits_plan(self):
        d = runtime_drivers.CodexDriver.__new__(runtime_drivers.CodexDriver)
        d.session_id, d.children = "main", {}
        out = self.capture(d)
        d.notification("turn/plan/updated", {"threadId": "main", "turnId": "t", "explanation": "why",
                                             "plan": [{"step": "Read", "status": "inProgress"}]})
        self.assertEqual(out, [{"type": "plan", "runtime": "codex", "explanation": "why",
                                "items": [{"id": "1", "subject": "Read", "activeForm": "", "status": "in_progress"}]}])

    def test_opencode_driver_emits_plan(self):
        d = runtime_drivers.OpenCodeDriver.__new__(runtime_drivers.OpenCodeDriver)
        d.session_id, d.children = "ses", {}
        out = self.capture(d)
        d.notification({"type": "todo.updated", "properties": {"sessionID": "ses", "todos": [
            {"content": "Ship", "status": "pending", "priority": "high", "id": "1"}]}})
        self.assertEqual(out[0]["type"], "plan")
        self.assertEqual(out[0]["items"][0]["subject"], "Ship")
        d.notification({"type": "todo.updated", "properties": {"sessionID": "other", "todos": []}})
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main()

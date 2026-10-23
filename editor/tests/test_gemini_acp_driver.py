"""GeminiAcpDriver against a fake `gemini --acp` peer (fake_gemini_acp.py,
which mirrors the 0.64.0 agent: concurrent requests, a second prompt aborts
the first, session/cancel is a notification, session/load replays history).
No Gemini CLI or model calls."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime_drivers as drivers
import runtime_probe

FAKE = Path(__file__).resolve().parent / "fake_gemini_acp.py"


def wait_for(pred, timeout=5.0):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        value = pred()
        if value:
            return value
        time.sleep(.01)
    raise AssertionError("timed out waiting")


class Peer:
    """A fake gemini binary in a temp folder plus the driver's event log."""

    def __init__(self, test, session_id=None, env=None):
        self.dir = Path(tempfile.mkdtemp(prefix="woven-acp-"))
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.log = self.dir / "acp.log"
        self.release = self.dir / "release"
        self.bin = self.dir / "gemini"
        self.bin.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, FAKE))
        self.bin.chmod(0o755)
        full = {**os.environ, "FAKE_ACP_LOG": str(self.log), "FAKE_ACP_RELEASE": str(self.release), **(env or {})}
        self.driver = drivers.GeminiAcpDriver(str(self.bin), ["--approval-mode", "yolo"], str(self.dir), full, session_id)
        test.addCleanup(self.close)
        self.events = []
        threading.Thread(target=self._collect, daemon=True).start()

    def _collect(self):
        for raw in self.driver.stdout:
            self.events.append(json.loads(raw)["event"])

    def close(self):
        if self.driver.poll() is None:
            self.driver.kill()
            self.driver.wait(timeout=5)
        for pipe in (self.driver.proc.stdin, self.driver.proc.stdout, self.driver.proc.stderr):
            pipe.close()

    def frames(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines() if line.strip()]

    def prompts(self):
        return ["".join(p["text"] for p in f["params"]["prompt"]) for f in self.frames()
                if f.get("method") == "session/prompt"]

    def texts(self):
        return "".join(e["delta"] for e in self.events if e["type"] == "text_delta")

    def ends(self):
        return [e for e in self.events if e["type"] == "status" and e.get("label") in ("done", "error")]


class PromptAndUpdates(unittest.TestCase):
    def test_new_session_handshake_and_streamed_turn(self):
        peer = Peer(self)
        first = peer.events[0] if peer.events else wait_for(lambda: peer.events and peer.events[0])
        self.assertEqual(first["label"], "starting")
        self.assertEqual(first["sessionId"], "sess-new-1")
        self.assertEqual(first["runtimeMode"], "acp")
        self.assertEqual(first["model"], "gemini-fake-pro")
        self.assertEqual(first["runtimeVersion"], "0.64.0-fake")
        self.assertEqual(first["capabilities"], {"steerable": True, "resume": True})
        peer.driver.start("hello world")
        wait_for(peer.ends)
        kinds = [e["type"] for e in peer.events]
        self.assertEqual(kinds, ["status", "status", "thinking_delta", "text_delta", "text_delta", "usage", "usage", "status"])
        self.assertEqual(peer.events[1]["label"], "starting")
        self.assertEqual(peer.events[2]["delta"], "**Plan**\nsay hi")
        self.assertEqual(peer.texts(), "Hi there")
        self.assertEqual(peer.events[5]["usage"], {"input_tokens": 1500, "context_window": 1048576})
        self.assertEqual(peer.events[6]["usage"]["gemini"]["inputTokens"], 120)
        self.assertEqual(peer.ends(), [peer.events[-1]])
        self.assertEqual(peer.events[-1]["label"], "done")
        frames = peer.frames()
        self.assertEqual(frames[0]["argv"], ["--acp", "--approval-mode", "yolo"])
        init = next(f for f in frames if f.get("method") == "initialize")
        self.assertEqual(init["jsonrpc"], "2.0")
        self.assertEqual(init["params"]["protocolVersion"], 1)
        self.assertEqual(init["params"]["clientCapabilities"]["fs"], {"readTextFile": False, "writeTextFile": False})
        new = next(f for f in frames if f.get("method") == "session/new")
        self.assertEqual(new["params"], {"cwd": str(peer.dir), "mcpServers": []})
        self.assertFalse(any(f.get("method") == "authenticate" for f in frames))   # would write ~/.gemini

    def test_tool_calls_use_claude_names_and_locations(self):
        peer = Peer(self)
        peer.driver.send_user("tool please")
        wait_for(peer.ends)
        use = next(e for e in peer.events if e["type"] == "tool_use")
        self.assertEqual(use["id"], "write_file__abc")
        self.assertEqual(use["name"], "Write")
        self.assertEqual(use["input"]["file_path"], "/proj/a.html")
        result = next(e for e in peer.events if e["type"] == "tool_result")
        self.assertEqual(result, {"type": "tool_result", "toolUseId": "write_file__abc", "isError": False,
                                  "content": "add /proj/a.html"})
        self.assertEqual(peer.texts(), "Writing.Done.")

    def test_rpc_error_ends_the_turn_as_an_error(self):
        peer = Peer(self)
        peer.driver.send_user("fail now")
        end = wait_for(peer.ends)[0]
        self.assertEqual(end["label"], "error")
        self.assertTrue(end["isError"])
        self.assertIn("Rate limit", end["result"])
        self.assertTrue(any(e["type"] == "error" and "Rate limit" in e["message"] for e in peer.events))
        peer.driver.send_user("hello again")                       # the session survives a failed turn
        wait_for(lambda: len(peer.ends()) == 2)
        self.assertEqual(peer.ends()[1]["label"], "done")


class Cancel(unittest.TestCase):
    def test_stop_cancels_the_turn_and_keeps_the_session(self):
        peer = Peer(self)
        peer.driver.send_user("slow task")
        wait_for(lambda: "thinking about it" in peer.texts())
        peer.driver.interrupt()
        end = wait_for(peer.ends)[0]
        self.assertEqual((end["label"], end["stopReason"]), ("error", "cancelled"))
        cancel = next(f for f in peer.frames() if f.get("method") == "session/cancel")
        self.assertNotIn("id", cancel)                               # a notification, not a request
        self.assertEqual(cancel["params"], {"sessionId": "sess-new-1"})
        self.assertIsNone(peer.driver.poll())
        peer.driver.send_user("hello")
        wait_for(lambda: len(peer.ends()) == 2)
        self.assertEqual(peer.ends()[1]["label"], "done")
        self.assertEqual(len([e for e in peer.events if e.get("label") == "starting" and e.get("turnId")]), 2)

    def test_stop_when_idle_sends_nothing(self):
        peer = Peer(self)
        wait_for(lambda: peer.events)
        peer.driver.interrupt()
        time.sleep(.1)
        self.assertFalse(any(f.get("method") == "session/cancel" for f in peer.frames()))


class Steer(unittest.TestCase):
    """ACP has no steer verb and nothing can enter a running prompt: a second
    session/prompt aborts it, and an abort mid model call rolls the prompt out
    of Gemini's history. A steer waits for the running prompt to end and is
    the next prompt of the same turn."""

    def test_steer_is_held_through_model_output_until_the_prompt_ends(self):
        peer = Peer(self)
        peer.driver.send_user("talk a while")
        wait_for(lambda: "talking" in peer.texts())
        peer.driver.send_user("change of plan")
        time.sleep(.3)
        self.assertEqual(peer.prompts(), ["talk a while"])           # never a redirect
        peer.release.touch()
        wait_for(lambda: "echo: change of plan" in peer.texts())
        self.assertEqual(peer.prompts(), ["talk a while", "change of plan"])
        self.assertEqual(peer.texts(), "talking done talkingecho: change of plan")
        # One turn, one end; the first prompt finished, it was not aborted.
        wait_for(peer.ends)
        time.sleep(.2)
        self.assertEqual([e["label"] for e in peer.ends()], ["done"])
        self.assertEqual(len([e for e in peer.events if e.get("label") == "starting" and e.get("turnId")]), 1)
        peer.driver.send_user("history")
        wait_for(lambda: len(peer.ends()) == 2)
        self.assertIn("history: talk a while | change of plan", peer.texts())

    def test_steers_held_through_a_tool_go_out_together(self):
        peer = Peer(self)
        peer.driver.send_user("toolthenend")
        wait_for(lambda: any(e["type"] == "tool_use" for e in peer.events))
        self.assertEqual(next(e for e in peer.events if e["type"] == "tool_use")["name"], "Bash")
        peer.driver.send_user("then lint")
        peer.driver.send_user("and format")
        time.sleep(.2)
        self.assertEqual(peer.prompts(), ["toolthenend"])            # held while the tool runs
        peer.release.touch()
        wait_for(peer.ends)
        self.assertEqual(peer.prompts(), ["toolthenend", "then lint\n\nand format"])
        tool_result = next(i for i, e in enumerate(peer.events) if e["type"] == "tool_result")
        steered = next(i for i, e in enumerate(peer.events) if e.get("delta") == "echo: then lint\n\nand format")
        self.assertLess(tool_result, steered)
        time.sleep(.2)
        self.assertEqual([e["label"] for e in peer.ends()], ["done"])

    def test_stop_drops_a_held_steer_visibly(self):
        peer = Peer(self)
        peer.driver.send_user("work on tests")
        wait_for(lambda: any(e["type"] == "tool_use" for e in peer.events))
        peer.driver.send_user("never mind")
        peer.driver.interrupt()
        wait_for(peer.ends)
        self.assertEqual(peer.prompts(), ["work on tests"])
        dropped = next(e for e in peer.events if e.get("label") == "steer dropped by stop")
        self.assertEqual(dropped["detail"], "never mind")

    @staticmethod
    def bare():
        driver = drivers.GeminiAcpDriver.__new__(drivers.GeminiAcpDriver)
        drivers.ProcessDriver.__init__(driver)
        driver.state_lock, driver.write_lock = threading.Lock(), threading.Lock()
        driver.ids = iter(range(1, 100))
        driver.session_id, driver.replaying, driver.last_update, driver.current = "s", False, 0, None
        driver.prompts, driver.texts, driver.pending, driver.open_tools, driver.seen_tools = set(), {}, [], {}, set()
        driver.halted, driver.stopped, driver.reverted = False, None, None
        driver.emit, driver._write = Mock(), Mock()
        return driver

    def test_stop_between_turn_end_and_held_steer_sends_nothing(self):
        driver = self.bare()
        driver.send_user("first")
        driver.send_user("held")
        with patch.object(drivers.threading, "Thread") as thread:     # catch the follow-up send
            driver._prompt_done(1, {"result": {"stopReason": "end_turn"}})
        follow = thread.call_args.kwargs
        driver.interrupt()
        follow["target"](*follow["args"])
        self.assertEqual(driver._write.call_count, 1)                  # only the first prompt, no cancel
        labels = [c.args[0].get("label") for c in driver.emit.call_args_list]
        self.assertIn("steer dropped by stop", labels)
        self.assertEqual(driver.emit.call_args.args[0]["stopReason"], "cancelled")
        self.assertIsNone(driver.current)

    def test_model_output_and_tool_results_never_release_a_steer(self):
        driver = self.bare()
        driver.send_user("first")
        driver.send_user("steer")
        for update in ({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "ok"}},
                       {"sessionUpdate": "tool_call", "toolCallId": "glob__1", "status": "in_progress"},
                       {"sessionUpdate": "tool_call_update", "toolCallId": "glob__1", "status": "completed"},
                       {"sessionUpdate": "usage_update", "used": 10, "size": 100}):
            driver.notification({"sessionId": "s", "update": update})
        time.sleep(.1)
        self.assertEqual(driver._write.call_count, 1)
        self.assertEqual(driver.pending, ["steer"])


class StopRestates(unittest.TestCase):
    """Gemini drops a prompt stopped mid model call from its history; the
    next prompt restates it. Stopped during a tool, the prompt stays."""

    def test_stop_mid_model_call_restates_the_dropped_prompt(self):
        peer = Peer(self)
        peer.driver.send_user("slow task")
        wait_for(lambda: "thinking about it" in peer.texts())
        peer.driver.interrupt()
        wait_for(peer.ends)
        peer.driver.send_user("do it faster")
        wait_for(lambda: len(peer.ends()) == 2)
        restated = drivers.GeminiAcpDriver._restate("slow task") + "do it faster"
        self.assertEqual(peer.prompts(), ["slow task", restated])
        peer.driver.send_user("history")                              # restated once, then gone
        wait_for(lambda: len(peer.ends()) == 3)
        self.assertEqual(peer.prompts()[2], "history")
        self.assertIn("history: " + restated, peer.texts())

    def test_stop_during_a_tool_keeps_the_prompt(self):
        peer = Peer(self)
        peer.driver.send_user("work on tests")
        wait_for(lambda: any(e["type"] == "tool_use" for e in peer.events))
        peer.driver.interrupt()
        wait_for(peer.ends)
        peer.driver.send_user("history")
        wait_for(lambda: len(peer.ends()) == 2)
        self.assertEqual(peer.prompts(), ["work on tests", "history"])
        self.assertIn("history: work on tests", peer.texts())

    def test_a_prompt_that_ended_before_the_cancel_landed_is_not_restated(self):
        driver = Steer.bare()
        driver.send_user("first")
        driver.interrupt()
        driver._prompt_done(1, {"result": {"stopReason": "end_turn"}})
        driver.send_user("next")
        self.assertEqual(driver._write.call_args.args[0]["params"]["prompt"], [{"type": "text", "text": "next"}])


class Permission(unittest.TestCase):
    def answered(self, peer):
        return next(f for f in peer.frames() if "result" in f and "outcome" in (f["result"] or {}))["result"]["outcome"]

    def test_auto_approves_this_call_once(self):
        peer = Peer(self)
        peer.driver.send_user("permission")
        wait_for(peer.ends)
        self.assertEqual(self.answered(peer), {"outcome": "selected", "optionId": "proceed_once"})
        result = next(e for e in peer.events if e["type"] == "tool_result")
        self.assertEqual((result["isError"], result["content"]), (False, "chose proceed_once"))
        self.assertEqual(next(e for e in peer.events if e["type"] == "tool_use")["name"], "Edit")

    def test_never_picks_an_option_that_saves_to_the_users_policy(self):
        options = [{"optionId": "proceed_always_and_save", "kind": "allow_always"},
                   {"optionId": "proceed_always", "kind": "allow_always"},
                   {"optionId": "cancel", "kind": "reject_once"}]
        peer = Peer(self, env={"FAKE_ACP_OPTIONS": json.dumps(options)})
        peer.driver.send_user("permission")
        wait_for(peer.ends)
        self.assertEqual(self.answered(peer), {"outcome": "selected", "optionId": "proceed_always"})

    def test_no_allow_option_is_declined_visibly(self):
        peer = Peer(self, env={"FAKE_ACP_OPTIONS": json.dumps([{"optionId": "cancel", "kind": "reject_once"}])})
        peer.driver.send_user("permission")
        wait_for(peer.ends)
        self.assertEqual(self.answered(peer), {"outcome": "cancelled"})
        self.assertTrue(any(e.get("label") == "permission declined" for e in peer.events))
        self.assertTrue(next(e for e in peer.events if e["type"] == "tool_result")["isError"])


class Resume(unittest.TestCase):
    def test_session_load_drops_the_history_replay(self):
        with patch.object(drivers.GeminiAcpDriver, "REPLAY_QUIET", .2):
            peer = Peer(self, session_id="sess-old-12345678")
        load = next(f for f in peer.frames() if f.get("method") == "session/load")
        self.assertEqual(load["params"]["sessionId"], "sess-old-12345678")
        self.assertEqual(peer.events[0]["sessionId"], "sess-old-12345678")
        peer.driver.start("hello")
        wait_for(peer.ends)
        self.assertEqual(peer.texts(), "Hi there")                   # no "old answer"
        self.assertFalse(any(e["type"] in ("tool_use", "tool_result") for e in peer.events))
        self.assertFalse(any(f.get("method") == "session/new" for f in peer.frames()))


class Probe(unittest.TestCase):
    def test_probe_handshake_reads_the_agent_version(self):
        folder = Path(tempfile.mkdtemp(prefix="woven-acp-"))
        self.addCleanup(shutil.rmtree, folder, True)
        binary = folder / "gemini"
        binary.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, FAKE))
        binary.chmod(0o755)
        self.assertEqual(runtime_probe.gemini_acp(str(binary)), "0.64.0-fake")


if __name__ == "__main__":
    unittest.main()

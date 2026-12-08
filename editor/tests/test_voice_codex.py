"""Ramble's ChatGPT plan voice (voice_codex.py) against a fake `codex
app-server`: the call starts only on a ChatGPT sign-in, on realtime v3 over
WebRTC with Ramble's tools on an ephemeral thread; a Codex tool call reaches
the page as an event and the page's result (with an image) goes back to
Codex; a session whose page stops polling is stopped."""
import json
import os
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import voice_codex

# A stand-in for `codex app-server`: answers the requests Ramble's voice
# makes, logs every frame it gets, and fires one tool call after the call
# opens. FAKE_ACCOUNT picks the sign-in it reports.
FAKE = r'''#!/usr/bin/env python3
import json, os, sys, threading, time
log = open(os.environ["FAKE_LOG"], "a")
def out(o):
    sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
for line in sys.stdin:
    f = json.loads(line)
    log.write(json.dumps(f) + "\n"); log.flush()
    m = f.get("method")
    if "id" not in f or m is None:
        continue
    if m == "initialize":
        out({"id": f["id"], "result": {"userAgent": "fake"}})
    elif m == "account/read":
        kind = os.environ.get("FAKE_ACCOUNT", "chatgpt")
        out({"id": f["id"], "result": {"account": {"type": kind} if kind else None}})
    elif m == "model/list":
        out({"id": f["id"], "result": {"data": [{"id": "m-big"}, {"id": "m-default", "isDefault": True}]}})
    elif m == "thread/start":
        out({"id": f["id"], "result": {"thread": {"id": "t1"}}})
    elif m == "thread/realtime/start":
        out({"id": f["id"], "result": {}})
        out({"method": "thread/realtime/started", "params": {"threadId": "t1", "version": "v3"}})
        out({"method": "thread/realtime/sdp", "params": {"threadId": "t1", "sdp": "v=0\r\nanswer"}})
        def call():
            time.sleep(0.3)
            out({"method": "turn/started", "params": {"threadId": "t1"}})
            out({"id": "srv-1", "method": "item/tool/call", "params": {"threadId": "t1", "callId": "c1",
                 "tool": "add_note", "arguments": {"text": "hello"}}})
        threading.Thread(target=call, daemon=True).start()
    else:
        out({"id": f["id"], "result": {}})
'''

OFFER = "v=0\r\no=- 1 1 IN IP4 0.0.0.0\r\n"
TOOLS = [{"name": "add_note", "description": "Add a note",
          "parameters": {"type": "object", "properties": {"text": {"type": "string"}}}}]


class VoiceCodex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "codex")
        with open(self.bin, "w") as f:
            f.write(FAKE)
        os.chmod(self.bin, os.stat(self.bin).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp.name, "frames.log")
        self.env = dict(os.environ, FAKE_LOG=self.log)

    def tearDown(self):
        voice_codex.stop_all()
        self.tmp.cleanup()

    def frames(self, method):
        with open(self.log) as f:
            return [json.loads(l) for l in f if json.loads(l).get("method") == method]

    def start(self, **body):
        body = dict({"sdp": OFFER, "instructions": "board rules", "voicePrompt": "voice rules", "tools": TOOLS}, **body)
        return voice_codex.start_session(body, self.bin, self.env)

    def test_call_opens_on_v3_webrtc_with_the_tools_on_an_ephemeral_thread(self):
        out = self.start()
        self.assertEqual((out["sdp"], out["model"]), ("v=0\r\nanswer", "m-default"))
        init = self.frames("initialize")[0]["params"]
        self.assertTrue(init["capabilities"]["experimentalApi"])
        th = self.frames("thread/start")[0]["params"]
        self.assertTrue(th["ephemeral"])
        self.assertEqual(th["environments"], [])
        self.assertEqual(th["baseInstructions"], "board rules")
        self.assertEqual(th["dynamicTools"], [{"type": "function", "name": "add_note", "description": "Add a note",
                                               "inputSchema": TOOLS[0]["parameters"]}])
        rt = self.frames("thread/realtime/start")[0]["params"]
        self.assertEqual((rt["version"], rt["transport"], rt["prompt"], rt["includeStartupContext"]),
                         ("v3", {"type": "webrtc", "sdp": OFFER}, "voice rules", False))

    def test_tool_call_reaches_the_page_and_the_result_goes_back(self):
        sid = self.start()["id"]
        sess = voice_codex.get(sid)
        got = []
        deadline = time.time() + 5
        since = 0
        while time.time() < deadline and not any(e["type"] == "tool" for e in got):
            r = sess.poll(since, wait=1)
            got += r["events"]
            since = r["next"]
        tool = [e for e in got if e["type"] == "tool"][0]
        self.assertEqual((tool["callId"], tool["name"], tool["args"]), ("c1", "add_note", {"text": "hello"}))
        self.assertTrue(any(e["type"] == "working" and e["on"] for e in got))
        png = "data:image/png;base64,AAAA"
        self.assertTrue(sess.tool_result("c1", {"ok": True, "id": "n1", "image": png}))
        self.assertFalse(sess.tool_result("c1", {"ok": True}))   # answered once only
        time.sleep(0.3)
        with open(self.log) as f:
            reply = [json.loads(l) for l in f if json.loads(l).get("id") == "srv-1"][0]["result"]
        self.assertTrue(reply["success"])
        self.assertEqual(json.loads(reply["contentItems"][0]["text"]), {"ok": True, "id": "n1"})
        self.assertEqual(reply["contentItems"][-1], {"type": "inputImage", "imageUrl": png})

    def test_signed_out_or_api_key_codex_is_refused_with_a_reason(self):
        for kind, words in (("", "not signed in"), ("apiKey", "API key")):
            self.env["FAKE_ACCOUNT"] = kind
            with self.assertRaises(voice_codex.VoiceError) as cm:
                self.start()
            self.assertIn(words, str(cm.exception))
            self.assertTrue(cm.exception.needs_login)
        self.assertEqual(voice_codex._sessions, {})

    def test_bad_offer_and_missing_codex_are_refused(self):
        with self.assertRaises(voice_codex.VoiceError):
            self.start(sdp="hello")
        with self.assertRaises(voice_codex.VoiceError) as cm:
            voice_codex.start_session({"sdp": OFFER}, None, self.env)
        self.assertIn("not installed", str(cm.exception))

    def test_a_session_whose_page_stopped_polling_is_stopped(self):
        old = voice_codex.POLL_IDLE_S
        voice_codex.POLL_IDLE_S = 0.5
        try:
            sid = self.start()["id"]
            proc = voice_codex.get(sid).proc
            deadline = time.time() + 15
            while time.time() < deadline and voice_codex.get(sid):
                time.sleep(0.5)
            self.assertIsNone(voice_codex.get(sid))
            proc.wait(timeout=5)
            self.assertIsNotNone(proc.returncode)
        finally:
            voice_codex.POLL_IDLE_S = old


if __name__ == "__main__":
    unittest.main()

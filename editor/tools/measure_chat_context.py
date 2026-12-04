"""Compare saved synthetic exchanges with a git revision using tool-free Claude calls."""
import argparse
import base64
import struct
import zlib
import json
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import context_policy
import serve
import side_chat


def baseline(ref, name):
    source = subprocess.check_output(["git", "show", ref + ":editor/" + name + ".py"], cwd=EDITOR)
    module = types.ModuleType(name)
    exec(compile(source, name, "exec"), module.__dict__)
    return module


def samples():
    def agent(kind, **fields):
        return {"type": "agent", "data": dict(type=kind, **fields)}

    def user(words):
        return {"type": "user_message", "data": {"text": words}}

    prose = [user("Discuss names for the exhibit."), agent("text_delta", delta="We chose Juniper.")]
    build = [user("Check the build."), agent("tool_result", content="ok\n"*1800 +
             "ValidationError: Juniper\n" + "ok\n"*1800, isError=True)]
    visual = [user("Compare two screenshot revisions."), agent("tool_result",
              content="Revision 17 is attached.\n" + "Layout measurement passed.\n"*600)]
    side = prose + [x for i in range(16) for x in
                    [user("Check section %s." % i), agent("text_delta", delta="Spacing is unchanged. "*70)]]
    return {"discussion": (prose, "Which name did we choose?"),
            "build": (build, "What value followed ValidationError?"),
            "visual": (visual, "What color is the square in revision 17?"),
            "side": (side, "Which exhibit name did we choose earlier?")}


def purple_png():
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    header = struct.pack(">IIBBBBB", 120, 120, 8, 2, 0, 0, 0)
    pixels = (b"\0" + bytes((128, 0, 128)) * 120) * 120
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


def measure(system, prompt, directory, model, visual=False):
    start = time.monotonic()
    command = ["claude", "-p", "--model", model, "--output-format", "json", "--tools", "",
               "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
               "--no-session-persistence", "--system-prompt", system]
    if visual:
        command[command.index("--output-format") + 1] = "stream-json"
        command += ["--verbose", "--input-format", "stream-json"]
        image = base64.b64encode(purple_png()).decode("ascii")
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": image}},
                   {"type": "text", "text": prompt}]
        prompt = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    result = subprocess.run(command, input=prompt, capture_output=True, text=True, cwd=directory, timeout=90)
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1]) if result.stdout.strip() else {}
    except ValueError:
        data = {}
    usage = data.get("usage") or {}
    answer = str(data.get("result") or "").strip(" .!\n*").casefold()
    ok = not result.returncode and not data.get("is_error") and answer in ({"purple", "violet"} if visual else {"juniper"})
    return {"completed": ok, "fresh": usage.get("input_tokens"), "cached": usage.get("cache_read_input_tokens"),
            "cacheWrite": usage.get("cache_creation_input_tokens"), "output": usage.get("output_tokens"),
            "calls": data.get("num_turns"), "summaryCalls": 0, "helperCalls": 0, "keepAlives": 0,
            "seconds": round(time.monotonic()-start, 2), "promptChars": len(system)+len(prompt),
            **({"error": str(data.get("result") or result.stderr)[:180]} if not ok else {})}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--model", default="haiku")
    args = parser.parse_args()
    old = baseline(args.baseline, "context_policy")
    old_side = baseline(args.baseline, "side_chat")
    old_side.context_policy = old
    with tempfile.TemporaryDirectory() as tmp:
        for task, (events, question) in samples().items():
            for name, policy, side in [("baseline", old, old_side), ("candidate", context_policy, side_chat)]:
                system = serve.QUESTION_FORM_SYSTEM_PROMPT
                if task == "side":
                    system, prompt = side.SYSTEM, side.prompt(events, question)
                else:
                    if name == "candidate":
                        system = serve._compact_chat_protocol(system)
                    prompt = policy.transcript(events) + "\n\n" + question
                result = measure(system, prompt+" Answer in one word.", tmp, args.model, visual=task == "visual")
                print(json.dumps(dict(task=task, version=name, **result)), flush=True)

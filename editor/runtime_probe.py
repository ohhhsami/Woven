"""Check installed CLI contracts without sending model prompts.

Usage: python3 editor/runtime_probe.py [--opencode-server] [--gemini-acp]
The optional HTTP check starts a private loopback server and reads its schema;
it creates no sessions and stops the server before returning. The optional ACP
check starts `gemini --acp` in a temp folder and sends only `initialize`.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
import uuid


def command(args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError("CLI command failed: " + " ".join(args[:3]))
    return result.stdout + result.stderr


def require(haystack, needles, label):
    missing = [key for key in needles if key not in haystack]
    if missing:
        raise RuntimeError(label + " missing: " + ", ".join(missing))


def codex_schema(binary):
    with tempfile.TemporaryDirectory(prefix="woven-protocol-") as folder:
        command([binary, "app-server", "generate-json-schema", "--out", folder])
        root = Path(folder)
        for filename, fields in {
            "ThreadStartParams": ["cwd", "model", "sandbox", "approvalPolicy"],
            "ThreadResumeParams": ["threadId", "model"],
            "TurnStartParams": ["threadId", "input", "model"],
            "TurnSteerParams": ["threadId", "input", "expectedTurnId"],
            "TurnInterruptParams": ["threadId", "turnId"],
            "ModelListParams": ["cursor", "limit"],
        }.items():
            path = root / "v2" / (filename + ".json")
            require(json.loads(path.read_text())["properties"], fields, filename)
        require((root / "ClientRequest.json").read_text(),
            ['"' + method + '"' for method in ("initialize", "thread/start", "thread/resume", "thread/read", "turn/start", "turn/steer", "turn/interrupt", "model/list")], "Codex methods")
        require((root / "ServerNotification.json").read_text(),
            ['"' + method + '"' for method in ("turn/started", "turn/completed", "item/started", "item/completed", "item/agentMessage/delta", "thread/tokenUsage/updated")], "Codex notifications")


def opencode_schema(binary):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = uuid.uuid4().hex
    env = {**os.environ, "OPENCODE_SERVER_USERNAME": "woven-probe", "OPENCODE_SERVER_PASSWORD": password}
    auth = "Basic " + base64.b64encode(("woven-probe:" + password).encode()).decode()
    def get(path):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers={"Authorization": auth})
        with urllib.request.urlopen(req, timeout=2) as response:
            return json.load(response)
    with tempfile.TemporaryDirectory(prefix="woven-probe-") as folder:
        proc = subprocess.Popen([binary, "serve", "--hostname", "127.0.0.1", "--port", str(port)],
            cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            until = time.monotonic() + 15
            while True:
                try:
                    get("/global/health")
                    break
                except Exception:
                    if proc.poll() is not None or time.monotonic() > until:
                        raise RuntimeError("OpenCode health check failed")
                    time.sleep(.1)
            paths = get("/doc").get("paths", {})
            for path, method in {"/event": "get", "/session": "post",
                "/session/{sessionID}/prompt_async": "post", "/session/{sessionID}/abort": "post",
                "/permission/{requestID}/reply": "post"}.items():
                require(paths, [path], "OpenCode routes")
                require(paths[path], [method], path)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=5)


def gemini_acp(binary):
    """ACP handshake the GeminiAcpDriver relies on: protocol version 1 and
    session/load. initialize only, so no session, auth or model call."""
    env = {**os.environ, "GEMINI_CLI_NO_RELAUNCH": "true", "GEMINI_CLI_TRUST_WORKSPACE": "true"}
    with tempfile.TemporaryDirectory(prefix="woven-probe-") as folder:
        proc = subprocess.Popen([binary, "--acp"], cwd=folder, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        lines = queue.Queue()
        threading.Thread(target=lambda: [lines.put(line) for line in proc.stdout], daemon=True).start()
        try:
            proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": 1, "clientInfo": {"name": "woven-probe", "version": "1"},
                "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}}})
                + "\n").encode())
            proc.stdin.flush()
            until = time.monotonic() + 30
            while True:
                try:
                    frame = json.loads(lines.get(timeout=max(.1, until - time.monotonic())))
                except queue.Empty:
                    raise RuntimeError("Gemini ACP initialize timed out")
                except ValueError:
                    continue
                if frame.get("id") == 1:
                    break
            if "error" in frame:
                raise RuntimeError("Gemini ACP initialize failed: " + str(frame["error"])[:300])
            result = frame.get("result") or {}
            if result.get("protocolVersion") != 1:
                raise RuntimeError("Gemini ACP protocol version %r, driver speaks 1" % result.get("protocolVersion"))
            if not (result.get("agentCapabilities") or {}).get("loadSession"):
                raise RuntimeError("Gemini ACP missing session/load")
            return (result.get("agentInfo") or {}).get("version")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=5)
            proc.stdin.close()
            proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode-server", action="store_true")
    parser.add_argument("--gemini-acp", action="store_true")
    args = parser.parse_args()
    results = []
    for runtime in ("claude", "codex", "opencode", "gemini"):
        binary = os.environ.get(runtime.upper() + "_BIN") or shutil.which(runtime)
        row = {"runtime": runtime, "status": "not-installed"}
        if binary:
            try:
                row["version"] = command([binary, "--version"]).strip()
                if runtime == "codex":
                    codex_schema(binary)
                    row["checked"] = "app-server schema and CLI text-isolation flags"
                    require(command([binary, "exec", "--help"]), ["--ephemeral", "--ignore-user-config"], "Codex text isolation")
                elif runtime == "claude":
                    require(command([binary, "--help"]), ["--input-format", "--output-format", "--strict-mcp-config", "--setting-sources", "--system-prompt"], "Claude flags")
                    row["checked"] = "stream-json and text-isolation CLI flags"
                elif runtime == "gemini":
                    # Headless surface Woven drives: --prompt=, stream-json,
                    # yolo approval, real resume by session id, extra workspace
                    # dirs, the text-helper MCP lockout, and the ACP preview.
                    require(command([binary, "--help"]), ["--prompt", "--output-format", "--approval-mode", "--resume",
                                                          "--include-directories", "--allowed-mcp-server-names", "--model",
                                                          "--acp"],
                            "Gemini CLI flags")
                    row["checked"] = "headless stream-json and --acp CLI flags"
                    if args.gemini_acp:
                        gemini_acp(binary)
                        row["checked"] += " and ACP initialize"
                    else:
                        row["checked"] += " (ACP handshake not requested)"
                else:
                    require(command([binary, "run", "--help"]), ["--pure", "--format", "--agent", "--model"], "OpenCode flags")
                    if args.opencode_server:
                        opencode_schema(binary)
                    row["checked"] = "CLI flags" + (" and HTTP schema" if args.opencode_server else " (HTTP schema not requested)")
                row["status"] = "pass"
            except Exception as error:
                row.update(status="fail", error=str(error)[:400])
        results.append(row)
    print(json.dumps({"checks": results, "modelPromptsSent": 0}, indent=2))
    return 1 if any(row["status"] == "fail" for row in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())

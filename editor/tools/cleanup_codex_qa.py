"""Remove completed legacy Codex QA chats for one Woven project."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_jobs
import runtime_drivers
import serve


@dataclass
class LegacyCheck:
    parent: str
    session: str = ""
    output: str = ""
    finished: bool = False
    status: str = ""
    received: bool = False
    continued: bool = False


def project_rows(paths):
    for path, _ in paths:
        with open(path, "rb") as source:
            for line in source:
                try:
                    row = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(row, dict):
                    yield row


def planner_receipts(content):
    """Read complete planner-done packets or result-poll replies captured by the parent."""
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                yield from planner_receipts(part.get("text"))
        return
    if not isinstance(content, str) or "runId" not in content:
        return
    if content.startswith('"'):
        try:
            content = json.loads(content)  # app-server wraps command output as a JSON string
        except ValueError:
            return
    for line in content.splitlines():
        raw = line.strip().removeprefix("data:").lstrip()
        if not raw.startswith("{"):
            continue
        try:
            packet = json.loads(raw)
        except ValueError:
            continue
        if isinstance(packet.get("runId"), str) and "output" in packet and ("exitCode" in packet or packet.get("done") is True):
            yield packet


def candidates(project):
    """Join the dispatch, native ID, finish and parent receipt in two streaming passes."""
    paths = serve._chat_jsonl_candidate_files(str(project))
    checks = {}
    for row in project_rows(paths):
        rid = row.get("runId")
        data = row.get("data")
        data = data if isinstance(data, dict) else {}
        kind = row.get("type")
        if kind == "status" and data.get("label") == "planner-dispatched":
            planner = data.get("type")
            if (row.get("agentId") == "codex" and row.get("kind") == f"planner:{planner}"
                    and data.get("parentRunId") and not data.get("temporaryQa")
                    and (data.get("qaCheck") or run_jobs.qa_check(planner))):
                checks[rid] = LegacyCheck(data["parentRunId"])
        check = checks.get(rid)
        if not check:
            continue
        if kind in ("user_message", "tool_answer") or data.get("label") == "resumed":
            check.continued = True
        if (data.get("label") in ("starting", "codex-session") and data.get("sessionId")
                and not data.get("sidechain") and not data.get("parentToolUseId")):
            sid = data["sessionId"]
            try:
                valid = str(uuid.UUID(sid)) == sid
            except (TypeError, ValueError, AttributeError):
                valid = False
            if not valid or (check.session and check.session != sid):
                check.continued = True
            check.session = sid
        if kind == "__finish":
            check.finished = True
        if kind == "planner_output" and data.get("runId") == rid:
            check.output = data.get("output") or ""

    parents = {}
    for rid, check in checks.items():
        if check.finished and check.session and not check.continued:
            parents.setdefault(check.parent, {})[rid] = check
    if not parents:
        return
    for row in project_rows(paths):
        children = parents.get(row.get("runId"))
        data = row.get("data")
        if not children or row.get("type") != "agent" or not isinstance(data, dict):
            continue
        if data.get("type") == "job" and data.get("source") == "bridge":
            check = children.get(data.get("childRunId"))
            if check:
                check.status = data.get("status")
                if check.output and data.get("result") == check.output:
                    check.received = True
        elif data.get("type") == "tool_result":
            for receipt in planner_receipts(data.get("content")):
                check = children.get(receipt["runId"])
                if check and check.output and receipt["output"] == check.output:
                    check.received = True
    for children in parents.values():
        for rid, check in children.items():
            if check.status in run_jobs.TERMINAL and (check.status != "completed" or check.received):
                yield rid, check.session


def disposable(thread, sid, project):
    """Only a completed, single-turn Woven worker can be removed by ID."""
    if thread.get("id") != sid or Path(thread.get("cwd") or "/").resolve() != project:
        return False
    if (thread.get("status") or {}).get("type") not in ("notLoaded", "idle"):
        return False
    turns = thread.get("turns") or []
    if len(turns) != 1 or turns[0].get("status") not in ("completed", "failed", "interrupted"):
        return False
    items = turns[0].get("items") or []
    # Deleting a Codex thread also deletes its spawned descendants.
    if any(item.get("type") == "collabAgentToolCall" for item in items):
        return False
    messages = [item for item in items if item.get("type") == "userMessage"]
    if len(messages) != 1:
        return False
    return any(part.get("type") == "text" and part.get("text", "").startswith("===== PLANNER SPEC =====")
               for part in messages[0].get("content", []))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--delete", action="store_true", help="delete the verified threads")
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    matches = list(candidates(project))
    if not matches:
        print("No completed legacy QA chats matched this project's records.")
        return 0
    binary = serve.detect_agent_bin("codex")
    if not binary:
        parser.error("Codex CLI is required to verify saved threads")
    driver = runtime_drivers.CodexDriver(binary, [], str(project), dict(os.environ), discovery=True)
    errors = 0
    try:
        for run_id, sid in matches:
            try:
                try:
                    thread = driver.request("thread/read", {"threadId": sid, "includeTurns": True})["thread"]
                except RuntimeError as error:
                    if any(f"{reason}: {sid}" in str(error) for reason in ("thread not loaded", "thread not found")):
                        continue  # a previous cleanup can already have removed it
                    raise
                if not disposable(thread, sid, project):
                    print(f"Kept {sid} (run {run_id}): the saved thread is not a completed, single-turn QA worker.")
                    continue
                if args.delete:
                    driver.request("thread/delete", {"threadId": sid})
                print(f"{'Deleted' if args.delete else 'Matched'} {sid} (run {run_id})")
            except (RuntimeError, TimeoutError) as error:
                print(f"Could not verify or remove {sid}: {error}", file=sys.stderr)
                errors += 1
    finally:
        driver.terminate()
        driver.wait(timeout=10)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

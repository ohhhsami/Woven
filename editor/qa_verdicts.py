"""qa_verdicts.py - what each chat check said, and whether the thread acted on it.

The chat checks (run_jobs.QA_CHECK_AGENTS: visual QA, visual verification,
DS guard, DS compare, the lenses, requirement and impact QA) run as native
subagents. When one finishes, the daemon reads the check's final message from
the transcript file its job names (`outputFile`, a temp file that is cleaned
up later), parses the verdict, and appends one line to
`<project>/editor/qa-verdicts.jsonl`. When the thread then edits a file
before the user's next message, an `acted` line follows for every check that
finished since that message.

The log answers: how often does each check find something, how often can it
not reach what changed, what does it cost, and how often does the thread act
on it. `GET /__qa/verdicts?project=<id>` returns `tally()`.

The file is machine-local (gitignored with chat.jsonl). Stdlib only, 3.9-safe.
"""

from __future__ import annotations

import context_artifacts
import json
import os
import re
import statistics
import threading
import time

LOG_NAME = "qa-verdicts.jsonl"
TEXT_CAP = 1500          # characters of the final message kept for review
_MAX_READ = 64 * 1024 * 1024
_LOCK = threading.Lock()

# What the thread does to a file. A subagent's own edits (ds-guardian
# autofixing) carry `sidechain` and never count as the thread acting.
EDIT_TOOLS = frozenset(("Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch", "edit", "write"))


def log_path(project_root):
    return os.path.join(project_root, "editor", LOG_NAME)


def final_text(output_file):
    """The last assistant text in a Claude subagent transcript (JSONL), or ""."""
    if not output_file or not os.path.isfile(output_file):
        return ""
    last = ""
    try:
        if os.path.getsize(output_file) > _MAX_READ:
            return ""
        with open(output_file, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"assistant"' not in line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
                if ev.get("type") != "assistant" and msg.get("role") != "assistant":
                    continue
                content = msg.get("content")
                if isinstance(content, list):
                    text = "".join(c.get("text", "") for c in content
                                   if isinstance(c, dict) and c.get("type") == "text")
                elif isinstance(content, str):
                    text = content
                else:
                    text = ""
                if text.strip():
                    last = text
    except OSError:
        return ""
    return last


def _count(text, prefix):
    return len(re.findall(r"(?m)^\s*-\s*" + prefix + r"\b", text))


# outcome: found = the check reported something to change (or changed it);
# notes = passed but listed something to know; clean = nothing found;
# not-run = it could not check (scope unreachable, no DS, judge off);
# unknown = no recognisable verdict line.
def parse(check, text):
    text = text or ""
    head = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    out = {"verdict": None, "outcome": "unknown", "counts": {}, "headline": head[:200]}

    if check == "visual QA":
        m = re.search(r"VISUAL-QA\s+(PASS|FAIL|NOT RUN)", text)
        counts = {k: _count(text, k.upper().replace("-", " ")) for k in ("problem", "fine", "unexamined", "not-checked")}
        counts["criterionNo"] = _count(text, "CRITERION NO")
        counts["criterionUnsure"] = _count(text, "CRITERION UNSURE")
        out["counts"] = counts
        if m:
            v = m.group(1)
            out["verdict"] = v
            out["outcome"] = {"FAIL": "found", "NOT RUN": "not-run"}.get(v, "clean")
    elif check == "DS compare":
        m = re.search(r"DS-COMPARE\s+(PASS|FAIL|NOT RUN)", text)
        out["counts"] = {k: _count(text, k.upper().replace("-", " ")) for k in ("copy", "variant", "new", "unsure", "not-checked")}
        if m:
            v = m.group(1)
            out["verdict"] = v
            out["outcome"] = {"FAIL": "found", "NOT RUN": "not-run"}.get(v, "clean")
            if v == "PASS" and (out["counts"]["new"] or out["counts"]["unsure"]):
                out["outcome"] = "notes"
    elif check == "DS guard":
        m = re.search(r"DS-GUARD\s+(CLEAN|FIXED|FAILED|SKIPPED)", text)
        fixed = re.search(r"(?m)^\s*fixed:\s*(.+)$", text)
        # "fixed: ds-class-redefined 1 (...), cross-page-fork 4 (...)" -> 5
        fixed_n = sum(int(n) for n in re.findall(r"\b[a-z][a-z-]+ (\d+)\b", fixed.group(1))) if fixed else 0
        out["counts"] = {"fixed": fixed_n}
        if m:
            v = m.group(1)
            out["verdict"] = v
            out["outcome"] = {"FIXED": "found", "FAILED": "found", "SKIPPED": "not-run"}.get(v, "clean")
    else:
        # visual verification answers PASS / PASS-WITH-NOTES / FAIL on its first
        # line; lenses, requirement and impact QA use their own words, so
        # search the opening of the message.
        opening = re.sub(r"[*_`#]", "", text[:600])
        m = re.search(r"\b(PASS-WITH-NOTES|PASS|FAIL|NOT RUN|SKIPPED)\b", opening, re.I) \
            or re.search(r"(?i)\b(?:visual QA|impact QA|requirement QA|lens)\s*:\s*(pass|fail|fixed|ask|skipped)\b", opening)
        if m:
            v = m.group(1).upper()
            out["verdict"] = v
            out["outcome"] = {"FAIL": "found", "FIXED": "found", "ASK": "found",
                              "PASS-WITH-NOTES": "notes", "NOT RUN": "not-run",
                              "SKIPPED": "not-run"}.get(v, "clean")
    return out


def _append(project_root, row):
    path = log_path(project_root)
    line = json.dumps(row, ensure_ascii=False) + "\n"
    with _LOCK:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line)


def record_check(project_root, run_id, job, now=None, captured=None):
    """Parse and log one finished check job. Returns the row written."""
    check = job.get("qaCheck")
    status = job.get("status")
    usage = job.get("usage") if isinstance(job.get("usage"), dict) else {}
    text = final_text(job.get("outputFile")) if captured is None else captured
    parsed = parse(check, text) if text else {"verdict": None, "outcome": "unknown" if status == "completed" else status, "counts": {}, "headline": ""}
    if status != "completed":
        parsed["outcome"] = status
    row = {
        "type": "check",
        "ts": now if now is not None else time.time(),
        "runId": run_id,
        "jobId": job.get("jobId") or job.get("toolUseId"),
        "check": check,
        "status": status,
        "waived": bool(job.get("waived")),
        "durationMs": usage.get("duration_ms"),
        "tokens": usage.get("total_tokens"),
        "toolUses": usage.get("tool_uses"),
        **parsed,
        "text": text[:TEXT_CAP],
    }
    if text:
        try:
            row["evidence"] = context_artifacts.retain_bytes(project_root, run_id, text.encode(), "txt")
        except (OSError, ValueError):
            row["text"] = text
    _append(project_root, row)
    return row


def record_acted(project_root, run_id, job_ids, tool, now=None):
    if not job_ids:
        return
    _append(project_root, {"type": "acted", "ts": now if now is not None else time.time(),
                           "runId": run_id, "jobIds": sorted(job_ids), "tool": tool})


class Watch:
    """Per-run bookkeeping the daemon keeps on RunState: which finished checks
    are still waiting to see whether the thread acts on them."""

    __slots__ = ("logged", "open", "inline")

    def __init__(self, inline=False):
        self.logged = set()   # job ids already written
        self.open = set()     # finished since the user's last message, not yet acted on
        self.inline = inline  # tests: write on the caller's thread

    def on_event(self, project_root, run_id, ev_type, data):
        """Feed every RunState.append. Returns quickly; file reads happen on a thread."""
        if ev_type == "user_message":
            self.open.clear()
            return
        if not isinstance(data, dict):
            return
        kind = data.get("type")
        if kind == "job" and data.get("qaCheck"):
            status = data.get("status")
            ident = data.get("jobId") or data.get("toolUseId")
            if not ident or ident in self.logged:
                return
            # The first `completed` frame can come before the one that names
            # the transcript; wait for the output file unless the job ended
            # another way.
            if status == "completed" and not data.get("outputFile"):
                return
            if status not in ("completed", "failed", "stopped", "killed", "cancelled", "skipped", "unknown"):
                return
            self.logged.add(ident)
            if status == "completed":
                self.open.add(ident)
            job = dict(data)
            captured = final_text(job.get("outputFile"))
            if self.inline:
                _safe(record_check, project_root, run_id, job, None, captured)
            else:
                threading.Thread(target=_safe, args=(record_check, project_root, run_id, job, None, captured), daemon=True).start()
            return
        if (kind == "tool_use" and data.get("name") in EDIT_TOOLS
                and not data.get("sidechain") and not data.get("parentToolUseId") and self.open):
            ids, self.open = set(self.open), set()
            _safe(record_acted, project_root, run_id, ids, data.get("name"))


def _safe(fn, *args):
    try:
        fn(*args)
    except Exception:
        pass


def read(project_root, since=None):
    path = log_path(project_root)
    rows = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if since and (row.get("ts") or 0) < since:
                    continue
                rows.append(row)
    except OSError:
        pass
    return rows


def tally(project_root, since=None):
    """Per check: runs, outcomes, how often it could not reach the change,
    acted-on rate for the ones that found something, time and size."""
    rows = read(project_root, since)
    acted = set()
    for r in rows:
        if r.get("type") == "acted":
            acted.update(r.get("jobIds") or [])
    checks = {}
    for r in rows:
        if r.get("type") != "check":
            continue
        c = checks.setdefault(r.get("check") or "?", {
            "runs": 0, "outcomes": {}, "verdicts": {}, "notCheckedLines": 0,
            "foundAndActed": 0, "cleanButActed": 0, "_dur": [], "_tok": []})
        c["runs"] += 1
        o = r.get("outcome") or "unknown"
        c["outcomes"][o] = c["outcomes"].get(o, 0) + 1
        v = r.get("verdict") or "-"
        c["verdicts"][v] = c["verdicts"].get(v, 0) + 1
        c["notCheckedLines"] += int((r.get("counts") or {}).get("not-checked") or 0)
        if r.get("jobId") in acted:
            c["foundAndActed" if o in ("found", "notes") else "cleanButActed"] += 1
        if r.get("durationMs"):
            c["_dur"].append(r["durationMs"] / 1000.0)
        if r.get("tokens"):
            c["_tok"].append(r["tokens"])
    for c in checks.values():
        d, t = c.pop("_dur"), c.pop("_tok")
        c["medianSeconds"] = round(statistics.median(d)) if d else None
        c["totalAgentMinutes"] = round(sum(d) / 60, 1) if d else 0
        c["medianFinalContextTokens"] = round(statistics.median(t)) if t else None
        found = c["outcomes"].get("found", 0) + c["outcomes"].get("notes", 0)
        c["foundRate"] = round(found / c["runs"], 3) if c["runs"] else 0
        c["notRunRate"] = round(c["outcomes"].get("not-run", 0) / c["runs"], 3) if c["runs"] else 0
    first = min((r.get("ts") for r in rows if r.get("ts")), default=None)
    last = max((r.get("ts") for r in rows if r.get("ts")), default=None)
    return {"from": first, "to": last, "checks": checks}

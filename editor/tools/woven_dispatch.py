#!/usr/bin/env python3
"""Start a Woven subagent from a codex / opencode / gemini shell and print its result.

    python3 woven_dispatch.py --daemon URL --project ID <type> <<'BRIEF'
    plain-text brief, any quotes or apostrophes
    BRIEF

These runtimes have no Task tool, so their specs say to POST
/__dispatch_planner. Writing that POST by hand puts a JSON body inside the
shell quoting the CLI already wraps the command in, and an apostrophe in the
brief broke it (`zsh: unmatched '`), which led to retries and duplicate runs.
Here the brief is read as plain text from stdin, the stream is read until
`planner-done`, a dropped stream is followed by polling the result (never a
second dispatch), and only the subagent's output is printed.

Exit 0 with the output; exit 1 with the daemon's reason when it refuses (for
example a worker that may not start agents) or the run fails.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

POLL_SECONDS = 10
MAX_WAIT_SECONDS = 90 * 60


def _url(daemon, path, **query):
    return daemon.rstrip("/") + path + "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v})


def _poll(daemon, project, run_id, started):
    while time.time() - started < MAX_WAIT_SECONDS:
        try:
            with urllib.request.urlopen(_url(daemon, "/__dispatch_planner/result",
                                             project=project, runId=run_id), timeout=30) as r:
                data = json.load(r)
            if data.get("done"):
                return data
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(POLL_SECONDS)
    return {"done": False, "output": None, "error": "still running after %d minutes; poll runId %s"
            % (MAX_WAIT_SECONDS // 60, run_id)}


def dispatch(daemon, project, parent, kind, brief, model=None):
    body = {"type": kind, "brief": brief}
    if model:
        body["model"] = model
    req = urllib.request.Request(_url(daemon, "/__dispatch_planner", project=project, parent=parent),
                                 data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"content-type": "application/json"})
    started, run_id, event = time.time(), None, None
    try:
        resp = urllib.request.urlopen(req, timeout=None)
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e)
        except ValueError:
            detail = {"error": "HTTP %s" % e.code}
        return {"done": True, "output": None, "error": detail.get("error") or str(detail)}
    except (urllib.error.URLError, OSError) as e:
        return {"done": True, "output": None, "error": "daemon unreachable: %s" % e}
    try:
        for raw in resp:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:") and event in ("planner-dispatched", "planner-done"):
                try:
                    data = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if event == "planner-dispatched":
                    run_id = data.get("runId")
                    sys.stderr.write("dispatched %s run %s\n" % (kind, run_id))
                else:
                    return dict(data, done=True, runId=run_id)
    except (OSError, ValueError):
        pass
    if not run_id:
        return {"done": True, "output": None, "error": "the stream closed before the run started"}
    return _poll(daemon, project, run_id, started)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("type", help="subagent type, e.g. visual-qa")
    p.add_argument("--daemon", default=os.environ.get("TH_DAEMON_URL") or "http://127.0.0.1:5747")
    p.add_argument("--project", default=os.environ.get("TH_PROJECT_ID"))
    p.add_argument("--parent", default=os.environ.get("TH_RUN_ID"))
    p.add_argument("--model")
    p.add_argument("--brief-file", help="read the brief from this file instead of stdin")
    args = p.parse_args(argv)
    if args.brief_file:
        with open(args.brief_file, encoding="utf-8") as f:
            brief = f.read()
    else:
        brief = sys.stdin.read()
    brief = brief.strip()
    if not brief:
        sys.stderr.write("no brief: pass it on stdin (a quoted heredoc) or with --brief-file\n")
        return 2
    kind = args.type.split(":", 1)[-1]
    result = dispatch(args.daemon, args.project, args.parent, kind, brief, args.model)
    if result.get("output"):
        sys.stdout.write(result["output"].rstrip("\n") + "\n")
        return 0
    sys.stdout.write("%s did not return a result: %s\n" % (kind, result.get("error") or "no output"))
    return 1


if __name__ == "__main__":
    sys.exit(main())

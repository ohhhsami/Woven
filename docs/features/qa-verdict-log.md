# QA verdict log

Records what each chat check said and whether the thread acted on it, so the
value of each check can be measured against its cost.

## What is logged

The chat checks are the subagents in `run_jobs.QA_CHECK_AGENTS` (visual QA,
visual verification, DS guard, DS compare, the three lenses) plus requirement
and impact QA. When one finishes, `RunState.append` hands the job to
`qa_verdicts.Watch`, which:

1. Reads the check's final message from the transcript its job names
   (`outputFile`). That file is a temp file and is cleaned up later, so this
   is the only point where the verdict can be kept.
2. Parses the verdict line (`VISUAL-QA PASS|FAIL|NOT RUN`, `DS-COMPARE ...`,
   `DS-GUARD CLEAN|FIXED|FAILED|SKIPPED`, the verifier's `PASS`,
   `PASS-WITH-NOTES` or `FAIL`) and counts its finding lines (PROBLEM, FINE,
   UNEXAMINED, NOT CHECKED, COPY, VARIANT, NEW, fixed rules).
3. Appends one `check` row to `<project>/editor/qa-verdicts.jsonl`: run, job,
   check, status, outcome, verdict, counts, duration, final context size, and
   the first 1500 characters of the message.

`outcome` is one of `found` (something to change, or changed), `notes`
(passed with something to know), `clean`, `not-run` (it could not reach what
changed), `stopped` / `failed`, or `unknown` (no verdict line).

When the thread itself (not a subagent) edits a file after a check finished
and before the user's next message, an `acted` row lists those checks' job
ids. A stopped check (cancelled by a steer) is logged with its status and no
text.

The file is machine-local and gitignored, like `editor/chat.jsonl`.

## Reading it

`GET /__qa/verdicts?project=<id>` returns, per check: runs, outcomes,
verdicts, `foundRate`, `notRunRate`, NOT CHECKED line count, how many found
checks were then acted on, median seconds, total agent minutes and median
final context size. `&days=N` limits it to the last N days; `&rows=1` adds the
last 500 rows.

## Limits

- Only native subagent checks are logged. A check dispatched as a planner run
  (codex / opencode runtimes) is not.
- "Acted" is a heuristic: any thread edit in the window counts, including one
  made for another reason.

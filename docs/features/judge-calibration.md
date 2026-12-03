# Judge calibration

A typed judge answers with a score from 0 to 1, and each consumer reads the score against a cut-off. [Judge health](judge-health.md) checks that the judge still answers known cases right. Calibration tunes the cut-offs to the decisions the user marks, and nothing changes until the user approves it.

Capabilities, Typed judges, Calibration. Module `editor/judge_calibration.py`.

## Groups

| Group | Cut-offs | Read by |
|---|---|---|
| Chat mode (Auto) | `cutoff`: a yes is a score of at least this | `auto_mode.cutoff()` (shipped `THRESHOLD`) |
| Model (Auto) | `open`, `impact`, `big`, and `simple` for Plan and Triage | `model_policy.thinking()`, `simple_cutoff()`, `cutoffs()` (shipped `THINKING`, `SIMPLE_AT`) |
| Design-system check | per judge, `<judge>.high` (acted on) and `<judge>.low` (sent to the agent under), for kind `ds_role` | `typed_judge.thresholds()` (shipped `tools/qa/jev_thresholds.json`) |
| Design-system compare | `otherAt`, `sameAt`, `differsStep` | `visual_qa.ds_constants()`, `ds_pair_outcome()` (shipped `DS_OTHER_AT`, `DS_SAME_AT`, `DS_DIFF_STEP`) |

`judge_health.rules()` and the text check read the cut-offs in use, so the Auto rules on the page show approved values.

## Where the decisions come from

- Chat mode and Model: the daemon logs each Auto pick the judge scored (`_log_auto_decision` in `serve.py`) to the typed-judge answer log `~/.test-harness/typed-judge-shadow.jsonl`, as kinds `auto_mode` (scores, the mode of the last turn, the mode picked) and `model_tier` (scores, the Settings row, the tier picked), with the request clipped to 1200 characters.
- Design-system check: the log rows `ds_origin` and `ds_component` that `ds_lint --jev` writes. A label given with `jev_calibrate.py --label` counts as a mark, and a mark here is also written to `typed-judge-labels.json`.
- Design-system compare: the compared pairs (`role: compare`) in the saved Visual QA reports, with their images.

The same request or element asked again shows once, newest first. A mark copies the decision with its scores into the store, so a rotated log or a pruned report loses nothing already marked.

## Proposal

A group needs `MIN_LABELS` (10) marks. The proposal replays every marked decision with the cut-offs in use and with each candidate on a coarse grid, and keeps the candidate with the best score: right minus `WRONG_COST` (2) times wrong. An unsure outcome scores nothing. A tie goes to the candidate nearest the values in use. A candidate that does not beat the values in use is not proposed. Model fits `open`, `impact` and `big` on the Normal-style rows and `simple` on the Plan and Triage rows. The design-system check instead takes, per judge, the lowest floor whose acted-on verdicts reach the `ds_role` precision target of `jev_calibrate.py` (0.95).

The review shows the cut-offs (shipped, in use, proposed), right, wrong and unsure on the marked decisions before and after, the marked decisions it changes, and how many unmarked ones it changes.

## Approve and undo

Approve sends the proposal the user saw. When a new mark has changed the proposal since then, the daemon refuses with "review it again". Approved values that equal the shipped ones are not stored, so the code's own constants apply. Each approval keeps the values it replaced. Undo puts back the values from before the latest approval that has not been undone, and a second Undo goes back one more approval. `trustPass` is never set here: only `jev_calibrate.py --trust-pass` writes it.

## Store

`~/.test-harness/judge-calibration.json`: `examples` (id to the decision snapshot, `right`, `markedAt`), `approved` (group to key to value) and `history` (approve and undo entries with `values`, `previous` and, for an approval, `basis`). Read on every decision and cached on its modification time.

## Endpoints

- `GET /__judge/calibration`: one line per group, and the latest history.
- `GET /__judge/calibration?group=<g>`: the review of one group.
- `POST /__judge/calibration/mark {group, id, right}`: `right` null clears the mark.
- `POST /__judge/calibration/approve {group, values}`.
- `POST /__judge/calibration/undo {group}`.

## Tests

`editor/tests/test_judge_calibration.py`.

# Judge health

A typed judge answers with a number from 0 to 1. Every consumer reads that number against a cut-off. What the number means depends on the model behind the judge, and the model names in `editor/judges.json` are aliases: the provider can change the model without notice. Judge health asks the judge questions whose answer is already known and shows where its "yes" and its "no" scores fall.

It measures and reports. It changes no cut-off and blocks nothing. The cut-offs are tuned to the user's own decisions in [Judge calibration](judge-calibration.md), and only when the user approves.

## What is asked

`editor/tools/qa/judge_health.py`, one entry per judge and tier.

- **Text.** The questions Auto asks to pick a chat mode (`auto_mode.QUESTIONS`) and a model (`model_policy.REQUEST_QUESTIONS`, the `simple` question), on the fixed requests in `TEXT_CASES`. Each request lists only the questions whose answer is not arguable. An answer is right when it falls on the correct side of the cut-off its own module uses (`auto_mode.cutoff()`, `model_policy.cutoffs()`: the shipped values, or the ones approved in Calibration).
- **Image.** The questions of the design-system comparison (`visual_qa.DS_GATE_Q`, `DS_STYLE`), on pairs shot from the fixture gallery `judge_health_gallery.html`: a component beside itself with other words, beside its variant, beside another component. It is read the way the comparison reads a pair: a component is told apart when its two known pairs sit `DS_BASE_GAP` apart, and a variant is seen when its dimension scores `DS_DIFF_STEP` over the same-pair score.

Status: `ok` (0.9 of the text answers right; 0.8 of the image pairs), `weak` (0.75; 0.5), `fail`, or `error` when the judge did not answer.

The fixture gallery and the requests are neutral and ship with the editor: the check needs no project and sends no project content.

## Where the result is

`~/.test-harness/judge-health.json`: `providers[<judge id>][text|image]` = `{checkedAt, provider, model, status, summary, right, total, ...}` plus `previous` (the status, summary, date and model of the result before it). The text entry lists every question with its yes scores, no scores, cut-off and the requests it got wrong. The image entry gives the same-component and other-component scores, and the same-pair score per style dimension.

## When it runs

- A typed judgment setting changes (either switch, either provider).
- A judge key passes its Test in Model Config.
- The stored result is missing, older than `STALE_DAYS` (7), or from another model id (the daemon looks once an hour).
- Run check on the Capabilities page.
- The Judge scout Caretaker worker (`editor/caretaker-workers/judge-scout`, off until switched on): weekly, it starts a check, reports a result that got worse or a model that changed, and looks on the providers' own pages for newer judge models. It delivers a note. It changes no setting and no row of `judges.json`.

Only the tiers that are in use run: text while either switch is on, image with the visual switch.

## Endpoints

- `GET /__judge/health` returns `{inUse: {text, image: {judge, on, stale, result}}, providers, rules, run, staleDays}`.
- `POST /__judge/health/run?tier=all|text|image` starts a check in the background and returns the same object plus `started`.

## The Capabilities page

Capabilities, Typed judges shows the judge in use per tier with its result, the measured scores per question, and the rules. The rules come from `judge_health.rules()`, which reads them out of the code that applies them: `auto_mode.decide` (what each question alone leads to), `model_policy.THINKING` and `AUTO_PROFILES`, `preamble_pick.SKIP_BELOW`, and the comparison's constants in `visual_qa`. Nothing is written twice.

## The design-system comparison reads its own known pairs

A stored result can be a week old, so the comparison (`visual_qa.ds_compare`, `&typed=ds`) does not use it. Each run carries two known pairs for every candidate component, shot from the project's own gallery: the component beside itself with other words, and beside an unrelated component. The page's element is read between those two (`ds_pair_outcome`):

| Outcome | Meaning |
|---|---|
| `other` | it scores like the unrelated pair: not this component, and no style claim is made |
| `copy` | it scores like the same pair, on the component question and on every style dimension |
| `variant` | it is this component, and a style dimension scores `DS_DIFF_STEP` over the same pair |
| `maybe` | between the two known pairs: the judge does not know |
| `cannot-judge` | the two known pairs are closer than `DS_BASE_GAP`: the judge does not tell this component apart |

The run is one call. First look: the element beside every gallery component of a comparable size, one question (built with the same component), the best three at `DS_GATE_MIN` or more become candidates. Then the known pairs of each candidate, then the candidate on the colour the element sits on beside the element. Both crops are at one scale. `scope.list` only lists the unrecognised elements; `scope.compare` names the candidates instead of the first look.

The `ds-compare` subagent (`docs/agents/ds-compare.md`) makes that one call, reads the result as text, drops what is only layout and writes the verdict. `maybe` and `cannot-judge` are `UNSURE` lines, never a problem.

## Tests

`editor/tests/test_judge_health.py` (the text check with a stand-in judge, the store, staleness, the rules), `editor/tests/test_visual_checks.py` (`DsPairOutcome`, `SideBySideScale`), `editor/tests/test_jev_parity.py` (the DS element pass), `editor/tests/test_caretaker_shipped_workers.py`.

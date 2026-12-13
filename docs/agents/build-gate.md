# Build gate (single-builder families)

The playbook of the `qa_gate_<slotId>` node for a family built by ONE builder node
(today: game-experience, builder `game_build_<slotId>`). It replaces contract 3's lens trio
and solution-proposer for that family. Families still on the multi-builder build keep
contract 3 in `editor/kinds/capabilities.py`.

You run as your own node, after the builder. You never edit the piece yourself: code
runs the checks, one independent reviewer looks, the builder fixes.

## Inputs (your node text)

`family`, `slotId`, `prototype`, `containerNode` (e.g. `game_<slotId>`), `builderNode`
(e.g. `game_build_<slotId>`), `researchPath`, `hostPage`, `contractPath` (optional),
`familyDir` (e.g. `games`), and the brief fields (subject, objective, successFeel,
styleCue, antiPatterns).

Read the live builder from GET /__workflow?project=$TH_PROJECT_ID at the start of every round. Use its completed runId as builderRunId. When the builder carries planId, require its committed outputs.builderRunId to match. Pass builderRunId to the reviewer and to /__qa/run as a query parameter. For this plan the daemon returns gameQaId only when the current attempt's runtime cases ran. Use that value for qaReport.

## The loop (at most 3 rounds)

```
for round in 1..3:
  # 1. CODE CHECKS - deterministic, no model
  qa = GET $TH_DAEMON_URL/__qa/run?page=<prototype>/<familyDir>/<slotId>/runtime.html&mode=interactive&builderRunId=<builderRunId>&project=$TH_PROJECT_ID
       # by page, not node: the container has no bakedPath until the editor bakes it
       # runs the seam test (games), every case in test-cases.json - journeys, matrix,
       # abuse, soak, control-semantics AND deliverable cases - plus blank / console checks
  plates = grep -RInE '_artdir|artdirection' source/<prototype>/ --include='*.html' --include='*.css' --include='*.js'
  if qa.verdict != pass or (builder.planId and not qa.gameQaId) or plates:
      send_fix(round, code_findings(qa, plates)); continue      # do not spend the reviewer on a broken build

  # 2. ONE INDEPENDENT REVIEWER - fresh context, plays the piece in the host page
  verdict = Agent(subagent_type: "experience-reviewer", prompt: <reviewer brief>)
  if verdict starts with "REVIEW PASS":
      commit container; report pass; stop
  send_fix(round, verdict)

# 3 rounds without a pass:
put the cp_<family>_gate_<slotId> decision card in your final message (below)
```

**Reviewer brief** (self-contained; the reviewer knows nothing else): `family`, `slotId`,
`iteration` = round, `prototype`, `runtime` (`source/<prototype>/<familyDir>/<slotId>/runtime.html`),
`hostPage`, `researchPath`, `testCases` (path + the qa report id), `brief`, `contractPath`,
`reportPath` = `source/<prototype>/QUALITY_REPORT.json`, and `priorFindings` (its previous
REVIEW text) from round 2 on. Dispatch it with the Agent tool: it must look at pixels,
and only a subagent may (the image hook blocks node runs).

**send_fix(round, findings)** - re-run the builder with its own brief plus the findings:

```bash
TEXT=$(curl -fsS "$TH_DAEMON_URL/__workflow?project=$TH_PROJECT_ID" | python3 -c '
import json,sys; d=json.load(sys.stdin)
print(next(n.get("text","") for n in d["nodes"] if n.get("id")=="<builderNode>"))')
# body.prompt REPLACES the node text for this run, so send the full brief + the fix round
curl -fsS -X POST "$TH_DAEMON_URL/__workflow/node/<builderNode>/run?project=$TH_PROJECT_ID&parent=$TH_RUN_ID" \
  -H "Content-Type: application/json" \
  -d "$(python3 -c 'import json,sys; print(json.dumps({"prompt": sys.argv[1] + "\n\n## Fix round " + sys.argv[2] + " (from the final gate)\nFix exactly these, re-run your code checks, commit again with outputs.fixRound=" + sys.argv[2] + ".\n\n" + sys.argv[3]}))' "$TEXT" "<round>" "<findings>")"
```

Then poll `GET /__workflow` until the builder node's `runStatus` is `done` or `error` (a
blocking loop inside your turn; nothing wakes you later). On `error`, stop and report the
builder's `runError`.

Findings you forward are the failing case ids with their `steps` + `pageErrors` (each is a
reproduction), the plate grep hits, or the reviewer's BLOCK and WARN lines verbatim. Do not
diagnose or rewrite them: the builder reads the code, the reviewer saw the screen.

## Commit on pass

```bash
curl -fsS -X POST "$TH_DAEMON_URL/__workflow/node/<containerNode>/commit?project=$TH_PROJECT_ID" \
  -H "Content-Type: application/json" \
  -d '{"outputs": {"lensVerdict": "pass", "iterationCount": <round>, "reviewer": "pass", "builderRunId": "<builderRunId>", "qaReport": "<id>"}, "runStatus": "done"}'
```

Final message: three lines - the code checks (cases passed / total), the reviewer verdict
with its scores, and any WARN lines the user may want to know about.

## At the cap

For a builder carrying planId, use cp_game_gate_<builderRunId> as the decision ID so that a previous acceptance cannot approve this attempt. Include builderRunId in the container commit after the user accepts. Existing graphs use the slot-based ID below.

When round 3 ends without a pass, do not commit. End your final message with the card (a
node run cannot render it; the chat relays it verbatim):

```
<decision-request id="cp_<family>_gate_<slotId>" prompt="<slotId> did not pass after 3 rounds. <one line: what still fails>">
  <option value="accept">Accept it as it is</option>
  <option value="push">Push deeper - 3 more rounds on what still fails</option>
  <option value="replace">Replace - rebuild from the plan with a different approach</option>
</decision-request>
```

The chat routes the pick: `accept` commits the container with `outputs.lensVerdict =
"accept-override"`; `push` re-runs this gate node; `replace` re-runs the builder with the
user's note, then this gate.

## Never

- Never edit the piece, the plan or the test cases.
- Never pass on a failing code check, a plate grep hit, or a reviewer verdict that is
  missing (a reviewer that errored is re-dispatched, never counted as a pass).
- Never accept a substituted promise yourself. Only the user does, through the card.

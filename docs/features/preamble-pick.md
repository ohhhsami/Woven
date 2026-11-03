# Preamble pick

Before a chat thread or a node run starts, the typed judge reads the message that starts it and answers a fixed checklist. The parts of the capabilities preamble it confidently says the work does not need are left out of the system prompt. On a project bound to a large design system, a question-only first message takes the normal-tier preamble from about 200k characters to about 90k.

## What is asked

- **Sections and blocks.** `editor/kinds/preamble_checklist.py` has one row per `## ` section of the preamble and one per bold-titled block of its App capabilities section. A row is `ALWAYS` or the id of a question in `QUESTIONS`. Hard rules (no em dashes, product voice, verify before done, style cues), the thread's role stub and the design-system frame are `ALWAYS`. Rows that share a question share one judge question.
- **Design-system components.** Each component of the bound design system is asked on its own, with a question built by `component_question` from the component's catalog entry: a document DS's `DESIGN.md` entry (a line at column 0 opening with a component label, inside a fence of a component section, plus its indented lines), or a component DS's `build/CATALOG.md` block line (`- <ds-name ...>`). The rest of the catalog (tokens, reuse rules, templates, utility lists) always stays.
- **The judge's state** is the message as `auto_mode.state_for` builds it. Questions go out in chunks of 64 (Clef's cap), in parallel.

A part is left out only on a confident no: a noul under `SKIP_BELOW` (0.25). An unsure answer, a failed chunk or a part with no row keeps the part. The cut preamble carries a `## Parts of these rules not loaded yet` section naming every part left out by id, and every component left out by name with the catalog file to Grep.

## When it runs

- **Chat threads.** Every `/__run` freeform spawn, so handoff threads and plan-split children are asked again on their own first message. Claude and the argv runtimes (codex, opencode, gemini) get the same pick.
- **Node runs.** `_spawn_node_agent` asks on the node's brief.
- **Not planners.** `/__dispatch_planner` subagents keep the full preamble: their briefs describe a check, and the design-system checks need the whole component vocabulary.

The pick (`{skip, judge}`) is stored on the run (`preamble_pick`) and its spawned banner (`preamblePick`), and restored on rehydrate.

## Later messages

The system prompt never changes after the spawn, so the prompt cache stays warm. Each later message (`_mode_send`) asks the judge about the parts still left out, reading the message with the earlier request and the end of the last reply. The parts it needs are put in front of the message inside `<harness-rules-added>`, and the echo records `preambleAdded`, so each part is added once.

- A resume of the same session rebuilds the spawn's pick, byte-identical. A fresh session (a compacted run, a codex replay) has only the user's own words, so it rebuilds with the parts earlier messages carried put back.
- The agent can fetch a part itself: `GET /__capabilities?section=part&id=<id>[,<id>]&run=$TH_RUN_ID`, built the way that run's preamble was.

## Without a judge

Typed judgment off for the thread (Settings, or its own Checks choice), no judge set up, or every call failing: there is no pick and the preamble is the full one, byte-identical to a build without this feature. A later message whose check gets no answer (typed judgment turned off since the spawn, an exhausted quota) carries every part still left out.

## Keeping the checklist current

Adding, renaming or splitting a preamble section or App capabilities block means adding or updating its row in the same change. `editor/tests/test_preamble_pick.py` builds the preamble across tiers, checks and design-system formats and fails on a part with no row, a row that matches nothing, a question no judge accepts, or an asked section that holds a `### ` subsection (cutting it would cut that too). Routing sections the tiers already cut need no row.

## File map

| Piece | Where |
|---|---|
| checklist rows, questions, component question shape | `editor/kinds/preamble_checklist.py` |
| units, judging, cut, index, extract | `editor/preamble_pick.py` |
| `pick=` on the preamble | `capabilities_preamble` in `editor/kinds/capabilities.py` |
| spawn, resume, later messages, fetch route | `_preamble_pick_for`, `_resume_preamble_pick`, `_preamble_send`, `_capabilities` (`section=part`) in `editor/serve.py` |
| tests | `editor/tests/test_preamble_pick.py` |

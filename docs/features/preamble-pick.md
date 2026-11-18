# Preamble pick

Before a chat thread or a node run starts, the typed judge reads the message that starts it and answers a fixed checklist. The parts of the capabilities preamble it confidently says the work does not need are left out of the system prompt. On a project bound to a large design system, the normal-tier preamble is about 50k tokens in full: a request for a flow chart in chat starts at about 15k, a Triage audit at about 10k, and a change to a page keeps nearly all of it.

## What is asked

- **Sections, parts and blocks.** `editor/kinds/preamble_checklist.py` has one row per `## ` section of the preamble (`SECTIONS`), one per `### ` part (`SUBSECTIONS`), and one per bold-titled block of the App capabilities and visual-verification sections (`BLOCKS`). A row is `ALWAYS` or the id of a question in `QUESTIONS`. Rows that share a question share one judge question.
  - **Always kept:** hard rules (no em dashes, product voice, the rule to verify before done, style cues, no screenshots in the thread), the thread's role stub, the design-system frame, and the checks the user switched on for the thread (requirement QA, impact QA, plan first).
  - **How to do the work:** the visual-qa dispatch, the preview and `/__qa/run` manual, the end-of-work checks, the DS guard, pasting components and the typed-judgment checks hang on `builds_now` (this reply changes pages or code). Gate cards and durability hang on `acts`, content fidelity on `screens`.
  - **The `### ` parts** are the procedure blocks appended after the design-system catalog (or after the role stub when no DS is bound). The `### ` headers inside the setup tier's orchestrator sections belong to those sections and need no row.
- **The design-system catalog.** The embedded catalog as a whole (everything between its `<design-system-index>` or `<design-system-catalog>` tags: tokens, utilities, reuse rules, templates and components) is one unit asked by `DS_CATALOG` (`screens`). Left out, it takes every component with it and the index tells the agent to fetch `ds-catalog` or Grep the DS file before placing anything. Kept, each component is still asked on its own, with a question built by `component_question` from its catalog entry: a document DS's `DESIGN.md` entry (a line at column 0 opening with a component label, inside a fence of a component section, plus its indented lines), or a component DS's `build/CATALOG.md` block line (`- <ds-name ...>`).
- **The chat mode.** `MODE_LEAVES_OUT` lists the questions whose parts a mode leaves out without asking: Plan leaves out `builds_now`, Triage `builds_now` and `screens` (so the catalog too). The pick records `mode` when it did.
- **The judge's state** is the message as `auto_mode.state_for` builds it. Questions go out in chunks of 64 (Clef's cap), in parallel.

A part is left out only on a confident no: a noul under `SKIP_BELOW` (0.25), or its mode. An unsure answer, a failed chunk or a part with no row keeps the part. The cut preamble carries a `## Parts of these rules not loaded yet` section naming every part left out by id with a short title, and every component left out by name with the catalog file to Grep.

## When it runs

- **Chat threads.** Every `/__run` freeform spawn, so handoff threads and plan-split children are asked again on their own first message. Claude and the argv runtimes (codex, opencode, gemini) get the same pick.
- **Node runs.** `_spawn_node_agent` asks on the node's brief.
- **Not planners.** `/__dispatch_planner` subagents keep the full preamble: their briefs describe a check, and the design-system checks need the whole component vocabulary.

The pick (`{skip, judge}`) is stored on the run (`preamble_pick`) and its spawned banner (`preamblePick`), and restored on rehydrate.

## Later messages

The system prompt never changes after the spawn, so the prompt cache stays warm. Each later message (`_mode_send`) asks the judge about the parts still left out, reading the message with the earlier request and the end of the last reply, under that message's mode: a Plan message after a Normal start still leaves the build procedures out, and the first Normal message after a plan brings them. The parts it needs are put in front of the message inside `<harness-rules-added>`, and the echo records `preambleAdded`, so each part is added once. When the catalog comes back, it comes without the components the message still does not need.

- A resume of the same session rebuilds the spawn's pick, byte-identical. A fresh session (a compacted run, a codex replay) has only the user's own words, so it rebuilds with the parts earlier messages carried put back.
- The agent can fetch a part itself: `GET /__capabilities?section=part&id=<id>[,<id>]&run=$TH_RUN_ID`, built the way that run's preamble was.

## Mode rules

The Plan and Triage rules ride on the message, not in the system prompt (`chat_mode_message`). The first message in one of those modes carries them in full and its echo records `modeRules`. The next messages in the same mode get a one-line reminder instead, while the session still holds the full copy (`_mode_rules_held`). They come in full again after a message in another mode, after a compact, and on a run with no session to continue (its replay carries only the user's words).

## Without a judge

Typed judgment off for the thread (Settings, or its own Checks choice), no judge set up, or every call failing: there is no pick and the preamble is the full one, byte-identical to a build without this feature. A later message whose check gets no answer (typed judgment turned off since the spawn, an exhausted quota) carries every part still left out that its mode does not leave out.

## Keeping the checklist current

Adding, renaming or splitting a preamble section, `### ` part, or App capabilities or visual-verification block means adding or updating its row in the same change. `editor/tests/test_preamble_pick.py` builds the preamble across tiers, checks and design-system formats and fails on a part with no row, a row that matches nothing, a question no judge accepts, an asked section that holds a `### ` part (cutting it would cut that too), or two parts that half-overlap. Routing sections the tiers already cut, and their `### ` parts, need no row.

## File map

| Piece | Where |
|---|---|
| checklist rows, questions, mode rules, component question shape | `editor/kinds/preamble_checklist.py` |
| units, judging, cut, index, extract | `editor/preamble_pick.py` |
| `pick=` on the preamble, mode reminder | `capabilities_preamble`, `chat_mode_message` in `editor/kinds/capabilities.py` |
| spawn, resume, later messages, fetch route, mode rules once | `_preamble_pick_for`, `_resume_preamble_pick`, `_preamble_send`, `_capabilities` (`section=part`), `_mode_rules_held` in `editor/serve.py` |
| tests | `editor/tests/test_preamble_pick.py` |

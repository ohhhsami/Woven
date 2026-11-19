# Model per part

Settings > Context and cost has three sub-tabs: **Models**, **Typed judgment** and **Context**. The Models tab says which model each part of Woven runs on.

- **Models card.** A runtime switch (Claude, Codex, OpenCode, Gemini) and three rows: **Strong** (the agent model picked in Settings, shown read-only), **Mid** and **Economy**, each a dropdown of that runtime's models by name (built in, discovered or registered, or a custom ID). Mid left on "Same as strong" means Auto runs mid picks on the strong model.
- **Model per part.** One row per part, in groups, in two columns of about the same length on a wide panel, under a line naming the model each tier is on the runtime picked above. A row picks **Strong**, **Economy** or **Auto** (threads only, needs typed judgment; shown as "Auto (needs judge)" while it is off). A check or user test runs inside a thread, so its default is **Same as thread**; the contract writer's is **Orchestrator model**.
- **Advanced** (last, collapsed): how Woven runs each CLI (connections), helper jobs each runtime runs at once, and extra model IDs for the runtime picked on the Models card.

The Typed judgment tab names its judges (Text judge, Visual judge, Visual mode); a judge is dimmed while its check is off. The Context tab holds the summary model (Economy or Same as thread), automatic compaction with **Compact at** (dimmed, with the option after it, while compaction is off), and reuse and evidence. Each tier is per runtime: the row picks the tier, the thread's runtime says which model it is.

## The parts

`PARTS` in `editor/model_policy.py` is the one list. The Settings rows are drawn from it (the daemon sends it with the config as `modelPolicyParts`), so a new part needs only a row there and its seam.

| Group | Parts | Kind |
|---|---|---|
| Threads | Normal, Plan, Triage (the first message's mode), Running a plan (split threads), Plan check | thread |
| Started from | Preview, Canvas | surface |
| Checks | Visual QA, DS compare, Visual verifier, DS guardian, Quality reviewers | agent |
| Other | Canvas nodes, Caretaker (thread); Persona tests, Contract and brief writer (helper) | thread, helper |

- **Thread** rows allow all three tiers, and so do **surface** rows, whose default is **Same as its mode**: a chat reads the row of where it started first, and falls back to its mode row while that row is on Same as its mode.
- **Agent** and **helper** rows allow the thread's model or the economy model, not Auto: they run inside a thread whose model is already fixed.
- Defaults keep the behaviour from before the rows existed: visual-qa, ds-compare and persona critique on the economy model, everything else on the thread's own model.

## When the pick is made

Once, when the thread or run starts (`/__run`, a node run, a Caretaker run), never later: a model switch inside a running thread throws its prompt cache away. A Plan thread that turns into a Normal one keeps the model it started on. Each split thread decides for its own brief. A model chosen in the composer for that chat (`modelChosen` on the spawn) is never replaced, and neither is a per-orchestrator or per-subagent model override.

The pick is recorded on the thread's spawned banner as `modelPolicy` (`part`, `choice`, `tier`, `why`, `model`).

## Auto

`model_policy.auto_tier` decides from how much the work leaves open, never from how big or how new it is: a new card whose place, parts and behaviour are written down is drawing, and the mid model draws it. Each part has a profile in `AUTO_PROFILES` that says what the judge is told the text is, and which questions it gets.

| Part | The judge reads | Strong | Mid | Light |
|---|---|---|---|---|
| Normal, Preview, Canvas | the user's request | it leaves the main decisions to the agent: a new app, page or flow with no layout or content given, a cause to find, an analysis, conflicting rules | what to change and where is named, and it is more than one small change | one small change in one named place, or a short answer |
| Plan, Triage | the user's request | always, unless the request is small | one small change in one named place | never |
| Running a plan | the planner's brief | the brief leaves a design or logic decision to the builder | the brief names the files, elements and behaviour, however many | one small change |
| Canvas nodes | the node's task and wired content | as Normal | as Normal | as Normal |
| Plan check, Caretaker | nothing | never | always | never |

- Planning and analysing run on the strong model because the plan is what the build threads draw from.
- A plan check's first message is a daemon template and a Caretaker worker's is a pointer to its brief, so there is nothing to judge: Auto runs them on the mid model.
- A surface row on Auto judges the way the thread's mode row would.
- The judge reads the work in its own words (`model_policy.work_text`, then `auto_mode.subject`): the editor's routing and scope blocks go, a pointed-targets block keeps only the user's notes, and a split brief loses the note about its sibling threads.
- A runtime with no mid model set runs mid picks on the thread's own model. No judge, a failed call or a missing answer keeps the thread's own model: Auto never makes a thread weaker on a guess.

## Seams

| Part | Where it is applied |
|---|---|
| Chat, split and plan-check threads | `_run_create` in `editor/serve.py`, after the first message's mode is known |
| Canvas node runs | the node spawn in `editor/serve.py` (`_model_policy_pick(["nodes"], ...)`) |
| Caretaker | `_spawn_agent` in `editor/caretaker.py` |
| Checks on Claude | `_agents_plugin_spawn_args`: the rows apply over each agent file's `woven-model:` and the derived plugin copy carries the model |
| Checks on Codex, OpenCode, Gemini | the planner-dispatch bridge (`model_policy.agent_setting`) |
| Persona critique and simulated tests | the persona model profiles in `editor/serve.py` |

## Settings

Stored in the context-and-cost config as `modelPolicy` (`{part: tier}`, only the rows changed from their default) and `midModels` (`{runtime: model id or ""}`). The contract writer row keeps its own key, `contractWriterModel` (`fast` is Economy, `inherit` the orchestrator's model, or an exact ID), and so does the summary model, `summaryModel`. Tests: `editor/tests/test_model_policy.py`, `editor/tests/test-model-policy-settings.cjs`.

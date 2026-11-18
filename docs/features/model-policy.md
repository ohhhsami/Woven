# Model per part

Settings > Context and cost says which model each part of Woven runs on. Each part is one row, set to one of three tiers:

- **Thread model** (strong): the model picked for agents in Settings, or for a subagent the model of the thread that dispatched it.
- **Economy** (light): the runtime's economy preset.
- **Auto (judge picks)** (threads only, needs typed judgment; shown as "Auto (needs judge)" while it is off): when the thread starts, the typed judge reads the request and picks strong, mid or light.

Every tier is per runtime. Claude, Codex, OpenCode and Gemini each have an economy model and a mid model, chosen from dropdowns of that runtime's models (built in, discovered or registered, or a custom ID). The row picks the tier; the thread's runtime says which model that tier is.

## The parts

`PARTS` in `editor/model_policy.py` is the one list. The Settings rows are drawn from it (the daemon sends it with the config as `modelPolicyParts`), so a new part needs only a row there and its seam.

| Group | Parts | Kind |
|---|---|---|
| Chat threads | Normal, Plan, Triage (the first message's mode), split threads, plan-check threads | thread |
| Where the chat starts | Chats started from the preview, from the canvas | surface |
| Background work | Canvas node runs, the Caretaker | thread |
| Checks | visual-qa, ds-compare, visual-verifier, ds-guardian, the build quality reviewers | agent |
| User tests | Persona critique and simulated tests | helper |

- **Thread** rows allow all three tiers, and so do **surface** rows, whose default is **Follow mode**: a chat reads the row of where it started first, and falls back to its mode row while that row is on Follow mode.
- **Agent** and **helper** rows allow the thread's model or the economy model, not Auto: they run inside a thread whose model is already fixed.
- Defaults keep the behaviour from before the rows existed: visual-qa, ds-compare and persona critique on the economy model, everything else on the thread's own model.

## When the pick is made

Once, when the thread or run starts (`/__run`, a node run, a Caretaker run), never later: a model switch inside a running thread throws its prompt cache away. A Plan thread that turns into a Normal one keeps the model it started on. Each split thread decides for its own brief. A model chosen in the composer for that chat (`modelChosen` on the spawn) is never replaced, and neither is a per-orchestrator or per-subagent model override.

The pick is recorded on the thread's spawned banner as `modelPolicy` (`part`, `choice`, `tier`, `why`, `model`).

## Auto

`model_policy.auto_tier` asks the typed judge two questions about the request (the first message, read as the Auto chat mode reads it): does it need careful reasoning (a new build, a change across screens, an unknown bug, conflicting rules), and is it small and plain. Careful reasoning picks strong, small and plain picks light, anything else mid. A runtime with no mid model set runs mid picks on the thread's own model. No judge, a failed call or a missing answer keeps the thread's own model: Auto never makes a thread weaker on a guess.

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

Stored in the context-and-cost config as `modelPolicy` (`{part: tier}`, only the rows changed from their default) and `midModels` (`{runtime: model id or ""}`). Tests: `editor/tests/test_model_policy.py`, `editor/tests/test-model-policy-settings.cjs`.

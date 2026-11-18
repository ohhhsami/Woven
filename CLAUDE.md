# Editor development notes (Claude Code)

Project-agent protocol lives in [AGENTS.md](AGENTS.md); this file is for sessions editing the editor itself (`editor/app.js`, `editor/styles.css`, `editor/tools/`, `editor/serve.py`).

> **Never use em dashes.** Same rule as AGENTS.md: no U+2014 or U+2013 anywhere you write. A plain hyphen "-" is the only dash.

> **Never name a real project in this repo.** This repo is public. The projects in the active workspace are client work: never write their names, slugs, design-system ids, page or file names, personas, roles, screen copy or domain terms into code, comments, tests, fixtures, docs or commit messages. When an incident on a live project motivates a change, describe the mechanism ("a 26-page prototype", "a long form page"), never the project. Fixtures use neutral placeholders (`sample-portal`, `sample`, `Program Manager`). A local commit hook rejects known client terms; never bypass it with `--no-verify`.

> **No plans, studies or history in the repo.** `docs/features/` holds reference for how a shipped feature works now. Plans, phase lists, open questions, rollout notes, verification logs, incident write-ups and research studies stay out of the repo (chat, or a gitignored scratch file). When a feature ships, update its reference doc and delete the plan, never append a log.

## Preamble checklist rule

Every `## ` section of the capabilities preamble (`editor/kinds/capabilities.py`), every `### ` part of it, and every bold-titled block of its App capabilities and visual-verification sections has a row in `editor/kinds/preamble_checklist.py`: `ALWAYS`, or a question the typed judge asks before a spawn to decide whether that part is loaded (`docs/features/preamble-pick.md`). When you add, rename or split one, add or update its row in the same change; `editor/tests/test_preamble_pick.py` fails otherwise. Hard rules and role stubs stay `ALWAYS`; how-to procedures go behind a question, so a thread that does not do that work does not carry them.

## Canvas rule: two object families, always

The workflow canvas renders two separate families with PARALLEL code paths:

- **Workflow nodes** - `data.nodes`, DOM roots `[data-node-id]`, one `Workflow*Node` component per kind.
- **Whiteboard items** - `data.wb`, DOM roots `[data-wb-id]`, rendered by `WorkflowWbItem` inside `.workflow-wb-layer`.

Any canvas interaction or visual effect (drag, create/delete, selection, snapping, hover, context menus, animations, micro-fx) MUST be implemented for BOTH families before the change is considered done. History shows the wb side gets forgotten; audit it explicitly.

If one family genuinely cannot support the interaction (e.g. connector ports exist only on nodes), state that explicitly in the change description instead of silently skipping it.

Useful chokepoints that already cover both families: `shiftNodes` / `shiftWbItems` (move), `removeNode` / `removeWbItems` (delete), the id-diff enter-animation effect and the `wfx` micro-fx engine in `app.js` (search `useWorkflowFx`).

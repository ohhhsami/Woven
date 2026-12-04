# Context and cost controls

Open **Settings > Context and cost**. The section uses Woven's existing settings
components, typography, colors, and controls. Its preferences persist through the
daemon and apply across this installation. The context popover retains a quick
compaction control and points here for model settings.

## The context popover

The ring in the chat header opens the popover. On Claude threads it shows
where the context goes, the same categories as Claude Code's own context view:
messages, system prompt (with the Woven preamble), system tools, MCP tools,
custom agents, memory files, skills and MCP server instructions. Each has a
segment in the bar and a row with its tokens and share of the window, then free
space and the deferred tools (not loaded until a tool search asks for them).
Collapsible groups list MCP servers, memory files, the largest agents and
skills, and what the messages are made of (tool results, tool calls, assistant,
user, and per tool). The system prompt group splits the CLI's one figure into
Claude Code's own prompt and the Woven preamble, then the preamble's largest
`##` sections. Claude Code's own prompt is measured once per CLI build and
model (its size depends on the model) by starting the CLI in an empty folder
with no preamble, settings or MCP and reading its figure; that takes about two
seconds and spends no tokens. The rest is the preamble, which the daemon reads
from the run's `--append-system-prompt` argv and shares out by each section's
characters (a heading inside a fenced example such as a `checks` block is not a
section). Until the measurement is in, the preamble is sized from its length.
A section with `###` headings, or failing those bold lead-in paragraphs (how
App capabilities is written), expands to those parts the same way; the
sections past the first ten fold into one row that expands to the rest. A
`###` block placed after a `##` section counts as part of it, as the model
reads it. Message figures are shares, because the CLI counts them
over the whole session transcript, which can exceed the live context. Clicking
the **Context** title hides or shows the breakdown.

The daemon asks the live CLI with a `get_context_usage` control request (local,
under a second) through `GET /__run/<id>/context`, and refreshes its copy at
every turn end so a parked thread still shows its last breakdown. A compact
clears it. The window comes from the CLI's own figure, so 1M sessions no longer
read as over 100% of 200k. Codex, OpenCode and Gemini have no equivalent: their
popover shows the total only. Compact now, auto-compact, the threshold slider
and **Continue the thread afterwards** are unchanged below the breakdown.

## Which task uses which model

| Work | Behavior |
| --- | --- |
| Setup to prototype work | Summary model, with scope, checks, model, and runtime transferred |
| Changing QA settings | Same summary model and state transfer |
| Compaction | Same summary model; messages arriving during generation remain outside its coverage boundary |
| Normal resume | Saved session or replay, without a new summary call |
| Worker briefs and contract prose | Separate writer model, with global default and per-orchestrator overrides; originating orchestrator reviews proposed edits |
| Agent playbooks | Orchestrators retain routing judgment; drawers receive leaf context; art direction loads its current phase |
| Research and creative decisions | Assigned creative model; prose handoffs use the separate writer and reference saved work |
| Art contract assembly | Code fills shared fields and preserves all supplied creative values exactly; no formatting model call |

**Contract and brief writing** is the first group in Context and cost. Choose
Economy preset, Same model as orchestrator, or a registered/custom CLI model. Expand any
Orchestrators card to override the writer for that orchestrator. This does not
change the card's planning/judgment model or the conversation-summary model.
All 20 orchestrator playbooks and their Codex mirrors use this shared role.

The orchestrator records compact decision notes in its existing schema. The
writer receives selected prose fields in a separate tool-free context with low
reasoning. It returns edits, not another copy of the entire contract. The
orchestrator reviews each proposed change before publishing. Unselected values
and rejected edits remain exact; decisions and review evidence stay on disk.
JSON contracts and Markdown briefs are supported. Identical prepare requests
reuse their saved review. Model failures do not publish a contract or silently
switch models. Details: [writer protocol](../agents/contract-writer.md).

**Economy preset** (the persisted `fast` setting) is editable per runtime. Its
migration defaults are Luna for Codex, Haiku for Claude, and the configured
OpenCode default. **Same model as thread** preserves the chosen model. Summary failures
retain the conversation, with no silent switch to a larger model or paid API.
Claude's summary request replaces the coding system prompt, disables tools and
MCP, and isolates every text-only helper from user settings. The Codex request omits
user tool configuration, disables tool features, and uses an ephemeral scratch
session. Inherit mode selects the parent's model while retaining text-only
isolation. Registered model IDs, helper concurrency, persistent transport
previews, and current verification limits are documented in
[model routing and CLI portability](runtime-portability.md).

Summary prose targets 400-700 words for long histories, fewer for short ones.
Each fact should appear once. Tool-call-shaped output is rejected; summary
headings do not certify assistant claims as independently verified results.
No summarizer provides a mathematical guarantee of semantic fidelity. The full
conversation remains in its original event log.

## What is smaller

- Full bound `DESIGN.md` appears once during generation and QA when DS QA is on,
  with no size cutoff. DS QA off omits the full catalog and automatic DS drift
  gate; the DS binding and vocabulary still apply.
- The DS drift gate is one deterministic lint the thread runs itself
  (`ds_lint.py --summary`, one line). The ds-guardian subagent starts only
  when that line shows errors or warns to fix, not for every edit. The lint's
  scope is a choice on the DS guard row of the Checks menu (and Settings >
  Preferences): Changes (only drift the edit added, against the last commit),
  Pages (everything on the touched pages), Prototype (every page), or Auto,
  the default, where the text judge picks one from what the edit changed.
  Auto with no text judge on lints the changes.
- With typed judgment on, a thread or node run starts with only the preamble
  parts and design-system components its first message needs, picked by a
  fixed checklist (`docs/features/preamble-pick.md`). Later messages get the
  parts they need added to the message, never to the system prompt.
- Normal chat uses the smaller existing model, endpoint, and node catalogs.
  Setup retains the routing rules needed for judgment.
- Delegated drawers use leaf context. Orchestrators retain setup context.
  Exact subagent model overrides, prototype scope, and checks survive dispatch
  and resume. A build card no longer changes the prompt tier by itself.
- Transcript replay retains the checkpoint and user messages. Large file bodies
  become paths and fingerprints. Omitted observations are labeled.
- Identical canvas inputs from the same source/version/payload are emitted once.
  Different sources or changed payloads remain separate. Typed outputs share one
  schema per type while retaining every destination ID.
- Art direction has separate plate, finalize, schema, and optional motion files.
  Creative descriptions remain free-form. Approval, crop inspection, typography
  reconciliation, medium commitments, and the final quality gate remain required.
- Contract assembly preserves custom fields, exact tokens, references, and long
  creative descriptions. It checks required decision groups and reference files,
  writes atomically, and rejects stale revisions. Handoffs return paths and hashes
  instead of copying the contract and its consumer instructions.

## References and QA

**Reuse unchanged reference extractions** caches successful image descriptions by
image contents, exact request, provider, model, and options. `refresh: true` forces
new extraction. Disabling reuse bypasses the cache.

Figma workers can reuse task-specific notes through the project-local reference
endpoint after verifying the same immutable file version and node ID. An unknown
revision requires a fresh extraction. This is a worker protocol, not interception
of external MCP traffic. The actual Figma connector was not exercised in this
implementation test. Details: [reference protocol](../agents/context-artifacts.md).

**Concise QA results** executes the same checks, retains failures, skipped and
unknown results, metrics, and frame references, and returns brief passing-case
receipts. The full report and canonical hash are returned as `evidence`. Request
`detail=full` or disable the preference for the complete inline response. Failure
to save a compact report falls back to returning the full result. QA verdicts are
never reused as if a fresh check had run.

Repair briefs carry current failures, evidence, changed files, and acceptance
checks. They report new/resolved findings after repair and keep required final
checks. Creative and QA judgment models are unchanged.

## Saved chats and model input

The chat log keeps the original messages and card events. Replay, compaction,
handoff and side chats read an attributed view of those events. A plan's Execute
card points to the captured manifest revision. A point on a reply resolves by
event number. Images, revised Markdown, approved manifests and QA evidence are
kept under the project's ignored editor/chat-evidence directory. Deleting the
last thread that holds an object releases its file.

Compare the current prompts with an earlier commit using
`python3 editor/tools/measure_chat_context.py --baseline <commit>`.

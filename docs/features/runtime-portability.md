# Model routing and CLI portability

Each runtime runs on the connection that serves it best; the connection is
not a setting. Codex runs on the persistent app-server transport, because only
that takes a message into a running turn. OpenCode and Gemini run their CLI
command, because their persistent transports do not steer a running turn.

## Add models without editing code

Open **Settings > Context and cost > Models and economy presets**. Choose the
runtime and **Add model**, then enter the exact ID accepted by that CLI. For
example, register `gpt-6-astra` under Codex. For Fable, use the exact ID supplied
by the runtime that serves it. Registration does not establish account access
or invent an ID from a display name.

Registered models appear in the agent, assistant, worker override, summary,
and writer pickers. They are marked as CLI models and are not offered as API
models for unrelated media calls. OpenCode IDs retain their `provider/model`
form. Full Claude IDs pass through unchanged instead of being rewritten into
the aliases opus, sonnet, or haiku.

Model pickers load registered and cached runtime models independently of chat.
On opening a picker or returning to the window, installed Codex and OpenCode
runtimes refresh automatically when discovery data is missing or over six hours
old. Concurrent picker mounts share one request. Cached models remain selectable
while discovery runs or if it fails. Discovery does not start a model turn.
Saving context settings preserves discovered models without copying them into
the manual registry or changing the selected model.

**Refresh models** checks immediately using Codex's authenticated `model/list`,
including pagination, or OpenCode's runtime catalog. The OpenCode catalog is not
evidence that this account can access every listed model. Claude has no verified standalone model
listing command in this implementation; manual registration remains available.
Discovery records retain the runtime version, source, and check time.

Every runtime has an editable **Economy model**. `fast` in older settings now
means this preset. Migration defaults retain Haiku for Claude, Luna for Codex,
and the configured OpenCode default. These defaults are ordinary data, not
conditions scattered through execution code. Register a replacement and point
the preset at it, or enter its exact native ID directly.

Summary and writer settings also support **Custom model**. A runtime-qualified
selection explicitly chooses a different CLI, such as `codex:gpt-6-astra` or
`opencode:provider/model`. Unqualified legacy IDs remain accepted. For a custom
name whose runtime cannot be inferred, register it or use the explicit prefix.

The persisted configuration is `~/.test-harness/compact-config.json`. Its public
GET/POST endpoint is `/__compact_config`. Example patch:

```json
{
  "modelCatalog": [
    {"id": "codex:gpt-6-astra", "runtime": "codex", "model": "gpt-6-astra", "label": "Astra"}
  ],
  "economyModels": {"codex": "gpt-5.6-luna"},
  "summaryModel": "fast",
  "contractWriterModel": "inherit"
}
```

`modelCatalog` replaces the whole registered list. Other maps merge the supplied
keys. Registration is capped at 500 entries. Optional `modalities` and `efforts`
are metadata, not proof that a runtime can execute a capability. Removing a
registration does not cancel existing work or rewrite its saved profile.

## Execution profiles and helpers

New runs record the requested selection, native model ID, runtime, transport,
role, and isolation policy. A resolved model is recorded only when the runtime
reports it. A CLI default remains unknown until then. The connection currently
identifies one local CLI per runtime, not a multi-account connection pool.

Delegation precedence is the explicit node/worker/orchestrator override, then
the parent's model and runtime, then installation defaults for an unparented
run. Children do not silently switch to another installed CLI. Normal resume
uses the saved runtime transport. Changing the settings affects new work.

Summary and contract-writing jobs use a separate text-only role regardless of
whether their model is cheap, expensive, custom, or inherited. Claude disables
tools, MCP, and user setting sources; Codex uses an ephemeral scratch session
with tool features and user configuration disabled; OpenCode uses its pure
text agent with tools denied. Available model capability metadata controls
Claude's optional effort flag. Inheritance selects the model, not a tool grant.

These helpers have queued/running/completed/failed events, an execution profile,
duration, and output size. Concurrency is limited per runtime, from 1 to 16.
Stopping their parent cancels queued helpers and terminates active helper
process groups. Unknown token usage or cost remains null. This is not yet a
complete cost ledger for every internal LLM call.

Contract prepare requests include the execution profile and writer prompt
version in their cache identity. Concurrent identical prepares coalesce into
one call. Existing exact-value protection, required review, revision checks,
and atomic publication remain in place.

## Native workers and completion

Run records distinguish parent turn completion, subprocess liveness, and
required worker jobs. A tool result acknowledging a background launch is not
worker completion. Supported signals include Claude task lifecycle events,
Codex collaboration and child-turn notifications, and OpenCode session/task
events. Claude child text retains its parent tool ID and is excluded from the
planner's final synthesized answer.

Woven bridge children and helper jobs are also represented in the parent's job
ledger. Their lifecycle survives JSONL replay. A disconnected runtime leaves
unresolved jobs marked unknown, which blocks success rather than assuming the
children completed. Child sessions receiving a new native turn reopen their
job; delayed completion from an older Codex turn cannot close the new work.

Completion hooks and compaction wait for required jobs. A parent response can
finish first, with its final worker event settling the run later. Stop and
delete traverse same-project logical children as well as native process groups.
A live process is stoppable even when its CLI does not expose writable stdin.

The legacy Codex stderr parser cannot provide the same native-worker evidence
as app-server. OpenCode run mode also lacks a durable background event channel.
Use a persistent transport for native background worker testing. Unknown jobs
require investigation or an explicit stop; they are not silently cleared after
a daemon restart.

An agent can type a `<task-notification>` block into its own reply before the
job has ended, which reads as a false "done". The chat never shows a typed one
(`dropTypedTaskNotices` in `app.js`): a job's status comes only from its job
events, shown in the chat strip's Agents tab.

## Step list

Each CLI keeps its own step list. `run_plan.py` folds it into one `plan` event
that carries the whole list (`{id, subject, activeForm, status}`, status
pending / in_progress / completed / cancelled). `RunState.append` publishes a
new one only when the list changes. A subagent's own list (sidechain) is skipped.

| Runtime | Source |
|---|---|
| Claude | `TaskCreate` / `TaskUpdate`; `TodoWrite` replaces the whole list |
| Codex | app-server `turn/plan/updated` (`update_plan`), emitted by `CodexDriver` |
| Gemini | `write_todos` in headless mode. The ACP driver gets no tool arguments and 0.64.0 sends no ACP `plan` update, so an ACP thread has no step list |
| OpenCode | `todowrite`; on the server transport, `todo.updated` from `OpenCodeDriver` |

The chat strip's Tasks tab shows the latest `plan` event (`extractRunTasks`).
Threads recorded before these events fall back to folding Claude's Task calls.
A cleared step is remembered by number and title, because codex and OpenCode
number every new list from 1. The preamble hard rule "Your step list and
background work" tells every runtime how to keep the list (whole plan with the
first tool call, one step in progress) and never to claim a background job done
before its result arrives.

## Agent contract on CLIs without Task

Claude Code enforces each agent's `tools:` line and the harness hooks itself.
Codex, OpenCode and Gemini start Woven subagents from a shell, so the daemon
holds them to the same contract:

- **Who may dispatch.** An agent whose `tools:` line has no `Task` (or `Agent`)
  is a worker (`agent_catalog.can_dispatch`). `/__dispatch_planner` answers 409
  `refused: nested-dispatch` when the caller is such a worker, when the type
  already runs above the caller, or when the chain already holds
  `PLANNER_MAX_DEPTH` planners (`_nested_dispatch_refusal`). This holds for
  every runtime.
- **What a worker is told.** A worker planner gets `LEAF_WORKER_NOTE` (do the
  job yourself) instead of the dispatch note. A codex worker also runs with
  `features.multi_agent=false`, so codex's own subagents cannot route around
  the rule.
- **How an agent dispatches.** The dispatch notes give
  `editor/tools/woven_dispatch.py <type>` with the brief on stdin through a
  quoted heredoc. The brief needs no JSON or shell escaping. The helper reads
  the stream to `planner-done`, polls `/__dispatch_planner/result` if the
  stream drops (it never sends a second dispatch), and prints only the output.
- **Spec authority.** Codex gets Woven's instructions as
  `-c developer_instructions=...` (`_toml_basic_string`), the way Claude gets
  a system prompt. A planner gets its spec, the runtime note and the live
  context there, and the brief as the only user message. Every other codex
  spawn (chat, node run, fresh-session resume, Caretaker) frames its preamble
  as `HARNESS_PREAMBLE_OPEN ... HARNESS_PREAMBLE_CLOSE` in front of the
  message, and `_spawn_runtime_process` moves that block into the same key.
  A recorded session keeps the instructions it started with, so a
  same-session resume sends only the new message.
- **The user's own codex extras.** Every Woven codex spawn runs with
  `features.plugins`, `features.apps` and `features.computer_use` off, the way
  the codex home leaves out user skills. Woven's own MCP servers, browsing and
  image generation stay on.
- **Economy effort.** An execution profile's `reasoning` (low for economy)
  reaches codex chat, node, planner and resume spawns as
  `-c model_reasoning_effort` (`_codex_effort_args`); it used to reach only
  helper completions.
- **Final answer.** A finished codex turn's `done` status carries the turn's
  last agent message as `result`, as Claude's result frame does (a plan-split
  member's report reads it). A failed turn keeps the error there.
- **Hooks.** Codex runs a hook only once it is trusted. Hooks passed with `-c`,
  and the `bypass_hook_trust` key, are listed but skipped. Woven's codex home
  therefore gets a generated `config.toml` instead of a link to the user's
  (`codex_hooks.ensure_config`): the user's config, one gate hook for
  PreToolUse and PostToolUse (`.claude/hooks/cli-gate.py`), and the
  `hooks.state."<key>".trusted_hash` entries read back from codex's
  `hooks/list`. The hash covers the hook definition, not the script, so editing
  the gate keeps it trusted. The probe reruns only when the generated text
  changes, and any failure leaves the spawn without hooks.
- **The gate.** `cli-gate.py` translates each CLI's tool calls to Claude's
  shape (shell tools to Bash, patches to one Write or Edit per file, file
  writes and edits, image and file reads to Read, a `preview_screenshot` tool
  to the Claude MCP name; Gemini's `BeforeTool` / `AfterTool` events to
  `PreToolUse` / `PostToolUse`). It runs every hook `settings-harness.json` registers for
  that event and tool, so the two runtimes share one list (`guard-task-wait.py`
  is Claude-only and skipped). Planner spawns are marked with `agent_type` so
  they keep subagent rights; node runs are not, matching Claude, where a node
  run is a thread of its own. Two rules come from the spawn env
  (`TH_CAN_DISPATCH=0`: no dispatch; `TH_REPORT_ONLY=1`, no write tool in
  `tools:`: no patches).

**Gemini and OpenCode.** The same contract reaches both through their own
mechanisms:

- **Hooks.** Gemini: Woven's Gemini home settings carry the gate as
  `BeforeTool` / `AfterTool` hooks (`_gemini_hooks`, matchers
  `GEMINI_GATE_BEFORE` / `GEMINI_GATE_AFTER`, timeouts in ms), after any hooks
  the user has. User-scope hooks need no trust. The format is the one
  `gemini hooks migrate --from-claude` writes. OpenCode: the managed config
  loads `editor/opencode/woven-plugin.js` (`OPENCODE_WOVEN_PLUGIN`) instead of
  the user's plugins. Its `tool.execute.before` runs the gate and throws on
  exit 2; `tool.execute.after` appends the gate's block or context to the
  tool output. The plugin reads `WOVEN_CLI_GATE` from the spawn env.
- **Instructions.** `_spawn_runtime_process` moves the framed preamble into
  `.cli-runs/<run id>/instructions.md` (`_cli_run_files`, pruned after 30
  days). Gemini gets a run home (`_gemini_run_home`): links to Woven's Gemini
  home plus a `GEMINI.md` holding the instructions, then the user's own
  global `GEMINI.md`. Gemini puts context files in its system prompt as
  instructions; hook context it marks as read-only data, and
  `GEMINI_SYSTEM_MD` would replace its whole built-in prompt. OpenCode's
  plugin adds the file through `experimental.chat.system.transform`
  (`WOVEN_SYSTEM_FILE`). Neither CLI keeps it in its session, so a resume
  reuses the run's file.
- **Workers.** `cli-gate.py` blocks each CLI's own subagent tools (`task`,
  `invoke_agent`, `codebase_investigator`, `spawn_agent`) when
  `TH_CAN_DISPATCH=0`.
- **User extras.** OpenCode runs with `OPENCODE_DISABLE_CLAUDE_CODE=1` (it
  otherwise reads `~/.claude` CLAUDE.md and skills) and Woven's plugin list.
  Gemini already runs on Woven's own home.
- **Territory transcript.** OpenCode keeps no transcript file, so the plugin
  notes user text and shell commands in `.cli-runs/<run id>/transcript.txt`
  (`WOVEN_TRANSCRIPT_FILE`), which the gate passes as the transcript.
- **Final answer.** `opencode run` and Gemini headless end their only turn
  with the process and sent no turn-end status; `_close_single_shot_turn`
  records `done` (the turn's text as `result`) or `error` at exit, unless the
  turn already has one or the run was stopped on purpose.
- **Economy effort.** `_codex_effort_args` passes OpenCode `--variant <effort>`
  when the profile's model lists that variant (`_opencode_model_variants`,
  read once from `opencode models --verbose`). OpenCode chats pass no model
  today, so this applies only where a model is set. Gemini has no per-run
  effort setting (its thinking level is fixed by the CLI).

Claude planners from `/__dispatch_planner` load the same hooks with
`--settings` (dispatch and resume). `require-visual-delegation.py` treats
`TH_SPAWN_KIND=planner` as a subagent. `_planner_contract_env` stamps the
planner env at dispatch and on every resume.

A canvas node run is held to the agent its node names (`name`, as
orchestrators scaffold it): `_spawn_node_agent(agent_type=...)` gives a worker
the worker note, `features.multi_agent=false` and the contract env
(`_contract_env`, restamped on resume), and `_nested_dispatch_refusal` reads a
node parent's `agent_type`. A node with no registered agent (a user's own
agent node) keeps the dispatch note and every right.

Chats, node runs and planners of every user, live-session guests included,
use Woven's codex home and its hooks. One-shot helpers with tools (the persona
tester, an llm node) match their Claude twin, which loads no `--settings` and
hides slash commands: `_codex_cli_complete` runs them on Woven's codex home
(a guest keeps its own empty one) with hooks, plugins, apps and computer use
off, and sends system text as developer instructions. Text-only helpers keep
`--ignore-user-config`. Tests: `editor/tests/test_codex_contract.py`.

## Connections

`RUNTIME_DRIVER_DEFAULT` in `serve.py` names the connection a new run gets.
`WOVEN_CODEX_DRIVER`, `WOVEN_OPENCODE_DRIVER` or `WOVEN_GEMINI_DRIVER` in the
daemon environment overrides it for new runs. A restricted Codex spawn (a
Caretaker worker) runs the CLI command with its flags intact. Helper calls
(summaries, writers, side chats, personas) run four at once per runtime
(`HELPER_LIMIT`); the rest wait in line.

| Runtime mode | Mid-turn input | Stop | Resume |
| --- | --- | --- | --- |
| Claude stream-json | Native user frame | Process group and child runs | Existing session path |
| Codex exec | Queued until the next turn | Process group and child runs | Existing exec resume path |
| Codex app-server, default | `turn/steer` with the expected turn ID | Interrupt root and native child turns | `thread/resume` |
| OpenCode run, default | Queued until the next turn | Process group and child runs | Existing run resume path |
| OpenCode HTTP | Queued; busy prompts are not treated as steering | Abort root and child sessions | Saved session ID |
| Gemini headless, default | Queued until the next turn | Process group | `--resume <session-id>` |
| Gemini ACP | Held until the running prompt ends, then sent in the same turn (see below) | `session/cancel`, session kept | `session/load` |

The transport is recorded at spawn and retained on resume. The queue's steering
control follows that run's transport, even after the installation setting
changes. An uncertain send is not automatically retried inside a driver.

Codex normalizes structured text, tools, MCP calls, collaboration, usage, and
turn events. OpenCode starts one authenticated loopback server per run and
subscribes before sending a prompt. Its HTTP mode needs an explicit
`provider/model` or a configured default. Root and child sessions share the
same event subscription but keep separate lifecycle state.

The persistent transports retain the existing unattended permission policy. They do not
provide an interactive approval inbox. Unsupported Codex client requests are
answered with an error, and MCP content elicitation is declined with a visible
status. OpenCode handles permission requests with a one-time response. SSE
loss is reported and the owned server is stopped; reconnect/resynchronization
and durable delivery receipts for arbitrary user messages remain future work.

To put new runs back on the CLI command, set
`WOVEN_CODEX_DRIVER=exec` / `WOVEN_OPENCODE_DRIVER=run` /
`WOVEN_GEMINI_DRIVER=headless` before starting the daemon.
Environment overrides take precedence for new runs; saved runs retain their
transport. This implementation did not restart the user's running daemon.

## MCP and preview evidence

Shared MCP definitions translate local commands and remote URLs separately.
Codex receives startup/tool timeouts in seconds; OpenCode receives tool-discovery
timeouts in milliseconds. JSONC parsing preserves URL strings, comments, and
trailing commas. Environment references for remote headers do not embed their
secret values in OpenCode configuration. This follows OpenCode's documented
[config substitution](https://opencode.ai/docs/config/#env-vars) and
[remote MCP options](https://opencode.ai/docs/mcp-servers/#remote).

Codex server ids go into `-c` keys bare (`mcp_servers.<id>.command`): its
`-c` parser keeps quote marks as part of the name, and a server named
`"<id>"` loads but its tools never reach the model. Codex 0.166 prints
"Reading additional input from stdin..." before its banner, and a "tokens
used" count after the reply; `_CodexStderrParser` keeps both out of the
chat. It also prints MCP calls and web searches as one-line events
("mcp: <server>/<tool> started", "(completed)", "web search: <query>"), which
the parser turns into tool calls of their own (`mcp__<server>__<tool>`,
`web_search`) instead of folding them into the previous shell output.

Unsupported transport or policy fields fail explicitly: for example, legacy
SSE for Codex, or per-server tool timeouts and tool filters for OpenCode. OAuth
authentication still belongs to the runtime; this change does not add Woven
OAuth account-management UI. Managed local MCP processes receive project/run
scope and visual-guard settings. Turning off the visual guard no longer leaves
the Codex preview denial enabled by accident.

QA reports keep `renderVerdict` separate from `visualReview`. If requested vision
review is unavailable or inconclusive, successful rendering alone cannot
produce an overall pass. Evidence includes the expectation, reported judge,
frame references, and a before/after hash of the reviewed source directory.
Changes during review make the receipt stale. Hashing currently covers that
directory's regular files, not dependencies outside it or symlink targets.
There is no universal image-capability probe or later receipt-reuse service.

## Restricted spawns

`_spawn_runtime_process(..., restrict={"id", "servers", "off"})` gives a run
only the MCP servers it names and switches off the built-in tools in `off`
(`edit`, `websearch`, `subagents`, `browser`, `images`), on each CLI:

- **Codex:** `--skip-git-repo-check`, the servers in full as `-c mcp_servers.*`
  (Codex refuses an entry that has only an env table), the user's own
  config.toml servers `enabled=false`, `-c features.<x>=false` for plugins
  and apps (they bring Codex's own Chrome, browser, computer use and a few
  hundred app tools), multi_agent, its own browser and computer use,
  image_generation, and `-c web_search="disabled"`. File edits cannot be
  switched off under danger-full-access; that stays a rule in the prompt.
- **OpenCode:** its own `.opencode-config-<id>.json` (the user's global config
  with their servers switched off, only the given servers, and `edit`,
  `websearch` or `task` denied, which `--auto` never approves).
- **Gemini:** its own home `.gemini-home-<id>` (only the given servers,
  `tools.exclude` for write_file, replace, google_web_search), plus
  `--extensions none` and `--allowed-mcp-server-names` naming only its
  servers. It always runs headless (the ACP driver would drop those flags).

Claude spawns say the same with `--disallowedTools` and `--mcp-config`. The
Caretaker uses this for its thread, workers and image checker
(docs/features/catalog-board.md).

## Validation and CLI upgrades

Run the compatibility probe after updating a CLI:

```sh
python3 editor/runtime_probe.py --opencode-server --gemini-acp
```

It checks the installed Claude, OpenCode and Gemini flags, exports and checks
Codex's installed app-server schema, optionally starts a private OpenCode server
to read its HTTP schema, and optionally starts `gemini --acp` in a temp folder to
send `initialize` (protocol version 1, `session/load` support). It sends no
model prompts and creates no sessions.
Missing runtimes are reported separately. This detects missing interfaces;
it does not prove behavioral compatibility or automatically gate production
runs by version.

Automated regression coverage includes opaque IDs, inheritance, helper routing,
background launch acknowledgements, late completion, restarted children,
process-tree stopping, MCP translation, structured event replay, ambiguous
steering delivery, review provenance, and concurrent writer preparation.
Browser tests exercise economy, transport, registration, and writer controls,
plus automatic discovery across seven pickers with empty, fresh, stale, and
failed discovery states. They also cover preference saves and picker remounts.

```sh
python3 -m unittest discover -s editor/tests -p 'test_*.py'
node editor/tests/test-context-policy.cjs
node editor/tests/test-runtime-settings.cjs
node editor/tests/test-runtime-model-catalog.cjs
editor/check-compat.sh
node --check editor/app.js
git diff --check
```

For the wider pytest suite, `test_image_providers.py` and `test_hosted_delta.py`
are standalone scripts whose main functions install their fixtures. Run those
with Python directly, and exclude them from pytest collection.

## Gemini CLI runtime

Pick **Gemini CLI default** (or a Gemini model) as the agent model and chat, node
runs, planners, summaries and persona critiques run on `gemini`.

- **Spawn:** `gemini --output-format stream-json --approval-mode yolo
  [--model m] --include-directories <temp dir> --prompt=<preamble + task>`.
  `_spawn_runtime_process` turns the trailing positional every call site
  appends into `--prompt=` (a bare positional starts the interactive UI) and
  forces stdin to `/dev/null` (piped stdin is read as prompt text).
- **Environment:** `GEMINI_CLI_TRUST_WORKSPACE=true` (headless refuses an
  untrusted folder), `GEMINI_CLI_NO_RELAUNCH=true` (no child re-exec that a
  Stop would orphan), and `GEMINI_CLI_SYSTEM_DEFAULTS_PATH` pointing at the
  managed `.gemini-system-defaults.json`.
- **MCP:** that file carries the shared servers. System defaults are the lowest
  settings scope and `mcpServers` shallow-merge, so a user's server of the same
  name wins and nothing is written to `~/.gemini`. Stdio servers inherit the
  CLI's environment (secret-looking names redacted), so `TH_VISUAL_DENY`
  reaches them per spawn. Header env references are allow-listed in
  `security.environmentVariableRedaction.allowed`. The shell inactivity timeout
  is raised to 30 minutes for the planner bridge's SSE stream.
- **Workspace:** the install root is NOT an include directory, because Gemini's
  include directories are writable. A short runtime note tells the model to read
  protocol files with the shell tool.
- **Output:** `_GeminiStreamParser` maps `init / message / tool_use /
  tool_result / error / result` to the normalised events and renames built-in
  tools to the Claude names (`write_file` to Write, `replace` to Edit, ...). A
  `result` with status `error` exits 0 in the CLI; Woven records it as a failed
  run. Session token totals are kept out of the context gauge.
- **Resume:** real `--resume <session-id>` when
  `~/.gemini/tmp/*/chats/session-*-<id8>.jsonl` exists, transcript rebuild
  otherwise. `WOVEN_GEMINI_RESUME=off` forces the rebuild.
- **Auth:** Google sign-in (`~/.gemini/oauth_creds.json`), the CLI's own env
  keys, or, when the CLI has no auth at all, the Gemini key saved in Woven.
- **Models:** no list command exists. `/__models/refresh` serves the CLI's
  aliases (`gemini:pro`, `gemini:flash`, `gemini:flash-lite`, `gemini:auto`);
  exact IDs can be registered under the gemini runtime.
- **Text helper:** `_gemini_text_complete` isolates with a temporary SYSTEM
  settings file (`tools.core` matching nothing, no context files),
  `--allowed-mcp-server-names` naming no server, and `GEMINI_SYSTEM_MD` as the
  whole system prompt. Images attach as `@file`.
- **Persistent connection:** set `WOVEN_GEMINI_DRIVER=acp`; `WOVEN_GEMINI_DRIVER=headless` is the kill switch.
  `runtime_drivers.GeminiAcpDriver` runs `gemini --acp --approval-mode yolo
  [--model m] --include-directories <temp dir>` (same env and managed settings)
  and speaks Agent Client Protocol, JSON-RPC 2.0 over stdio, verified against
  the 0.64.0 source: `initialize`, `session/new` or `session/load`,
  `session/prompt`, the `session/cancel` notification, `session/update`
  notifications and `session/request_permission`. It never calls
  `authenticate`, which writes the chosen method into `~/.gemini/settings.json`.
- **Steering waits for the running prompt.** ACP has no steer method, and
  nothing can enter a prompt in flight: a second `session/prompt` aborts it,
  and an abort that lands while a model call streams rolls Gemini's history
  back to before that prompt, its words and every tool round with it
  (`GeminiChat.sendMessageStream`, seen on the real 0.64.0 CLI on 2026-10-19:
  an earlier redirect build erased the task it steered). An abort while a tool
  runs kills the tool. So the driver holds a steer until the running prompt
  ends and sends it, joined with any other held steers, as the next prompt of
  the same turn: the run sees one turn end, but the model reads the steer
  after its current answer, not at the next tool boundary as with Claude or
  Codex. Gemini's own interactive steering (`experimental.modelSteering`,
  hints added to the next tool responses) is not reachable over ACP. Stop
  drops a held steer and reports it.
- **Stop and resume:** Stop sends `session/cancel` and keeps the process and
  session, so the next message continues the conversation. A cancel that
  lands with no tool running hits a model call, and Gemini drops that prompt
  from its history, so the driver restates the
  stopped request at the top of the next prompt; work done on it is not
  restated, though files it changed stay changed. A cancel during a tool
  keeps the prompt and answers the killed call as interrupted. Resume loads the
  recorded session with `session/load` when its chat file exists (same check
  as headless, `WOVEN_GEMINI_RESUME=off` forces a rebuild) and drops the
  history the CLI replays after loading. `session/load` needs an auth method
  in settings; when the Gemini key saved in Woven stands in for a CLI with no
  sign-in, the spawn uses `.gemini-system-defaults-gemini-api-key.json`, which
  adds `security.auth.selectedType` at the lowest settings scope.
- **Events:** text and thought chunks, tool calls (renamed like headless from
  the `<tool>__<id>` call id, with `file_path` from the call's locations, since
  ACP sends no arguments), per-call `usage_update` as the context gauge's
  `input_tokens`, and per-turn totals under `usage.gemini`. Permission requests
  are answered with the allow-once option, never an `*_and_save` option that
  would persist into the user's Gemini policy.
- **Model id:** `models.currentModelId` is the alias the run was started
  with (`flash-lite`); the resolved model only appears per turn in the
  prompt result's `_meta.quota.model_usage`. Every `gemini --acp` start
  records an extra stub chat file (also on `session/load`).
- **Not supported:** ACP model listing, subscription usage rows and hooks.

Ramble's live voice partner can also run on the **Gemini Live API**
(`editor/ramble-live-gemini.js`): pick **Gemini voice** in Ramble's Controls
(Ramble opens from the wave icon left of Send in the chat composer).
`POST /__voice/gemini/session` mints a single-use ephemeral token from the
Gemini key; the page opens the Live WebSocket with it, streams 16 kHz PCM from
an AudioWorklet, plays the 24 kHz reply, runs the same tools, shows canvas
snapshots as video frames, and resumes the session across `goAway`.

**ChatGPT plan voice** (`editor/ramble-live-codex.js` + `editor/voice_codex.py`)
runs the same partner on the user's ChatGPT plan through Codex, with no API
key. It needs Codex signed in with ChatGPT (an API-key sign-in is refused with
a pointer to OpenAI voice). The page makes the WebRTC offer and posts it to
`POST /__voice/codex/session`; the daemon starts `codex app-server` in Woven's
codex home and opens an ephemeral thread (never listed in the ChatGPT app, no
environments, read-only, the board rules as its base instructions and Ramble's
tools as `dynamicTools`). It then calls `thread/realtime/start` with protocol
`v3` and the `webrtc` transport, and returns the SDP answer. Only v3 works on a
ChatGPT plan. Audio and the data channel then run straight between the page
and OpenAI.

v3 gives the voice model no function tools, and its instructions are fixed
when the call opens. The voice model hands each request to the client
("delegation"), and Codex runs a turn on the thread. Each tool call
(`item/tool/call`) reaches the page through `GET /__voice/codex/events`
(long-poll), runs on the canvas, and goes back with
`POST /__voice/codex/tool_result`. A result image is passed to Codex as an
image. A board action therefore waits for a Codex turn, about 2-4 s on the
account's default model at low effort, against under a second on the API
engines. The data channel carries only captions (`input_transcript.added`,
`output_transcript.added`, `turn.created`, `turn.done`). Typed turns and
barge-in events are not available. Late facts (the prototype list) reach the
thread with `POST /__voice/codex/context` (`thread/inject_items`). A session
whose page stops polling for 45 s is stopped, and so is every session when
the daemon exits.

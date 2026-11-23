# Agent avatar activity

The diamond avatar on a working node shows what its thread does. Its face plays a set of drawings for the kind of work, and one small diamond trails it for each subagent the thread has dispatched. The card above it is a separate feature: [agent-writing-preview.md](agent-writing-preview.md).

## Kinds

The daemon names the kind; the canvas has one set of drawings per kind. The names are the whole contract (`KINDS` and `AGENT_KINDS` in `editor/run_activity.py`, `AAB_ANIMS` in `editor/app.js`).

What the thread itself does (`tool_kind`):

| Kind | When | Drawings |
| --- | --- | --- |
| `think` | thinking, or reading a tool's answer | bouncing dots, eyes with thought bubbles, orbit |
| `talk` | writing its reply | lines being typed, talking face |
| `read` | Read, Skill | page with a moving line, scanning eyes |
| `search` | Grep, Glob, LS, ToolSearch | magnifier over dots, a row with a hit |
| `write` | Write, Edit, MultiEdit, NotebookEdit | code brackets, pencil |
| `shell` | Bash and its output tools | prompt, scrolling log, spinner |
| `web` | WebFetch, WebSearch, a Bash `curl` or `wget` | globe, signal |
| `look` | a screenshot or page-inspection tool, Read of an image | eye that follows a magnifier, viewfinder, blinking eye |
| `delegate` | Agent, Task, TaskOutput | diamonds in orbit, dots sent out |
| `plan` | TodoWrite, plan mode, AskUserQuestion | checklist, graph |
| `other`, empty | any other tool, no report | the avatar's own cycle (bars, squares, face, glyphs) |

What a subagent is for (`agent_kind`, by its type name; first rule wins):

| Kind | Agent types | Drawings |
| --- | --- | --- |
| `look` | visual-verifier, visual-qa | eye that follows a magnifier, viewfinder, blinking eye |
| `ds` | ds-guardian, ds-compare | shield with a check, two swatches compared |
| `judge` | the lenses, reviewers, proposers | balance, rating |
| `research` | research agents, Explore, the Caretaker workers, web-fetch | radar, globe, magnifier |
| `orchestrate` | every orchestrator, Plan | tree, checklist, dots sent out |
| `sound` | sound, voice, audio and microphone agents | level bars, speaker |
| `image` | raster, photography, illustration, concept frames, compositions | picture, pixels that develop |
| `vector` | vector-icon, vector-mark, typography | curve with handles, traced outline |
| `three-d` | 3d, shader, particle, scene and material agents | wire cube, swarm |
| `motion` | motion, lottie, video, polish and interaction agents | play with film ticks, bouncing ball |
| `build` | other authors, builders, composers | code brackets, bricks, pencil |
| `other` | any other type | the set of the tool it runs now, else a row of squares and bars |

Each set holds two or three drawings that take turns (`AAB_ANIM_TURN`, 3.2 s each). A turn, and a change of kind, opens with a short pop. A new kind waits until the shown one has had 0.9 s, so a burst of short tool calls does not flicker.

## How it knows

`run_activity.py` folds a run's events into `{ kind, subs }`:

- `feed` takes each normalised agent event (`RunState.append`, every runtime): a tool call sets the kind, its answer sets `think`, reply text sets `talk`, the end of the turn clears it. A dispatch call adds a subagent `{ id, type, kind, act }`. An event that carries `parentToolUseId` is a subagent's: it sets that subagent's `act` (the kind of the tool it runs), never the thread's kind.
- `stream` takes the partial frames of the Claude CLI: the start of a thinking, text or tool block sets the kind before the complete message arrives.
- `view` is what the canvas gets. A subagent is live while its job is (`run_jobs`: a backgrounded one answers at once and keeps working), or, with no job record, until its call answers.

A change is pushed to the project's canvases (`agent-activity` on `/__workflow/events`) and reported by `GET /__runs` for a live run as `activity`.

## The canvas

The push (`wfActivityPush`) and the `/__runs` poll (`wfActivityPublish`) fill `_wfRunActs`, by run. `WorkflowAgentBadgeLayer` gives each avatar the activity of its thread (key `run:<runId>`). An avatar no thread accounts for takes the one live thread's, when the project has exactly one and no avatar is that thread's own.

`WorkflowAgentBadge` reads it in its frame loop:

- **Face.** `drawFace` plays the set of the shown kind (`aabDrawAnim`), clipped to the face. A kind with no set plays the avatar's own cycle. The farewell face is unchanged.
- **Small avatars.** One `.aab-mini` per subagent, five at most. They form a chain: the first keeps a gap from the avatar, each next one from the one before, eased, so they trail it and bunch up when it rests. A dashed link joins them on the front canvas. Each face is the same drawing code, scaled down. One that is done leaves with a small burst; they all leave when the turn ends.

Under reduced motion no frame loop runs: the small avatars are parked in a row beside the parked avatar, each with one still drawing.

The avatar exists on workflow nodes only. Whiteboard items have no avatar, so they have no small avatars either.

## Follow mode

A click on the diamond makes the board's view follow that avatar (`wfFollowSet`, one avatar at a time, by its key). The diamond's `.aab-hit` is the only part of the avatar that takes the pointer; the press does not reach the board, so it selects nothing and starts no marquee.

- **Camera.** The avatar's frame loop moves the view (`stepFollow`) through `camera.panTo` of `useEndlessCanvas`: the transform is written at once and state catches up when the motion settles, as a wheel pan does. It first brings the avatar to the middle of the view, then moves only when the avatar leaves a window around the middle (`CAM_WIN`), so the board does not sway with each of its steps but goes with it from node to node.
- **Shown.** The outer diamond is a full line with a second one around it (`.is-following`), and the avatar says "Follow me" when it starts.
- **Stops.** A second click, Escape, a wheel or drag move of the view, any other move of the view (zoom to a node, the minimap), and the end of the avatar's turn.

Under reduced motion the view goes to the parked avatar in one step, and again when its node moves.

Whiteboard items have no avatar, so there is nothing to follow there.

## Tests

- `editor/tests/test_run_activity.py`: tool and agent kinds (every shipped agent type has a known kind, few fall to `other`), the fold, the partial frames, a backgrounded subagent.
- `editor/tests/test-agent-avatar-activity.cjs`: on the real canvas, every drawing of every set draws inside the face, the face follows the kind, three subagents are three small avatars with their sets that trail the avatar, one leaves, an unknown kind falls back, follow mode (a click follows, the avatar stays in the middle part of the view, each way to stop it), the turn's end, reduced motion.

# Agent writing preview

While an agent works on a node, the yellow diamond avatar on that node shows a small card above it with the elements the agent is writing: a heading, a button, a field, a picture. The user sees what kind of thing is being built before the page reloads.

## What is shown

- One row per element of the write the agent is making, added one at a time, the last five kept. Each row has the tag name and a placeholder drawn as its kind: heading (its words, or a thick bar), button (a filled block with its label), field (an outlined box), check box, picture (a box with a diagonal), text (its words, or two lines), container (a dashed outline).
- A last row for the element being typed now: its tag name and a shimmer in the shape of its kind, so a button reads as a button before it is finished. When nothing is known yet it is a plain shimmer, with the count of elements still to show.
- A file that is not HTML shows one chip with its kind (`css`, `js`). Markup built inside a script is read as elements.
- The file name on top.

The card leaves when the turn ends.

## How it knows

`editor/write_outline.py` turns the new text of a `Write`, `Edit` or `MultiEdit` call into an ordered list of `[tag, hint]` pairs: `hint` is an input's type, or the first words of a heading, button, link or label. Scripts, styles, comments, document plumbing and inline text runs are left out.

There are two sources.

- **While the model types (Claude runtime).** The CLI is started with `--include-partial-messages`, so it also prints `stream_event` frames: the tool input arrives as pieces of JSON text. `stream_feed` keeps the pieces per tool call, and at most every 0.25 s reads the file path and the text so far out of them (an escape cut in the middle is trimmed) and outlines it. An element whose tag is still open, or whose words still run to the end of the text, is not listed: it is named in `partial`. The reader loop in `serve.py` (`_drain_stdout_body`) consumes these frames itself. They never become run events, so the chat and the chat file are unchanged.
- **The complete call (every runtime).** `outline()` on the `tool_use` event, where `touched_paths` is filled.

Both go through `_run_writing_set`, which stores `state.writing = { path, toolUseId, id, tags, n, partial }`. One write keeps one `id` from its first typed piece to the complete call; `n` counts its elements and `tags` holds the last 80. It is pushed to the project's canvases on the event stream (`agent-writing` on `/__workflow/events`) and reported by `GET /__runs` for a live run as `writing`.

On the other runtimes the card replays a write just after it lands, and only the shimmer row moves between writes.

## The canvas

The pushed event (`wfWritingPush`) and the `/__runs` poll in `useWorkflowWorkingPaths` (`wfWritingPublish`) fill one list and fire `th:agent-writing`. The poll also covers a reconnect and ends the card when the turn ends. `WorkflowAgentBadgeLayer` picks the write for each working node with `workflowNodeWriting`: the node's own file, a design system's folder, or a prototype frame. A page write shows on the frame that is on that page; when no frame is, it shows on every frame of the prototype. A section shows the newest write of the nodes inside it.

`AabBuild` draws the card inside the avatar's floater, so it follows the avatar and keeps a constant size on screen. For one write id it queues only the elements it has not queued yet, and shows a backlog faster. It is CSS only: no frame loop, and no motion under reduced motion.

The avatar exists on workflow nodes only. Whiteboard items have no avatar, so they have no card.

## Tests

- `editor/tests/test_write_outline.py`: the outline, the partial frames (growth, the half-typed element, cut escapes, throttle), and the daemon's write record.
- `editor/tests/test-updated-screens.cjs`: the card on the real canvas during a scripted run, with a growing write and a pushed update.

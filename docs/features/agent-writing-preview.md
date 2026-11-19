# Agent writing preview

While an agent works on a node, the yellow diamond avatar on that node shows a small card above it with the elements the agent is writing: a heading, a button, a field, a picture. The user sees what kind of thing is being built before the page reloads.

## What is shown

- **The real markup.** For a page, the card draws the elements themselves, with the page's own styles: the element being written and the one before it, never smaller than half size. The view, and the card around it, are as big as what those two elements draw: a block that holds two words is not shown with the empty rest of its row. A block wider than the card is cut at the right.
- **The element being typed.** Under the view, a row names the element that is half typed (its tag is open, or its label is not finished) with a shimmer in the shape of its kind.
- **Placeholders, when there is no markup to draw.** A file that is not a page (`css`, `js`), or a write that reached the canvas only through the poll: two rows, the element before the current one and the current one, each a placeholder of its kind (heading, button, field, check box, picture, text, container).
- The file name on top. A script is read from the rendered page once it lands (below), and the file name gets ", rendered".

The card stays level whatever the avatar's lean, and leaves when the turn ends. The avatar and its card are in front of every node and whiteboard item (the avatar layer sits above the board's paint ladder); only the tether line is behind the nodes.

## How it knows

`editor/write_outline.py` turns the new text of a `Write`, `Edit` or `MultiEdit` call into an ordered list of `[tag, hint]` pairs: `hint` is an input's type, or the first words of a heading, button, link or label. Scripts, styles, comments, document plumbing and inline text runs are left out.

There are two sources.

- **While the model types (Claude runtime).** The CLI is started with `--include-partial-messages`, so it also prints `stream_event` frames: the tool input arrives as pieces of JSON text. `stream_feed` keeps the pieces per tool call, and at most every 0.25 s reads the file path and the text so far out of them (an escape cut in the middle is trimmed) and outlines it. An element whose tag is still open, or whose words still run to the end of the text, is not listed: it is named in `partial`. The reader loop in `serve.py` (`_drain_stdout_body`) consumes these frames itself. They never become run events, so the chat and the chat file are unchanged.
- **The complete call (every runtime).** `outline()` on the `tool_use` event, where `touched_paths` is filled.

`preview()` cuts the real markup out of the same text: the page's style tags and stylesheet links (`head`), the class of its body, and the end of the body (the last 12,000 characters, with the open tags of their ancestors put back in front, so classes and layout still apply). Scripts and comments are removed, and a tag that is still being typed is left out. An edit is a fragment and has no head.

Both go through `_run_writing_set`, which stores `state.writing = { path, toolUseId, id, tags, n, partial }`. One write keeps one `id` from its first typed piece to the complete call; `n` counts its elements and `tags` holds the last 80. It is pushed to the project's canvases on the event stream (`agent-writing` on `/__workflow/events`) together with the markup, and reported by `GET /__runs` for a live run as `writing`. The markup rides the push only: it is not stored on the run and not on `/__runs`, which is polled.

On the other runtimes the card replays a write just after it lands, and only the shimmer row moves between writes.

## Scripts: the rendered reading

A script's source says little about the elements it builds (a render function, `createElement`, a framework). Only the browser knows, and half-typed code cannot run. So for a script file under `source/` the card waits for the write to land, then reads the page after it ran (`wfRender*` in `editor/app.js`):

1. **Before.** When the write starts (`wfRenderWatch`, on the first report of a new write id), the screens of that prototype are loaded once each in a hidden frame and outlined from the real DOM (`wfRenderOutline`, `wfDomOutline`). The file on disk is still the old one while the model types. The screens are where the board's frames of that prototype are pinned, with their query, hash and steps (two at most), else the index page.
2. **After.** When the file changes on disk (`th:asset-refresh` names it, `wfRenderOnAssets`), the same screens are read again.
3. **What is new.** `wfOutlineNew` keeps the elements of the second reading that the first does not account for (by tag, label, id and class). That list replaces the write's entry for the card, with the markup to draw (`wfRenderHtml`): the first new element and the new siblings after it, inside the open tags of their ancestors, with the page's styles. No new element: the card is left as it was.

Each reading is kept as the next write's "before". A change to any other file of the prototype drops the kept readings. The hidden frame is 1280 by 800, off screen, its media muted, and removed after the reading.

On a runtime that reports a write only when it is complete, the "before" reading can be too late to see the old page; then nothing is shown as new.

## The canvas

The pushed event (`wfWritingPush`) and the `/__runs` poll in `useWorkflowWorkingPaths` (`wfWritingPublish`) fill one list and fire `th:agent-writing`. The poll also covers a reconnect and ends the card when the turn ends. `WorkflowAgentBadgeLayer` picks the write for each working node with `workflowNodeWriting`: the node's own file, a design system's folder, or a prototype frame. A page write shows on the frame that is on that page; when no frame is, it shows on every frame of the prototype. A section shows the newest write of the nodes inside it.

`AabBuild` draws the card inside the avatar's floater, so it follows the avatar and keeps a constant size on screen; the avatar's frame loop writes its lean to `--aab-lean` and the card turns back by it. With markup it shows `AabLive`: a page-wide frame that runs no script (`sandbox` without scripts), filled once with a doctype and the page's styles, whose body is replaced in place on every update so the view does not blink. The view is moved and scaled onto the last drawn element and its previous sibling. A fragment without styles takes them from the page on disk (`aabPageHead`). Without markup it shows the placeholder rows: for one write id it queues only the elements it has not queued yet, and shows a backlog faster.

The avatar exists on workflow nodes only. Whiteboard items have no avatar, so they have no card.

## Tests

- `editor/tests/test_write_outline.py`: the outline, the markup preview, the partial frames (growth, the half-typed element, cut escapes, throttle), and the daemon's write record.
- `editor/tests/test-updated-screens.cjs`: the card on the real canvas during a scripted run, with a growing write, a pushed update whose markup is drawn with its styles, and a script write read from the rendered page.

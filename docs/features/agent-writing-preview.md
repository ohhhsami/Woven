# Agent writing preview

While an agent works on a node, the yellow diamond avatar on that node shows a small card above it with the elements the agent is writing: a heading, a button, a field, a picture. The user sees what kind of thing is being built before the page reloads.

## What is shown

- One row per element of the agent's last file write, added one at a time, the last five kept. Each row has the tag name and a placeholder drawn as its kind: heading (its words, or a thick bar), button (a filled block with its label), field (an outlined box), check box, picture (a box with a diagonal), text (its words, or two lines), container (a dashed outline).
- A file that is not HTML shows one chip with its kind (`css`, `js`). Markup built inside a script is read as elements.
- A shimmer row under the rows for as long as the agent is at work: what comes next is not known yet. It carries the count of elements still to show.
- The file name on top.

The card leaves when the turn ends.

## How it knows

The daemon sees a `Write`, `Edit` or `MultiEdit` call when the call is complete, not while the model types it. `editor/write_outline.py` turns the call's new text into an ordered list of `[tag, hint]` pairs (at most 80): `hint` is an input's type, or the first words of a heading, button, link or label. Scripts, styles, comments, document plumbing and inline text runs are left out. `serve.py` stores it on the run next to `touched_paths`, and `GET /__runs` reports it for a live run as `writing = { path, seq, tags }`.

So the card replays a write just after it lands, at a pace set by its length (a long write goes faster). Between writes only the shimmer row moves.

## The canvas

`useWorkflowWorkingPaths` publishes the live runs' `writing` through `wfWritingPublish` (event `th:agent-writing`). `WorkflowAgentBadgeLayer` picks the write for each working node with `workflowNodeWriting`: the node's own file, a design system's folder, or a prototype frame. A page write shows on the frame that is on that page; when no frame is, it shows on every frame of the prototype. A section shows the newest write of the nodes inside it.

`AabBuild` draws the card inside the avatar's floater, so it follows the avatar and keeps a constant size on screen. It is CSS only: no frame loop, and no motion under reduced motion.

The avatar exists on workflow nodes only. Whiteboard items have no avatar, so they have no card.

## Tests

- `editor/tests/test_write_outline.py`: the outline.
- `editor/tests/test-updated-screens.cjs`: the card on the real canvas during a scripted run.

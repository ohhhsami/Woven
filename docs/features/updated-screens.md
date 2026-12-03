# Updated screens

When a chat turn changes what a prototype page shows, the user sees the result where they are: the frame on that page refreshes in place, each changed screen that no frame shows gets its own frame on the canvas, in one section per turn, and the chat has a button per screen that opens it in Preview. Frames and buttons open the screen in the state that shows the change. A turn the user started from Preview adds nothing to the canvas.

## The block the agent writes

A reply that changed a page under `source/` ends with one block (preamble part "Screens you changed", `UPDATED_SCREENS_STUB` in `editor/kinds/capabilities.py`, checklist row `builds_now`):

```
<updated-screens>
[{"page": "source/sample-portal/orders.html", "label": "Orders, filter panel open",
  "search": "?role=manager", "hash": "#open",
  "steps": [{"t": "click", "sel": "#filter-toggle"}]}]
</updated-screens>
```

- `page`, `label`: the page file and a few words for the screen and its state.
- `search`, `hash`: the query and hash the page reads.
- `steps`: what to do on a fresh load to reach the state. The shapes are the ones `editor/proto-steps.js` records and replays: `click`, `input`, `select`, `key` (Enter or Escape).

There is no separate data seed. The page builds the state with its own code and data, so records the state needs go into the prototype's own seed data file, and the steps reach them.

## Canvas post-update

Three options decide what the canvas does, in the checks menu of the composer ("After a turn") and in Settings > Preferences. They are a saved preference (`settings.canvasPost`, `loadCanvasPost` / `saveCanvasPost`, kept in step by `th:canvas-post-changed`), not checks: nothing is compiled into a spawn, so changing one never hands a thread off.

- **Canvas post-update** (on by default): a turn started on the canvas adds its changed screens to the canvas. Off: nothing is added.
- **Annotate** (off by default, can only be on while Canvas post-update is on): each added frame gets a box on what changed, a post-it beside it and a line between them.
- **Flow** (off by default, can only be on while Canvas post-update is on): the added frames are laid out in the order a person walks them, with an arrow from the element they press to the screen it opens.

Annotate and Flow need the agent's words, so the agent is asked on each message: the daemon folds `updated_screens.NOTES_MESSAGE` and `FLOW_MESSAGE` into what the agent receives (`canvas_message`, from `_mode_send`, the spawn's first message, a queued message on delivery). The daemon learns the options two ways, as one field: `canvasNotes` is a comma list of `notes` and `flow` (`true` or `1` is `notes` alone, from older clients; `canvas_parts`). The canvas states it on its own `/__runs` poll (`canvasNotes=notes,flow`, `0` for none, kept per project for 20s by `_canvas_notes_mark`, read by `_canvas_notes_live`), which covers every turn no composer starts: a plan's split threads, a card answer, a daemon message. A composer send also carries `canvasNotes` itself (`canvasNotesWanted()` in `triggerRun`, send and enqueue), so a message sent right after an option is switched on does not wait for the next poll. A planning or triage turn is not asked. The agent then gives an entry of its block a `notes` array, at most six. A note is for what the screen does not show: the rule that shows, hides or blocks an element, a check or calculation, who may use it, what it saves or starts elsewhere. A change a person sees by looking gets no note, and an entry with no such logic takes no `notes`:

```
"notes": [{"sel": "#filter-toggle", "text": "Disabled until the list has loaded. The count leaves out filters the role may not use."}]
```

`sel` matches the one element the logic belongs to, in the state the entry names, and is empty for logic with no single element. The daemon keeps `notes` on the screen it reports.

With Flow on, the agent lists the screens in the order a person walks them, adds an unchanged screen when it is the step into or out of a changed one, and gives an entry a `flow` array, at most six, one per way out to another screen of the block:

```
"flow": [{"sel": "#order-submit", "to": 2, "text": "Submit order"}]
```

`to` is the 0-based position of the target in the block, `sel` the one element pressed (empty for a redirect or a timer), `text` the action in a few words. `parse` maps each `to` to the screen it became after dropped and merged entries, and drops edges to a dropped entry or to the screen itself.

## The daemon

`editor/updated_screens.py` folds the block out of a run's events one at a time (`feed`), the same way the gate tracker does: the tail of the main thread's text is kept, a subagent's text is not, and the turn's `done` parses the last block (`parse`). A user message starts a new turn and drops the list. Entries are cleaned: only `source/**.html` pages, no dot files, at most 24 screens and 40 steps each.

`GET /__runs` reports the list per live run as `updatedScreens`, next to `touchedPaths`.

The same fold keeps the address each page was opened at during the turn (`opened`): every tool call, a subagent's too, is scanned for a page path followed by a query or a hash, Woven's own query keys (`project`, `embed`, `run`, `node`) are dropped, and the last address per page wins. `/__runs` reports them as `openedScreens`, `[{path, search, hash}]`, oldest first, where `path` has no leading `source/` and may be only the file name. A check that loads the page (`/__qa/run`, a preview) is what puts an address there.

A page check also says which state the change shows in. `/__qa/run` hands its page, query and `scope.states` to `note_check`: the first scoped state that takes steps (the tab to press, the dialog to open) is kept for the page, with its label, its query and its steps turned into the shapes a pinned frame replays (`click`, `check` as a click, `fill` as `input`, `select`, `key`; a hover has no replay and is left out). That entry carries `steps` and `label` in `openedScreens` and wins over a plain address of the same page.

## The canvas

`useWorkflowWorkingPaths(onTurnEnd)` already polls `/__runs`. It reports each finished turn once, one poll after the run stops being live: `{ runId, turn, title, touched, screens, opened, preview }`. `preview` is true when the user was in Preview or the zoom overlay (`activePreviewSlug`) at the poll that first saw the turn running, so it is read per window, up to one poll (1.5s) after the message was sent. `touched` holds only the paths that turn added and wrote itself. The file watcher gives a changed file to every run mid-turn in the project, whoever wrote it: another thread, a file the user saved, a git operation. A run owns a path (`own_paths`) when it wrote it with a Write or Edit call, or when the watcher saw it change while that run was the only mid-turn run of the project whose turn had made a call that can write (a shell, a patch tool: `_tool_may_write`, `_file_watcher_attribute_to_runs` in `editor/serve.py`). `/__runs` names the paths a run holds and does not own as `watchedPaths`, and they are left out of `touched`. So a turn that only talked adds no frame, and neither thread gets frames for pages changed through a shell while both had shell calls in flight; the screens a reply names in its block are always shown. A run first seen already finished is history and reports nothing. Scratchpad boards take none.

A turn stops here when Canvas post-update is off, or when `preview` is set: the user is looking at the page itself, Preview shows the change, and the chat buttons open the other screens. Otherwise the surface (`turnEndRef` in `WorkflowSurface`):

1. Merges the named screens with any other page the turn wrote (`updatedScreensMerge`). A screen with no query, hash or steps of its own (a page the agent did not name, or named bare) takes the last address the turn opened that page at, with the steps and label of the state its check was scoped to, so a page that reads a record from its query shows the record, on the tab or in the dialog that changed. A written page counts when it is under `source/<slug>/`, is not a dot or underscore path or a `runtime.html`, and, if the agent did not name it, is a whole HTML document.
2. Drops what the board shows (`updatedScreensShown`, `updatedScreensMissing`). A frame shows its live page while it plays, else its pin, else the index page. HTML asset nodes count too. A plain page needs any frame on it. A named state needs a frame pinned to that state (`protoPinView`), so a modal the agent built opens as its own frame even when the page is on the board.
3. Adds the rest (`updatedScreensPlan`), at most 12 per turn: one section node titled "Updated screens: <thread title>", holding rows of up to four frames, on the free space nearest the middle of the part of the board the user is looking at. Sections line up in a grid: when earlier post-update sections exist, the new one takes the free slot nearest the view that shares a column (their left edge, or right of one) and a row (their top, or below one), as long as that slot is within reach of the view; otherwise it starts on a 120-unit world grid. When the canvas is not on screen the section goes beside a frame of the same prototype, else below everything. Each frame is bound to the section (`sec: { sectionId, ox, oy }`), so moving, tidying, locking or removing the section treats them as its contents. Frames copy the size, viewport and design system of that frame and are pinned with `lockedState = { pathname, search, hash, steps }`, so they replay the steps like any pinned frame.

A frame names its screen in its own bar, like every frame: `node.pinLabel = { text, at }` holds the agent's label and the pin it names (`protoPinAt`), and `protoFrameLabel` shows "label (file)" while the frame is still on that pin. After the user walks the frame to another screen the bar shows the plain pin again.

Ids come from the run, the turn and the screen (`nps…` for the section, `npf…` for a frame), so two windows on one board add the same items once. A board with no prototype frame gets nothing: the first-build Preview flow owns that case.

Without Annotate or Flow the feature adds nodes only: a whiteboard item cannot show a page, and the section title and the frame bars carry the words.

### Annotate

With Annotate on, a screen that has notes always gets its own frame in the turn's section, also when another frame shows it: the notes need room beside the frame. The work is in two steps, and every item is a whiteboard item bound to the section (`sec`), so it moves with it.

1. With the frames (`updatedScreensPlan`): one post-it per note in a column right of its frame, each as tall as its text. Rows of the section are as tall as their tallest column, so a long note never runs into the next row.
2. Once the frame has drawn (`annotateFrames` in `WorkflowSurface`): each `sel` is measured on the frame's page, read until two reads agree, and clipped to the part of the page the frame shows. `updatedScreensAnnotate` then re-stacks the post-its in the order of their boxes, top to bottom, and adds an orange box on each element and an elbow line (`route: "elbow"`) from the box to its post-it. Each line turns once, in its own lane of the gutter, so no run is diagonal and lines do not cross. Both ends are bound (`startBind`, `endBind`), so a post-it the user moves keeps its line, which then steps to reach it.

One set of notes per screen: when a later turn changes a screen that an earlier turn's frame shows with notes, or brings notes for it, that older frame leaves with its post-its, boxes and lines, and the screen is added again in the new turn's section (`updatedScreensRetire`, applied in the same write as the add). Only frames this feature added are replaced (`npf` ids, still in their `nps` section, on the pin they were added with), never one the user has wired, locked or detached. A section left with nothing in it goes too; one that holds anything else stays. The removed ids are recorded like any deletion, so the daemon merge does not bring them back.

A note whose element is not found, is out of view, or has no `sel` keeps its post-it, with a line from the frame's edge and no box. So does every note of a frame that never draws (30s). Ids come from the frame and the note (`wpn…`, `wpb…`, `wpl…`), so two windows add each item once.

### Flow

With Flow on, every screen that has a way in or out gets its own frame in the turn's section, also when another frame shows it, and a turn with at least one edge is laid out as a flow (`updatedScreensFlowLayout`) instead of rows: one column per step, a screen's step being how few presses it takes from a screen nothing leads to (the first screen when all are in a loop), and a column lists its screens under the one that leads to them. Columns are 160 units apart. Every arrow's route is fixed there, in section-relative units, so no arrow runs over a frame after it leaves its own:

- to the next column: right out of the frame, up or down in its own lane of the gap, right into the target;
- anything else (back, skipping a column, within one column): up in the gap after the source column to its own lane above the frames (the frames move down one lane per such arrow), along it, and down in the gap before the target column. The outer margins widen when an arrow needs them.

An arrow enters the target's left edge near the top, one slot per arrow in. Once the source frame has drawn (the same measuring loop as Annotate), `updatedScreensFlowLines` adds a blue box on the pressed element and a blue elbow arrow, with the action as its label on the longest run outside the frames (the gap or the top lane). Both ends are bound: the start to the box (or to the frame's right edge when the element is not found or `sel` is empty), the end to the target frame. Ids come from the source frame and the edge (`wfb…`, `wfl…`). When Annotate replaces a frame, its arrows out and every arrow into it go with it. Annotate and Flow can be on together: the notes sit in each frame's cell as usual and the columns are spaced around the cells.

## The chat

`parseQuestionForms` turns the block into an `updscreens` segment (`UPDATED_SCREENS_RE_G`, `parseUpdatedScreens`); a block still streaming is hidden. `UpdatedScreensCard` draws one row per screen with an Open in Preview button, which calls `openInPreview(page, { state })`. In Preview, `ProtoViewerFrame` loads the page with the query and hash and replays the steps. The tab's reload goes back to the plain page.

## Tests

- `editor/tests/test_updated_screens.py`: parse and fold, the notes and flow edges an entry carries, `canvas_parts`.
- `editor/tests/test-updated-screens.cjs`: the real workflow surface with a scripted `/__runs`: rules, the added section and frames, the replayed state, no second add, Preview, a turn started from Preview, Annotate (post-its, boxes on the elements, lines with no diagonal run), a later turn replacing a screen's frame and notes, Flow (columns per step, an arrow per way out ending on its target, no arrow over a frame), Canvas post-update off, and the menu rows.
- `editor/tests/test_chat_modes.py`: a building message asks for notes when Annotate is on and for the flow when Flow is on, a triage message does not. The same for a message with no flag while the canvas states the option.

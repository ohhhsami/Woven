# Shared visual editing

Workflow element editing and the preview edit overlay use the same selection
commands, clipboard, sizing rules, component controls, variables, and per-file
editing session. Normal prototype playback continues to use the authored code.

## Property panels

Both editing surfaces put Layers on the left and Design properties on the right.
Layers supports search, expandable groups, canvas selection, and arrow-key
navigation. Preview reserves space for both panes so they do not cover the page.
Workflow docks them on opposite sides of the selected prototype node. In Canvas
frame Draft mode, both panels follow the individual frame's edges and height,
including when the frame moves or resizes, the canvas zooms, or drafts switch.

The Design panel uses compact controls for dimensions, resizing, layout flow,
alignment, spacing, overflow, appearance, fills, and strokes. Auto layout has a nine-point
alignment control. Size limits, effects, and inherited container typography are
expandable. Plain numbers in spacing fields use pixels. Variables can be bound
beside each property; Add opens the component browser. These controls share the
same commands and sessions in both modes.

If an older daemon returns an HTML error page for an editing endpoint, the UI
explains that the daemon must be restarted. Retry keeps pending edits intact.
Component-library errors stay within the component controls.

Arrow keys use the same movement command in both surfaces. In-flow children of
flex and grid containers move past a neighbor in the pressed direction, using
visual positions (including reversed rows, RTL, and wrapping). Ordinary flow
and absolutely positioned layers nudge by 1 CSS pixel; Shift nudges by 10.
Nudging preserves the original layout footprint, transforms, and anchors.
Focused text fields retain cursor movement, and Layers retains tree navigation.
Blocked moves explain the cause, such as the end of a row, the wrong axis,
explicit CSS ordering, hidden content, or a stylesheet preventing movement.
On the canvas a pick takes the keyboard from the chat composer or the toolbar
button pressed last, so the arrows reach the picked element.

## Moving a layer by dragging

On a canvas frame and in the preview overlay's Select tool, drag the selected
element, or the grip handle at its corner, to a new place. Option-drag (Alt)
moves the element under the pointer when it is not the selection. A line marks a drop between two layers; a box marks a
drop inside an empty frame. Inside a container the drop lands next to the child
nearest the pointer. A drag that leaves the frame can end on a row of the
Layers panel: the top or bottom quarter of a row means before or after it, the
middle means inside. Layers rows drag onto each other the same way, in both
surfaces. Escape cancels a drag.

A move among siblings saves as a reorder and keeps the element. A move into
another parent saves as a delete plus an insert of the same markup; the
element keeps its HTML ids, and the editor gives it new identities. Both
surfaces share one implementation (`installElementDrag`); the handle, the drop
marks and their styles are editor chrome that every serializer strips.

## Components on hover and in Layers

An element counts as a component when it is a linked instance, a pasted
snippet, a component-DS block, or plain markup that copies a library component.
The last is read from the bound design system's `paste/snippets.json` with the
rule `ds_paste.py` uses for hand-built warnings: a family's base classes, best
overlap of the root's classes. A component's hover outline is purple in both
surfaces and other elements stay blue. Layers shows the component icon, and the
Design panel names the family beside the selection actions.

## Editing and saving

Entering edit mode captures the rendered document into an authoring iframe.
Application scripts and animations pause there, so React, timers, and saved
patch observers cannot overwrite text while it is being edited. Navigate the
prototype in playback before entering edit mode to edit another runtime state.

The capture is the screen as it stood, not the page as it first loaded. It
writes into the copy what the markup alone does not carry: typed values, ticked
boxes and chosen options, scroll offsets, modal dialogs and open popovers,
shadow trees, rules added through the CSSOM, a still of each canvas, and how
far each CSS animation had run. An animation that had already ended goes to its
end state, so an entrance animation never holds its first frame.

## Prototype frames on the canvas

A prototype node is a frame pinned to one screen. At rest it shows that screen
as the authoring copy, so a click on the selected frame picks an element to
edit; no mode has to be entered first. HTML assets, browser nodes and drafts
still need selection mode.

Play sits first in the strip of buttons that floats above the selected frame,
with Detach (or Apply and Re-attach on a detached frame), code and share. It
swaps in the running page, starting from the pinned screen, and turns into
Edit (a pencil); the strip stays up for the whole Play, selected or not. Edit
keeps the screen the user reached: the running page is frozen where it stands
as the authoring copy, with no reload, and that screen becomes the frame's pin.
The recorded steps are replayed only on a later fresh load. Play is refused while the frame has unsaved edits. While playing, the
strip also carries New frame, Back, Forward and Home. New frame adds a
prototype node next to this one pinned to the reached screen, so one prototype
can be laid out as several frames, one per screen or use case. On a frame too
narrow for the whole strip, Play, Edit, New frame, Detach and Apply remain.

A frame never shows a blank between two screens. Before a refresh (a page
file changed), Play or Edit replaces the frame's document, `veil()` lays a
still picture of the current screen over the frame (`WovenEdit.ghost`, a
script-free second iframe, class `workflow-node-iframe-ghost`). The picture
turns visible once it has drawn, the swap runs under it, and it fades out when
the new screen has landed: the authoring copy at rest, the replayed page in
Play. A veil that is already up is kept, so a burst of refreshes shows one
fade. A frame the level of detail has hidden gets no veil. The veil is the
`useFrameVeil` hook; an HTML asset node uses it too when its file changes.

Three shortcuts work on the selected frame (or on the one frame that plays):

- The backtick key switches Play and Edit. On other nodes it still toggles
  selection mode, and it does so on a frame too while selection mode is on.
- Shift+click presses the element for real: the pin is loaded as the live
  page, its steps replay, the element is pressed there, and the screen that
  follows is frozen and pinned, with the press as one more step. The strip
  does not flip to Play, and the veil holds the old screen until the result
  has drawn. A frame with unsaved edits does not press.
- Shift+Delete or Shift+Backspace goes back: in Play to the page before, at
  rest to the screen the frame was pinned to before (kept in memory, up to 30
  screens, lost on reload). It never deletes the frame or a picked element.

Keys pressed while the page has the focus are caught by a listener the frame
puts in the page. A key typed in a field is left alone.

The title bar holds the architecture views menu (user flow, information
architecture, timeline and screen flows) and zoom, with the prototype tools.
On a narrow frame the label and the device toggle go first, then that cluster
folds into a More menu. The floating strips clear the title bar at its
on-screen height, which follows the canvas zoom.

A pin is `lockedState = { pathname, hash, search?, steps?, scroll? }`. A screen
with its own address needs only the address. A state reached by using the page
(an open dialog, another tab, a filled form) also stores `steps`: the presses,
typed values, chosen options and Enter or Escape keys recorded since the
playing document loaded. The frame loads the address, replays the steps on the
running page, waits until the page stops changing, and only then takes the
authoring copy. The page's own code builds the state, so its data and logic are
real, and the frame follows later changes to the source. A step whose element
no longer exists stops the replay; the bar then says which step it stopped at.
An address change with no press behind it (Back, Forward) drops the recorded
steps, and the address alone becomes the pin.

Frames in the same state of one file share an edit session. A frame whose pin
has a query, hash or steps has its own, so an edit in one state never repaints
a frame that shows another. Saving one reloads the others from the new source.

### Kept copies

Building a frame's authoring copy means loading the live page, replaying the
pin's steps and waiting for the page to settle. The copy is kept in the
browser (IndexedDB `woven-frame-cache`, `editor/proto-cache.js`), so a canvas
that opens again shows each frame at once and loads no live page.

- Key: the project, the frame's page with its pin (query, hash, steps, scroll)
  and the viewport. Frames in the same state share one kept copy.
- With the copy goes a stamp (modified time and size) of every project file
  the live page loaded: the page, its same-origin resources, and the
  project's component library. `POST /__fs_stamps` returns the stamps of all
  frames on the canvas in one request.
- On mount the frame has no `src` until the look ends. A kept copy whose
  stamps all match is set as `srcdoc` and finished with `WovenEdit.revive`;
  otherwise the live page loads and its copy is kept when
  `WovenEdit.isolate` makes it.
- A copy is not kept when the replay missed a step, when edits did not match
  the page, when it comes from a draft, when the page loaded more files than
  the browser lists, or when it is over 8 MB. A frame with unsaved edits in
  browser storage always loads live.
- A file change reloads only the frames whose copy was built from that file
  (`iframe.__wfCache.deps`). Frames of other pages are left alone. A playing
  frame reloads on any change inside its prototype, as before.
- Play, Stop, a new pin and Detach load the live page as before. The store
  holds 120 copies; the oldest go first.
- A daemon without `/__fs_stamps` keeps nothing: every frame loads live.

### Detached frames

Frames of one page share its edits. Detach (at rest) gives one frame its own
copy of the page to experiment on: `node.detached = { path, from, fromHash,
baseHash }`. The copy is a dot-prefixed sibling of the page,
`.detached-<node id>-<file>`, so relative assets resolve the same and shares
and the file watcher skip it; detaching the same node again overwrites it.
The copy lives only as long as a frame points at it: once none does (Re-attach,
Replace page, the frame deleted from the canvas), the canvas deletes the file
after a short wait. Its saved bytes are kept in memory first, so an undo that
brings the detached frame back writes the copy again. A detached frame whose
copy is missing and cannot be restored goes back to the shared page.
The pin keeps naming the original page, and its steps replay on the copy.
Edits on a detached frame save into the copy. Playing it plays the copy; Edit
keeps the reached screen while it is still the copy, and returns to the copy
if the user walked to another page (New frame keeps that page). The chat's
selection context names the copy as what "this frame" means.

A save on the copy is the save of any page: each edit goes into the copy's
markup where that is safe, and only the rest is replayed. The copy also keeps
an inert record of the edits it wrote (`<script type="application/json"
data-th-written="1">`, with the hash of the markup that save left), so Apply
can still list them. Apply lists the copy's edits, the written ones from that
record and the replayed ones from its edit block, each named by its element.
An edit already in the original is marked and cannot be picked (`detached.applied`
keeps what earlier Applies carried). The picked ones are written to the
original with a revision check, and the frame stays detached for more
experiments. The original never gets a record block. Replace page writes the
whole copy over the original instead, for a copy changed beyond its edit list
(a chat or hand edit, which Apply flags), and re-attaches. Apply warns when the
original changed since the detach. Re-attach drops `detached`; the frame shows
the shared page again and the copy is deleted with its edits.
Detach and Apply are refused while the frame has unsaved edits.

Apply is a worded button in the strip, the frame's next step. It leaves no
replay command on the original for good (`_applyEditsChecked`): each edit goes
into the markup where a save would put it there, with the same running-page
check, and the ones that cannot (a script renders the target, the text comes
from data, an insert or a move) are handed to an agent at once, which writes
them into real source, data and design-system files included, and removes the
block. Replace page and a draft's Apply work the same way; a draft's held
edits ride with its notes in one agent run. With no chat to start, the result
message says how many edits still replay.

A replayed edit runs again on every change to the page, and its selector and
fingerprint only describe the page as it was when the edit was made. So the
replay binds each edit to the element it found, and follows these rules:

- While that element is on the page it is the target. Nothing is looked up
  again.
- When another held edit took the element out (a delete, a replace), the edit
  stays off. It never moves on to the next lookalike.
- When the page drew the region again (the parent is gone, or every sibling it
  had is), the edits apply again in order on the fresh markup.
- A delete runs again on the same node put back, or on a new sibling with the
  target's exact text (`fp.x`). A row the running page adds is left alone.
- An element another edit created is found by its marker or its
  `data-woven-id` only. When the copy is deleted, the merge drops every edit
  made on it or inside it with it.
- A delete carries its own `key`, so two deletes of lookalikes stay two.

A text edit never stands in for child elements. A double-click starts an
inline edit only on an element that holds text of its own, not on a container
whose text all sits in its children. Text beside child elements (a line break,
a bold word, an icon) is saved with its markup (`html` on the text op). Plain
text is written or replayed only on an element with no child elements, or on a
component part. A text edit that leaves the text as it was is dropped at save.

The write into the markup uses the exact text too: where the selector names a
lookalike in the source, only the element with that text is written to. The
replay does the same when the selector names another element than the one
edited (a slide a script made active on load, a lookalike it added first).

### Written, replayed or handed to the agent

A save sorts each edit by what drew its target:

- **Plain markup in the file.** Style, text, delete, insert, replace and move
  are written into the markup (`_bakeOne`, `_bakeMove`): a byte splice proven
  by a parse, then the running-page check. An insert finds its anchor by the
  fingerprint it recorded (`anchorMeta`), or by an HTML id or `data-woven-id`.
  A structural edit is written only when no earlier edit replays on load.
- **Drawn by a script** (React, a render function, data.js, a design-system
  runtime). A delete, replace, move or text edit is kept in the block with
  `agent: true` and does not run on load: a delete of a node React owns
  crashes the app, and a replayed text freezes what the script updates. The
  save starts an agent with them at once (`_agentEditCount`); the page shows
  them once the agent writes them into the source.
- **Still replayed:** style, attribute, stylesheet and script edits; inserts
  (they only add a node the script never knew); and any edit on an element the
  file holds by identity or that a held insert created, since no script owns
  it.

A copy (a detached frame, a draft) replays every held edit: Apply carries them
to the original, where the same sorting runs. Without a browser to parse the
page (`_bakePatchOps` did not run), every held edit replays.

### Frames while the editor writes

While the editor itself writes a page (a save or an Apply, from its first
write to the end of the running-page check; `wfPageWrite`, `wfPageWriteOf`),
each frame of that page is frozen: a cover takes the pointer, a bar runs along
its top edge and a status line says "Saving edits" or "Applying edits".
Detach, Apply and Re-attach are off, and a screen in a frames node offers no
Draft or Send. Play is not frozen. An agent's run freezes no frame: its work
shows as the agent avatar on the node. Whiteboard items show no file and are
never frozen.

### Canvas frame drafts

Draft on a Canvas frames node opens the same authoring editor inside its nested
frame. Layers, Design, Add, components, variables, inline text, clipboard, and
keyboard commands target that draft. The navigation guard recognizes the frozen
authoring document, so it does not reload it while editing.

Each node and frame gets a separate clone beside the source page, preserving
relative asset paths. Clones use raw source bytes without server instrumentation.
Apply first saves that draft's pending commands, then writes its source back with
a revision check. Failed saves or conflicting source writes leave the draft open.
New edits arriving during Apply remain in the draft. Discard and successful Apply
retire the draft's session and recovery data; drafting again starts from the
current source. Returning to the real frame replaces the authoring iframe.

## Clipboard

Copy captures an immutable element snapshot. Paste and Duplicate assign fresh
identities to every descendant, remap HTML IDs and their references, and retain
component links and variable bindings. Each pasted descendant remains editable.
Pasting again does not change the clipboard. Removing an earlier pasted sibling
reconnects the anchors of later copies when commands are saved.

Add and Switch component open as a popup beside the panel their button sits
in; the Layers panel keeps its tab (Layers or Find). Escape or a press outside
closes it, and Add stays open across several inserts.
Add supports Text, Frame, design-system components, and project components.
Insert position is explicit: before, after, or inside the selection. Invalid
HTML nesting is rejected or moved to a valid sibling anchor. Typing fields retain
native text copy/paste; element copy/paste uses the editor's shared clipboard.
Relative media paths are rooted at the source page when copied. Class-based
styling and variable bindings resolve against the destination stylesheet.

## Sizing

| Mode | Behavior |
| --- | --- |
| From stylesheet | No width/height override from the inspector; the page's CSS determines sizing. |
| Fixed | CSS pixels independent of canvas zoom. Stops flex growth and shrinkage on the main axis. |
| Hug | Fits content within available space using `fit-content`. |
| Fill in flex | Shares remaining main-axis space, or stretches on the cross axis. |
| Fill in grid | Stretches in the grid cell. |
| Fill in block | Uses 100 percent of the parent; height requires a defined parent height. |

Fill is unavailable on an axis where the parent explicitly hugs its content.
Minimum and maximum constraints still apply. Auto layout exposes direction,
wrapping, packing, child alignment, gap, and padding. Grid and block behavior
retain CSS semantics. Drag resizing converts dimensions to Fixed using local
CSS pixels, accounting for canvas zoom.
Inline text uses its actual layout dimensions when computed CSS says `auto`.
Inherited sizing is labeled From stylesheet, rather than incorrectly appearing
as Hug. True zero-sized boxes show an explanation, including positioned
children that do not contribute to the parent's intrinsic size.

## Overflow

Overflow sets what a frame does with content past its edges. It sits under
Padding in the Layout section.

| Option | Behavior |
| --- | --- |
| From stylesheet | No override. While nothing is chosen, the label shows what the page's CSS does. |
| Visible | Content can show outside the frame. |
| Crop | Content past the edges is cut and cannot be clicked. A wheel does not move it. |
| Scroll vertically, Scroll horizontally | Scrolls on that axis and crops the other. |
| Scroll both ways | Scrolls on both axes. |

The choice saves as one `overflow` value, so it replaces per-axis stylesheet
rules. A frame that grows with its content has nothing past its edge, so the
panel says so and names the size to set. Inline text has no box to clip. Images,
video, embedded pages, and form fields do not offer the setting.

In the preview overlay, a plain wheel scrolls the scrolling frame under the
pointer first, then the page, then the editor view. A selected Canvas node
scrolls the frame, then the page. The page root differs: in the preview overlay a
wheel still scrolls a cropped page, so all of it stays reachable in the
script-free authoring copy. Playback shows the real crop.

## Components and variables

The component browser reads the bound design system's rendered gallery, with
runtime mirror data as a fallback. Project definitions live in
`editor/components.json` and have their own revision checks. Design-system
definitions remain owned by the existing DS update flow.
The picker supports explicit `.ds-sample` galleries and the default library's
`.comp` sections and class vocabulary. It shows Design system and Project
sources separately. Gallery components carry their DS ID, version, stable
variant reference, and canonical stylesheet dependencies. Insert, paste, and
swap attach missing stylesheets, which also persist through Save and reload.
Update fetches the latest canonical definition even when Add is closed. The
instance links back to its gallery. Creating a component from a page selection
creates a project definition; it does not silently change the canonical DS.

Instances store a definition reference, definition snapshot, stable part keys,
and per-part overrides. Supported actions are Create, Insert, Update, Swap,
Reset overrides, Detach, and Publish selection as main for project components.
Project definition updates are resolved when source pages load through the
daemon. Text, form-value, placeholder, and style overrides survive updates.
Updates that remove an overridden part retain the instance and flag a conflict.
Exported pages retain their last embedded instance snapshot. Creating a new
definition captures nested components as part of that definition.

The selection actions are a row of buttons under the selection name: Copy,
Cut, Paste, Duplicate and Switch component. Switch component opens the
component list on the selection's own family. An instance swaps and keeps its
overrides; any other element is replaced by a new instance of the picked
component.

Variables show names, aliases, resolved values, bindings, and local overrides.
Bindings preserve `var(...)`. Reset removes a local property; Unbind replaces a
binding with its resolved value. New variables are page-scoped and reject alias
cycles. Theme and persona selectors use existing `data-theme` and `data-mode`
rules, including rules attached to the body. Canonical DS variables continue to
be edited through the DS library.

## Boundaries

This is a DOM/CSS editor. It does not translate arbitrary application logic into
a design file’s scene graph or rewrite a data model when a rendered label changes.
Cross-origin embeds and canvas/WebGL internals are not editable DOM components.
Copied script event closures are not synthesized into new application logic.
Plain HTML pastes resolve against the destination CSS. Linked DS instances
require the same bound design system, so importing a library cannot silently
replace the destination page's global styles.
Structural DS changes require Update; live CSS changes follow linked stylesheets.

Saved edit commands remain embedded in source, and the existing daemon history
records source saves. Regeneration that replaces a complete file must preserve
its edit script and component metadata, or use history to recover the edits.
The new component registry is separate from generated prototype markup.

## Implementation and checks

- `editor/edit-engine.js`: identities, clipboard, layout, sessions, recovery, save,
  state capture for the authoring copy.
- `editor/proto-steps.js`: records and replays the steps of a pinned frame.
- `editor/proto-cache.js`: kept authoring copies of prototype frames, with
  the stamps of the files they were built from.
- `editor/edit-components.js`: definitions, instances, overrides, runtime updates.
- `editor/edit-controls.js`: shared inspector controls.
- `editor/edit_store.py` and `editor/component_store.py`: revision-aware storage.
- `GET /__edit_source`, `GET/POST /__edit_components`, `POST /__html_save`:
  project-scoped read and save endpoints.
- `POST /__fs_stamps`: stamps of the files a page loaded, for kept copies.

Run the focused regression checks from the repository root:

```sh
node editor/tests/test-edit-engine.cjs
node editor/tests/test-proto-frame-cache.cjs
node editor/tests/test-edit-session.cjs
node editor/tests/test-edit-components.cjs
node editor/tests/test-edit-movement.cjs
node editor/tests/test-edit-ui.cjs
node editor/tests/test-frame-draft.cjs
node editor/tests/test-proto-frames.cjs
node editor/tests/test-canvas-element-move.cjs
python3 -B -m unittest discover -s editor/tests -p 'test_edit_*.py'
```

The UI tests mount the production preview overlay, workflow inspector, and
nested Canvas frame Draft editor, using
the repository's Playwright installation and the same React/htm CDN scripts as
the editor. Fixtures use temporary servers and do not mutate user projects or
start the production daemon.

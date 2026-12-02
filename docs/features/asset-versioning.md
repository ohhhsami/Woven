# Asset-node versioning + iteration

Per-asset versioning, sibling-branch iteration, adaptive sizing, and lineage indicators on the workflow canvas.

## 1. What it does

- **Versioning** - every successful run of an `asset` node produces a new version on disk; prior versions remain restorable until evicted.
- **Iteration** - user can revert to any kept version, pin versions for protection, and branch a sibling asset node below the source to keep two lines alive.
- **Adaptive sizing** - asset cards size themselves from the asset's natural aspect (no more fixed 320×200 cards that crop or float).
- **Lineage** - downstream asset nodes display which upstream versions they consumed and visually signal when an upstream has moved on.
- **No cascading invalidation** - reverts do not silently mark downstream "stale". The lineage chip is the only signal; the user decides whether to re-run.

## 2. Not versioned

- Versioning for non-asset kinds (`prompt`, `skill`, `agent`, `folder`, iterators, `design-system`, `ds-brainstorm`). They keep today's overwrite-only behavior. Their `output` *is* hashed for downstream lineage (see §6.3) but no history is kept.
- Merging two versions of an asset back together. Branching is one-way; merging is manual via copy/paste in the editor.

## 3. Data model

### 3.0 Two-tier versioning

Asset nodes have **two independent navigable axes**:

1. **Versions** - snapshots of *this asset's own files* (HTML/CSS/JS for a prototype, the image bytes for an image asset). Capped at 20 unpinned.
2. **Compositions** - per-version tuples of `(sub-asset → sub-version)` describing which versions of *upstream sub-assets* this view is locked against. Compositions are virtually free (just a JSON entry + thumb) and do NOT count against the 20-version cap. Separate cap of **50 unpinned compositions per parent version**.

For an asset with no sub-asset upstream (e.g. a single image), the composition axis is degenerate and the picker hides it.

### 3.1 Asset node shape (additions)

This is the node as GET `/__workflow` serves it. `versions` and `activeVersionId` are the node's **version index**: the daemon attaches them from `workflow/runs/<nodeId>/index.json` and they are never stored in `workflow.json` (see §4.5).

```jsonc
{
  "id": "br_remix_p1_set",
  "kind": "asset",
  "assetKind": "html-set",
  "x": 1200, "y": 400,
  "w": null, "h": null,                // null = adaptive (see §5)
  "size": {
    "naturalAspect": 1.6,              // computed from asset content
    "scale": "fit-canvas",             // small | fit-canvas | large | custom
    "minW": 280, "maxW": 720
  },
  "versions": [
    {
      "id": "v_01HXYZ...",             // ulid; lexicographically sortable
      "createdAt": "2026-06-02T15:30:00Z",
      "runId": "run-uuid",
      "files": [                       // paths relative to the version dir
        "page1.html",
        "styles.css",
        "app.js"
      ],
      "canonicalPaths": [              // paths under source/ that this version materialises to
        "source/_pages/page_1/index.html",
        "source/_pages/page_1/styles.css",
        "source/_pages/page_1/app.js"
      ],
      "thumbPath": "workflow/runs/br_remix_p1_set/v_01HXYZ/thumb.png",
      "label": null,                   // user-set name, optional
      "pinned": false,
      "branchedFrom": null,            // { nodeId, versionId } if this version was seeded by a branch
      "consumedVersions": {
        "<upstream-id>": { "outputHash": "sha256:..." }         // non-asset upstream (no compositions)
      },
      "compositions": [
        {
          "id": "comp_01HXAA...",
          "consumedSubVersions": {                              // sub-asset pins
            "img_hero": "v_h2",
            "nav_icon": "v_n1"
          },
          "thumbPath": "workflow/runs/<nodeId>/<vid>/compositions/<compId>/thumb.png",
          "label": null,
          "pinned": false,
          "createdAt": "..."
        }
      ],
      "activeCompositionId": "comp_01HXAA..."
    }
  ],
  "activeVersionId": "v_01HXYZ..."
}
```

Notes:
- **Asset upstream goes through `compositions[].consumedSubVersions`**, not through the version-level `consumedVersions` (which is now reserved for non-asset upstream).
- **Auto-locked composition on run** - every successful run snapshots the current sub-asset actives as `compositions[0]` of the new version (see §6.0).
- **Compositions are local-view only** - switching a composition does NOT flip sub-asset actives globally (see §6.0 + §7.2).

### 3.2 Sibling-branch shape

When user clicks "Branch from this version" on node `A` version `v_xyz`, a new node `A_branch_1` is inserted on the canvas with:

```jsonc
{
  "id": "A_branch_1",                   // base id + collision suffix
  "kind": "asset",
  "assetKind": "html-set",              // copied from source
  "x": A.x, "y": A.y + A.h + 80,       // see §5.3 for collision-shift
  "branchedFrom": { "nodeId": "A", "versionId": "v_xyz" },
  "versions": [ /* one entry, deep copy of A.versions[v_xyz], with new vid */ ],
  "activeVersionId": "<new vid>"
}
```

Outgoing edges from `A` are not copied. The branched node starts disconnected; user wires consumers as desired.

### 3.3 Lineage

Two upstream cases, two storage slots:

- **Asset upstream** → `versions[].compositions[].consumedSubVersions` records `{ subAssetId: versionId }`. Divergence = sub-asset's `activeVersionId !== versionId` recorded in the active composition.
- **Non-asset upstream** (prompt/skill/agent output) → `versions[].consumedVersions` records `{ outputHash: sha256(node.output) }`. Divergence = upstream's current hash differs.

This keeps non-asset upstream out of the version system, and keeps asset upstream inside the composition layer so combinations are first-class.

### 3.4 Sub-asset declaration

For the daemon to know which upstream edges are sub-assets (versus producer-only upstream like a PRD), the registry per-id config OR the producing subagent's MANIFEST.json declares `subAssetInputs: [<upstreamNodeId>...]`. Anything not in that list is treated as non-asset upstream and goes to `consumedVersions`.

## 4. Storage layout

### 4.1 Disk

```
project-root/
├── source/                                 ← live working tree (single state; mirrors active versions + active composition)
│   ├── _pages/page_1/
│   │   ├── index.html
│   │   ├── styles.css
│   │   └── app.js
│   ├── _shared/chrome.html
│   └── _assets/img_hero/hero.png
├── workflow/
│   ├── workflow.json                       ← durable graph only, no versions[] / activeVersionId
│   ├── runs/                               ← version archive (gitignored)
│   │   ├── .orphans.json                   ← orphan ledger, only while a deleted node waits out its grace period (§4.3)
│   │   └── <nodeId>/
│   │       ├── index.json                  ← the node's version index: { versions, activeVersionId }
│   │       ├── <versionId>/
│   │       │   ├── meta.json               ← copy of versions[] entry
│   │       │   ├── thumb.png
│   │       │   ├── index.html              ← copied when changed, else a hardlink to the previous version's file (§4.2)
│   │       │   ├── styles.css
│   │       │   ├── app.js
│   │       │   └── compositions/
│   │       │       └── <compositionId>/
│   │       │           ├── meta.json
│   │       │           └── thumb.png
│   │       └── ...
│   └── views/                              ← per-composition materialised trees (hardlinks where possible)
│       └── <nodeId>/<versionId>/<compositionId>/
│           ├── _pages/page_1/index.html    ← from runs/<nodeId>/<vid>/
│           └── _assets/img_hero/hero.png   ← from runs/img_hero/<subVid>/
└── ...
```

### 4.2 Why dual-path (source/ live + workflow/runs/ archive)

Earlier sketch proposed canonical files under `workflow/runs/<nodeId>/<activeVersionId>/`. On closer look, that breaks cross-asset references - e.g. `_pages/page_1/index.html` importing `../_shared/chrome.html` would need traversal across run folders, and would shatter every time either asset gets a new version.

The dual-path model:

- **Subagents keep writing to canonical paths** (`source/_pages/page_1/...`) - no subagent surgery required.
- **Daemon snapshots after each successful run** by storing the node's files in `workflow/runs/<nodeId>/<newVid>/` (see "What a snapshot stores" below).
- **Revert** copies a `workflow/runs/<nodeId>/<vid>/` tree back over `source/<canonical paths>`.
- **Cross-asset references stay relative** under `source/` and never break.

Trade-off: the live tree is always exactly the union of active versions, never an arbitrary mix. That matches the user's "default shows only the latest" intent.

**What a snapshot stores.** Every version dir holds the node's whole file scope (for a prototype node that is all of `source/`), so any version can be reverted to or served on its own. It does not pay for the whole scope each time:

- A file whose bytes equal the same path in an earlier version of the same node is stored as a **hardlink to that earlier snapshot file**. The earlier versions tried are the active one (what the live tree was last in sync with, which after a revert is not the newest), then the newest. The comparison reads the content; size and mtime are not trusted.
- A file that changed, or is new, is **copied** from the live tree.
- A snapshot entry is **never a hardlink to the live file**. An in-place write to the live file rewrites the same inode and would rewrite the snapshot with it. Snapshot files are safe to share with each other because nothing writes to one after it is stored: revert copies out of it, views link to it, eviction unlinks it.
- Files the daemon itself writes into a version dir later (`meta.json`, `thumb.png`, `compositions/`) are never shared.
- Where hardlinks are not available the file is copied, as before.

So a version costs the bytes that changed since the previous one. A 290-file scope of 10 MB that takes 20 versions with one small edit each uses 11 MB, where 20 full copies used 205 MB. Removing a version dir (eviction, manual delete, the orphan sweep) only drops that dir's links; every other version that shares a file keeps it.

### 4.3 Eviction

Two independent caps, and one sweep for nodes that are gone.

**Caps (per live node):**

- **Versions cap: 20 unpinned per node** (overridable per-id). Eviction at end of successful snapshot: if `unpinned > 20`, delete oldest unpinned `versions[]` entries and their `workflow/runs/<nodeId>/<vid>/` dirs (which cascades to all their compositions).
- **Compositions cap: 50 unpinned per parent version** (overridable per-id). Eviction at end of composition save: if `unpinned > 50`, delete oldest unpinned `compositions[]` entries and their materialised `workflow/views/<nodeId>/<vid>/<compId>/` trees.

Active version + active composition are never evicted, regardless of pin state.

**Orphan sweep (deleted nodes).** The caps only fire when a node takes a new snapshot, so they never reach a node that was deleted from the canvas. `sweep_orphan_history` (`kinds/versioning.py`) removes `workflow/runs/<id>/` and `workflow/views/<id>/` when nothing owns `<id>` any more.

An id is owned when it is the id of:

- a node in `workflow/workflow.json`, at any depth (a node that embeds a captured subgraph keeps its inner ids);
- a node on a scratchpad board (`workflow/scratch/*.json`).

Parallel branches are separate worktrees with their own `workflow/runs/`, so each sweeps against its own canvas. Draft pages and per-prototype folders are files, not canvas documents, and own nothing here.

The rule is **one day**. Undo (or a git rollback or discard) can bring a deleted node back, so nothing is removed when the node goes:

- The first time a sweep sees a folder unowned, its id and the time go into the ledger `workflow/runs/.orphans.json`. Nothing is removed.
- The folder is removed when it is still unowned **24 hours** later (`ORPHAN_GRACE_SEC`).
- A node that comes back inside the day (undo, rollback, an agent that dropped it from `workflow.json` for a moment) leaves the ledger and keeps its whole history. If it is deleted again, the clock starts again.
- A node restored after its folders went comes back with its files and starts a new history (§7.3 synthesizes `v0`). The undo ring does not extend the day.
- When `workflow.json` is missing or will not parse (mid-write, merge conflict), the sweep does nothing.

The clock is the ledger time, which is when the node was found gone, not the folder's mtime. The mtime is when the node last took a snapshot: a node that sat idle for a week and was deleted a minute ago would look a week gone.

**Pinned versions of a deleted node are removed with it.** A pin exempts a version from the per-node cap; it does not keep a node's history after the node is gone, because no picker or endpoint can reach it then. Undo inside the day is the way back.

When it runs: GET `/__workflow` starts one background sweep per project, at most every 10 minutes. So a project is swept on its first canvas load after the daemon starts, which is also what reclaims folders orphaned before the sweep existed: that first pass records them, and the first pass 24 hours or more later removes them. The sweep decides under the workflow lock and removes by renaming the folder into `workflow/runs/.trash/` (and `workflow/views/.trash/`); the delete itself runs after the lock is released, so a canvas load or save never waits on it. Anything left in a trash dir by an interrupted delete goes on the next sweep.

A view of a live node that mounts a sub-asset keeps working after the sub-asset's folder is swept: the view holds its own hardlink to the file. Rebuilding that composition later follows the "sub-asset upstream node deleted" case in §10.

### 4.4 View materialisation

When a composition is created or switched to, daemon ensures `workflow/views/<nodeId>/<vid>/<compId>/` exists with:

- The parent asset's own files at their canonical relative paths (hardlinked from `workflow/runs/<nodeId>/<vid>/`).
- Each sub-asset's files at their canonical relative paths (hardlinked from `workflow/runs/<subAssetId>/<subVid>/`).

Hardlinks are zero-cost; fallback to copy on filesystems that don't support them (rare; macOS + Linux fine). The iframe in the canvas loads from this view dir so relative imports inside the HTML just work without rewriting.

The "live" `source/` tree is treated as the materialised view of the currently-active version + active composition: when the user reverts or switches, daemon refreshes `source/` from the corresponding view dir.

### 4.5 The version index is per-machine and does not sync

A node's version index (`versions[]` + `activeVersionId`) lives in `workflow/runs/<nodeId>/index.json`, next to the snapshot dirs its entries point at. All of `workflow/runs/` and `workflow/views/` is gitignored, so the index never reaches git, a collaborator, or a fresh clone. It is the same split as the canvas camera in `workflow/viewport.json`: `workflow.json` carries the durable graph, per-machine state stays out of it.

Why: every version entry names a snapshot under `workflow/runs/`, which never syncs, so a synced index pointed at directories other machines don't have. And with the index inside the tracked file, every watcher-minted version (a git pull rewriting a file under `source/` is enough) appended an entry, evicted the oldest and moved `activeVersionId`, so `workflow.json` showed uncommitted changes nobody made.

Consequences:

- **History, labels and pins are local.** A teammate or a fresh clone starts with no history; the first load synthesizes `v0` from the files on disk (§7.3).
- **Git never touches the version list.** A git discard or rollback restores files under `source/`, but it no longer removes version entries: versions are local history. Woven's parallel branches are separate worktrees, each with its own `workflow/runs/`, so their version lists stay apart. Only a plain `git checkout` of another branch in the same folder shares one list across both branches.
- **`workflow.json` stays still.** The file watcher, run completion, `/__asset_generate` and the pin / label / revert / switch / delete endpoints write only the index. Branching writes the new sibling node into `workflow.json` (its index goes to the sidecar), and `/size` writes `w`/`h`, because both change the graph.
- **The wire shape is unchanged.** GET `/__workflow` attaches each versionable node's index, so the editor reads `node.versions` / `node.activeVersionId` as before. The canvas save (POST `/__workflow`) drops whatever version fields the editor echoes back, so a stale echo can never roll the history back; only the daemon's versioning paths write the index.
- **Helpers.** `kinds/versioning.py` owns the index: `load_node_versions` / `save_node_versions` for one node, `hydrate_workflow_versions` to attach every index to a loaded graph, `strip_workflow_versions` to save the changed ones and drop the fields before `workflow.json` is written. `snapshot_changed_assets`, `snapshot_downstream_assets` and `snapshot_asset_by_output_path` do both themselves, so callers get the graph back in its `workflow.json` shape.

## 5. Adaptive sizing

### 5.1 Problem

Today's asset cards have fixed `w, h`. Prototype html-sets either crop (when smaller than card) or float in too-big cards. Branching below stacks unpredictably because heights don't reflect content.

### 5.2 Model

```jsonc
"size": {
  "naturalAspect": 1.6,           // derived per assetKind
  "scale": "fit-canvas",          // small (320w) | fit-canvas (480w) | large (720w) | custom
  "minW": 280, "maxW": 720
}
```

- `naturalAspect` derivation by `assetKind`:
  - `html-set`, `html` → from viewport in producing node's `spec` (e.g. `bp_ds_gen.spec.viewport`), fall back to 16:10.
  - `image` → image intrinsic aspect.
  - `svg` → declared viewBox aspect.
  - `markdown`, `text` → no aspect; bounded height with overflow scroll, height fits content up to `maxH = 480`.
- Card layout:
  - `width = clamp(scale * baseW, minW, maxW)` where `baseW ∈ {320, 480, 720}` per `scale`.
  - `height = width / naturalAspect + chromeHeight` (chrome ≈ title bar + version strip handle ≈ 56px).
- User drag on a resize handle sets explicit `w, h`, switches `scale: "custom"`. A "↺ Auto size" affordance clears `w, h` back to adaptive.
- Every version thumb inside the strip uses the same aspect for visual consistency.

### 5.3 Branch-below placement

- Sibling lands at `(source.x, source.y + source.h + 80)`.
- Collision pass: if any existing node intersects the proposed rect, shift `x` right in 32px steps until clear, capped at +400px; if still colliding, place anyway (user drags).
- Adaptive sizing makes the +80 gutter actually reliable, which is the whole point of fixing sizing first.

## 6. Frontend UI

### 6.0 Composition behaviour

- **Switching a composition is local** - sub-asset nodes' `activeVersionId`s do NOT change. The prototype iframe re-points at the matching `workflow/views/<nodeId>/<vid>/<compId>/` tree.
- **Each sub-asset chip carries a small "↥ follow" affordance** - one click flips the sub-asset's global `activeVersionId` to the version this composition pins. Useful when the user decides the composition is the new truth.
- **Compositions auto-create on prototype run** - every successful run snapshots the current sub-asset actives as `compositions[0]` of the new version. Sequence: snapshot files → record sub-asset pins → save composition → mark both as active.
- A "Save current combination" button in the picker lets the user persist a non-run composition (e.g. they reverted a sub-asset manually and want to bookmark this combination without re-running the prototype).

### 6.1 Asset card (active state)

- Renders the active version's thumb in the body, scaled to card width.
- Title bar shows: title · version label (e.g. `v7` or pinned label) · pin/unpin glyph.
- Footer (always present, low-key): version chip strip - small dots, one per `versions[]` entry, active is bigger; click any dot opens the version picker.
- For non-html assets, body shows the appropriate preview (img tag, markdown render, etc.).

### 6.2 Version picker (two-pane drawer beneath the card)

Two-pane layout: versions on the left, compositions on the right.

- **Left pane - versions** (newest first, scrollable):
  - low-fi thumb (consistent aspect)
  - timestamp (relative: "2m ago", "yesterday 14:32")
  - label if set
  - composition-count chip (e.g. `3 combos`)
  - row actions: **Pin / Unpin** · **Rename** · **Revert** · **Branch below**
  - active version highlighted; pinned versions show a pin badge
  - footer: `"7 of 20"`
- **Right pane - compositions of the selected version** (newest first):
  - composition thumb
  - sub-version line (e.g. `img_hero v1 · nav_icon v2`)
  - label if set
  - row actions: **Pin / Unpin** · **Rename** · **Switch to** · **Branch below**
  - active composition highlighted
  - footer: `"3 of 50"` + a `+ Save current combination` button
- For assets with no sub-asset inputs the right pane is hidden and the drawer collapses to a single pane.
- Overlay rendering; dismissible on outside-click.

### 6.3 Downstream lineage chip

- Each asset card with upstream inputs shows one chip per upstream:
  - **Asset / sub-asset upstream**: `← img_hero v2` (neutral) when active composition's recorded pin == upstream's current active version; `← img_hero v2 → v3` (warm color) when upstream has moved on. A small **↥ follow** glyph on the chip flips the upstream's active to match this composition's pin.
  - **Non-asset upstream**: `← <upstream-id>` with a subtle dot; warm dot when stored `outputHash` differs from current.
- Click a chip → focus the upstream node + open its picker scrolled to the consumed version.

### 6.4 Snapshot capture flow (thumbnails)

- After dispatch completes and SSE emits `{ node, runStatus: "done", newVersionId }`, the frontend:
  1. Creates a hidden iframe pointed at the asset's entry file (or canonical-path entry for html-set).
  2. Waits for `iframe.contentWindow.onload` + one rAF.
  3. Runs `html2canvas-pro` (already loaded) at 320px width, scaled to `naturalAspect`.
  4. POSTs the PNG to `/__workflow/node/<id>/version/<vid>/thumb`.
- For non-html assets (image, svg) the daemon writes the thumb directly during snapshot.

## 7. Daemon (serve.py)

### 7.1 Extended `_workflow_node_run` ([serve.py:5595](../../editor/serve.py))

- Before dispatch:
  - Read sub-asset declarations from registry per-id config or producing manifest.
  - Compute `consumedVersions` (non-asset upstream) by hashing each upstream's `output`.
  - Snapshot current sub-asset actives into a pending `consumedSubVersions` map.
- After successful run (status flips to `done`):
  - Allocate `vid = ulid()`.
  - List files the subagent wrote (use MANIFEST.json if present, else scan `outputsRoot`).
  - Store them in `workflow/runs/<nodeId>/<vid>/`: changed files copied, unchanged files hardlinked to the previous version's snapshot (§4.2).
  - Append new version entry to `node.versions[]` with the captured `consumedVersions`.
  - Allocate `compId = ulid()`; create `compositions[0]` with the captured `consumedSubVersions`; set `activeCompositionId = compId`.
  - Materialise `workflow/views/<nodeId>/<vid>/<compId>/` (hardlink fallback to copy).
  - Set `node.activeVersionId = vid`.
  - Run version eviction (§4.3 - cascades to per-version composition dirs).
  - Save the node's version index (§4.5), emit SSE. `workflow.json` only changes for the run's own status fields.
- Failed runs do **not** create a version or composition.

### 7.2 Endpoints

**Version-level:**

| Method | Path | Purpose |
|---|---|---|
| POST | `/__workflow/node/<id>/version/<vid>/revert` | Set `activeVersionId = vid`; activate its `activeCompositionId`; refresh `source/` from the corresponding view dir; emit SSE. |
| POST | `/__workflow/node/<id>/version/<vid>/pin` | Toggle version `pinned`. |
| POST | `/__workflow/node/<id>/version/<vid>/label` | Set/clear version label. |
| POST | `/__workflow/node/<id>/version/branch` | Body: `{sourceVersionId, sourceCompositionId?}`. Create sibling node below; deep-copy version files and the picked composition. |
| POST | `/__workflow/node/<id>/version/<vid>/thumb` | Body: PNG bytes; write `runs/<id>/<vid>/thumb.png`. |
| DELETE | `/__workflow/node/<id>/version/<vid>` | Manual prune. Rejects if active or pinned. Cascades to its compositions. |

**Composition-level:**

| Method | Path | Purpose |
|---|---|---|
| POST | `/__workflow/node/<id>/version/<vid>/composition/<compId>/switch` | Set version's `activeCompositionId = compId`; refresh `source/` from the view dir (no global sub-asset flip). |
| POST | `/__workflow/node/<id>/version/<vid>/composition/<compId>/pin` | Toggle composition `pinned`. |
| POST | `/__workflow/node/<id>/version/<vid>/composition/<compId>/label` | Set/clear composition label. |
| POST | `/__workflow/node/<id>/version/<vid>/composition/<compId>/thumb` | Upload composition thumb (PNG). |
| POST | `/__workflow/node/<id>/version/<vid>/composition` | Body: `{subVersions: {subId: vid}}`. Save current combination as a new composition. |
| DELETE | `/__workflow/node/<id>/version/<vid>/composition/<compId>` | Manual prune. Rejects if active or pinned. |

**Sizing:**

| Method | Path | Purpose |
|---|---|---|
| POST | `/__workflow/node/<id>/size` | Body: `{w, h}` or `{auto: true}`. Persist sizing override. |

All endpoints take the same `?project=` requirement as existing workflow endpoints in workspace mode. The version and composition endpoints write only the version index (§4.5); branch also writes the new sibling node to `workflow.json`, and `/size` writes the node's `w`/`h`.

### 7.3 Reconciler ([editor/kinds/reconcile.py](../../editor/kinds/reconcile.py))

`apply_versioning_migration` runs on every GET `/__workflow`, under the workflow lock (skipped when the lock is busy; the next GET retries).

- Load each versionable node's index. A node whose index still sits inline in `workflow.json` (written before §4.5) has it moved into `index.json`, and `workflow.json` is rewritten once without it.
- Recover every snapshot dir under `workflow/runs/<nodeId>/` that the index doesn't list. Eviction and the delete endpoint remove the dir together with its entry, and git never rewrites the index, so an unlisted dir is always a lost entry (a lost write, an index that won't parse, or a pull that dropped a legacy inline index before this machine moved it out). Older daemons left an empty `.surfaced` file in each snapshot dir to stop git-discarded entries coming back; it is no longer written or read.
- Migrate legacy asset nodes lacking `versions[]`:
  - If `node.paths[]` and canonical files exist on disk → synthesize `versions[0]` from the current state (no thumb yet; captured next time the canvas loads it).
  - Set `activeVersionId` to the synthesized version.
- Validate: every `activeVersionId` resolves; every `versions[].id` is unique; pinned + active relationship sane.

## 8. Registry contract ([editor/kinds/registry.py](../../editor/kinds/registry.py))

Add to `asset` kind:

```python
"versioning": {
    "enabled": True,
    "maxUnpinnedVersions": 20,
    "maxUnpinnedCompositions": 50,
    "snapshotRoot": "workflow/runs/{nodeId}/{versionId}/",
    "viewRoot": "workflow/views/{nodeId}/{versionId}/{compositionId}/",
    "thumbStrategy": "canvas-html2canvas",  # or "daemon-direct" for image/svg
},
"adaptiveSize": {
    "enabled": True,
    "scaleDefault": "fit-canvas",
    "minW": 280,
    "maxW": 720,
    "aspectFrom": "viewport|image|markdown",
}
```

Per-id overrides may:
- raise/lower either cap independently
- declare `subAssetInputs: [<nodeId>...]` if not inferable from edges + producer manifest
- pin specific synthesized versions on first run
- override `naturalAspect` directly (e.g. mobile chrome asset = 9:16)

## 9. Subagent contract

Subagents that produce asset content (notably the `1V-*` drawers) need ONE change: emit a `MANIFEST.json` in their write root listing the files they produced. The daemon's snapshot step reads this to know exactly what to copy. Without it, the daemon falls back to scanning the declared `outputsRoot`, which works but is fuzzier when subagents write outside their declared scope.

Manifest format:

```jsonc
{
  "nodeId": "bs_html_1",
  "runId": "run-uuid",
  "files": [
    { "path": "_pages/page_1/index.html",  "role": "entry" },
    { "path": "_pages/page_1/styles.css",  "role": "asset" },
    { "path": "_pages/page_1/app.js",      "role": "asset" }
  ],
  "subAssetInputs": [
    { "nodeId": "img_hero",  "mountPath": "_assets/img_hero/" },
    { "nodeId": "nav_icon",  "mountPath": "_assets/nav_icon/" }
  ]
}
```

`subAssetInputs[].mountPath` tells the daemon where to materialise that sub-asset's files within the view dir. The producing subagent is the only place that knows where in the HTML it references those assets, so it owns this declaration.

This is additive - existing subagents keep working until updated; the fallback handles them.

## 10. Edge cases

- **Concurrent runs of the same node** - already prevented by `runStatus: running` gate. Confirmed safe.
- **Failed runs** - no version or composition created; failed canonical files remain in `source/` (user can see what failed). Next successful run creates the next version.
- **Subagent writes outside declared scope** - fallback scan picks up declared `outputsRoot`; out-of-scope writes are not versioned (warning logged).
- **Branch then immediately re-run source** - sibling is unaffected; lineage on sibling's `branchedFrom` still points at the (now non-active) source version.
- **Delete the source node of a branch** - sibling's `branchedFrom` becomes a dangling reference. Show muted "(source deleted)" in the picker; functionality unaffected. The sibling's version files are its own copies, so the orphan sweep of the source (§4.3) does not touch them.
- **Delete a node, then undo** - inside a day the node's `workflow/runs/` and `workflow/views/` folders are still there (§4.3), so its versions, labels and pins come back with it. Later, the node comes back with its files and a new `v0`.
- **Revert active version / switch active composition** - no-op; UI grays out the action.
- **Pin all 20 versions** - eviction throws; new run still succeeds but emits a warning chip on the node "history full, unpin some versions". Same for 50-composition cap.
- **Pinned version's file deleted out-of-band** - daemon detects on revert; surfaces error toast.
- **Sub-asset upstream node deleted** - its compositions can no longer materialise. Daemon marks affected compositions with `degraded: true`; picker shows a muted "(missing sub-asset)" badge; switching to a degraded composition falls back to the current global active for that slot.
- **Sub-asset version evicted but a composition references it** - promote the composition's referenced version to pinned automatically, OR fail eviction and pick the next-oldest candidate. Pick the latter (simpler, no surprise auto-pins).

## 11. Migration (existing projects)

- On first daemon start after upgrade: walk every project's `workflow.json`, run the reconciler migration in §7.3 for each asset node. Idempotent.
- No data loss: legacy `paths[]` becomes `versions[0]`, file contents on disk become the snapshot, current state becomes active.
- Projects whose `workflow.json` still carries `versions[]` / `activeVersionId`: the first GET `/__workflow` moves each node's index into `workflow/runs/<nodeId>/index.json` and rewrites `workflow.json` without it. That one rewrite is the only `workflow.json` change the move causes; commit it once. An inline copy that turns up later (a pull from a machine on an older daemon) is ignored in favour of the local index and dropped on the next load.

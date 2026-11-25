# Component design systems in Woven

## In short

A component design system is a **library of blocks**. Each block is real code (markup, CSS, behavior, rules) sharing the same token variables. Agents build pages by **placing blocks from a catalog**, never by writing the markup themselves. Every rule of the system is either code the agent calls or a check that runs. Hand-writing is where drift comes from; placing blocks removes it.

Any Woven project can choose it.

## Two kinds, chosen per design system

| | Document DS (the default) | Component DS |
|---|---|---|
| Agent reads | DESIGN.md, then greps the gallery for markup | a catalog, one line per block |
| Agent writes | full HTML with DS classes | blocks plus props plus content |
| Drift caught by | lint, guardian subagent, typed judgment (after the fact) | checker in a hook (same turn, deterministic) |
| Block update | every page must be re-edited | every page picks it up on reload |
| Best for | marketing, expressive work, early exploration | product UI, client DS fidelity, multi-page apps |

`meta.json` carries `kind: "document" | "component"`. If `kind` is missing, the DS is a document DS.

## The whole system, not just components

| Layer | Becomes code as | Checked by |
|---|---|---|
| Tokens (color, space, radius, type, motion) | one `tokens.css` | no colour literal in a block; no hand-written duration or curve in a block when the DS has a motion scale |
| Motion (duration scale, curves by role, enter and exit presets, reduced motion) | motion tokens, `foundations/motion.css`, `DS.motion` | block declares its preset (`motion`); the preset must exist |
| Layout (spacing rhythm, grid, density) | layout blocks that only take token steps: `stack`, `cluster`, `grid` | no free margins, padding or px |
| Typography | roles, not sizes: `<ds-text role="title-page">` | no font-size or weight in pages |
| Components | block folders | schema plus "replaces" list |
| Behaviors (sort, filter, paginate, upload) | inside the block, written once | no per-page copies |
| Shared behaviors (overlay open and close, focus trap and return, popup positioning and dismissal, arrow-key movement, type-ahead) | services the blocks call: `DS.overlay`, `DS.popup`, `DS.focus`, `DS.roving` | a block declares the keys it answers (`keyboard`); a dialog, menu or tab strip without one warns |
| Patterns (data-grid page, detail page, form section, wizard) | pattern blocks built from blocks | page uses the pattern, not loose parts |
| Shells (app frame, navigation) | shell blocks | one shell per page |
| Shared functions (toast, icons) | services | no page-level re-implementations |
| States and a11y | shipped inside each block and its services (roles, labels, focus, keys) | keyboard contract per interactive role |
| Content rules (casing, label length, fixed copy) | prop constraints in the schema | prop value rules |

## Structure

```
design-systems/<id>/
  meta.json               kind: "component"
  tokens/tokens.css       single source of every variable
  foundations/            base, typography roles, layout blocks
  components/<name>/      one folder per block
    component.json        props, variants, slots, events, contains, replaces, usage rules
    template.html         its markup
    style.css             its CSS only, token variables only
    behavior.js           optional: its interaction (delegated, survives re-renders)
    examples.json         what the gallery shows
  patterns/<name>/        same shape, built from blocks
  shells/<name>/          same shape, page frames and navigation
  services/               shared behaviors and functions: overlay, popup, focus, roving, motion, toast
  themes/                 token overrides only (dark, styles)
  build/                  GENERATED: ds-runtime.js, ds.css, CATALOG.md, gallery.html
  DESIGN.md               principles plus rules that cannot be code
```

The file contract is [component-ds-format.md](component-ds-format.md).

## How blocks connect

| Shared thing | How |
|---|---|
| Look | blocks use token variables only; a theme or brand is a token override |
| CSS order | one generated stylesheet: tokens, foundations, blocks (contained blocks first), themes; specificity works as in any hand-written file |
| Parent styling a child | the parent owns the rule and declares `contains: [...]` |
| Blocks talking to each other | attributes plus events: `<ds-filter-chip for="apps">` filters `<ds-data-grid id="apps">`, and the grid emits `ds:sort`, `ds:page`, `ds:select` |
| Shared functions | services: `DS.toast.show()`, `DS.overlay.open()`, `DS.popup.open()`, `DS.motion.enter()`, `DS.icon()` |
| Opening an overlay or a menu | attributes on the button: `aria-haspopup="dialog|menu" aria-controls="<id>"`; no page code |
| Data | grids and lists take `columns` and `rows` from JS; a column `type` picks the block and formatter |

## How a page uses blocks

- **Static HTML:** `<ds-button variant="outline">Edit</ds-button>`.
- **JS-built UI:** `DS.html("button", { variant: "outline", label: "Edit" })` returns the final markup string. `<ds-*>` tags inserted later through `innerHTML` are also expanded before the next paint.
- **Blocks expand into plain DS markup.** At load, a tag is replaced by exactly the markup the block's template defines, plus a `data-ds` marker. No wrapper elements are left behind, so CSS child selectors, `:has()`, frame setupScripts, comments, Figma export and QA all work on the real markup.
- **Editor save-back** (selection tool, annotate, draft mode): elements carrying `data-ds` collapse back into their `<ds-*>` tag, so files keep the short form.
- **Escape hatch:** `<ds-custom reason="...">` holds raw HTML (token-only). It is counted per page, and repeated reasons surface as candidates for a new block.

## Enforcement

- **`ds_check.py`** (stdlib, Python 3.9) checks page source:
  - unknown block, prop or enum value
  - missing required prop
  - slot child the parent's schema doesn't allow
  - raw markup a block replaces (`<select>`, `<button>`, `<table>`)
  - a DS class used on hand-written markup
  - page CSS touching DS classes
  - `ds-custom` without a reason
  - as warnings, only when the DS has them: a hand-written duration or curve in page CSS (the DS has a motion scale), and a page script that handles Escape or Tab itself (the DS ships the overlay or popup behavior)
- **`ds_lint.py`** (document DS pages) warns `hardcoded-motion-value` for the same hand-written timings when the bound DS has a motion scale; the `ds-guardian` swaps them for the role tokens.
- **Polish drawers** (`polish-microanimation-author`, `polish-hover-author`, `polish-pointer-author`) time every effect on the bound DS's motion scale when it has one.
- **Runtime self-check (dev mode):** any element in the live page that carries a DS class but no `data-ds` was hand-built. The runtime logs it to the console, and `/__qa/run` collects it. This catches markup built in JS, which a source linter cannot see.
- **Hook:** runs `ds_check` after every page write on a component-DS project, so errors return in the same turn. On codex and opencode, which have no hooks, the preamble tells the agent to run it, and the qa gate runs it regardless.

## What the agent sees

For a component DS, the preamble embeds `CATALOG.md` instead of DESIGN.md:

```
<ds-filter-chip label! for field options:list size:m|s>  Table filter trigger. Not for form fields (ds-select). Replaces <select>.
<ds-data-grid id! columns! rows sortable filterable page-size bulk>  Filter + search + table + pagination pattern.
```

A design system with motion tokens or shared behaviors also has `build/INTERACTION.md` (how to open a dialog or a menu, the motion tokens to write, what is built in). It rides as its own part of the preamble, loaded only for work that opens, closes or animates something; the same split applies to a document DS's `## Motion` section of `DESIGN.md`.

It comes with three rules: place blocks only; raw HTML only inside `ds-custom`; never style a DS class. The catalog is about one line per block, so it is far smaller than the DESIGN.md it replaces.

## Where it lives

- **Tooling:** `editor/tools/ds/`: `build_ds.py` (generator), `ds_check.py` + `ds_page.py` + `ds_model.py` (checker and validator), `runtime/ds-runtime.src.js` (runtime), and a worked fixture at `fixtures/mini-project/`.
- **Preamble:** `capabilities._resolve_ds_binding` returns `kind`. For a component DS, agents get the block catalog (always embedded, even with the DS check off) and the deterministic guard instead of DESIGN.md and the ds-guardian subagent.
- **Hook:** `.claude/hooks/ds-check-on-write.py` (PostToolUse, registered in `serve.py:_ensure_harness_settings`). A page write runs `ds_check`, and errors return in the same turn. A block source edit rebuilds `build/`. The per-thread "Checks" toggle stamps `TH_DS_GUARD=0`.
- **Editor save-back:** `pickSerializeClean` collapses blocks to `<ds-*>` tags through the page's `DS.serialize`.
- **Visual-editor insert:** edit mode's "From library" and the inspector's Add drawer list every block's gallery examples except shells (`WovenComponents.loadCatalog` reads `build/manifest.json` and renders each example in a hidden page running `build/ds-runtime.js`). The script-free authoring copy and the thumbnails show the expanded markup; the saved edit is the block's `<ds-*>` tag, serialized by that runtime, plus `stylesheet` / `script` replay ops for `build/ds.css` and `build/ds-runtime.js` when the page does not load them.
- **Endpoints:** `/__design_systems` reports `kind`, and the single-DS endpoint serves component DSes (their stylesheet is `build/ds.css`). The generator mirrors the gallery to the DS root so every existing DS surface opens it. `/__ds_bootstrap` reads a component DS's stylesheet from `build/ds.css` and skips its `editor/design-systems/<id>.js` mirror (only seed and pull write it), so after a rebuild `EDITOR_DS_<id>.trio.stylesCss` is the current build. A document DS's mirror still overrides its folder.
- **New-project wizard:** one radio group, No design system / Template design system / Existing global design system; the template option opens two kinds, "Gallery based" (the document starter) and "Code based" (this one). Code based seeds `editor/default-component-design-system/` through the same customizer: `serve.py:_seed_component_ds` writes the token overrides into `tokens/tokens.css`, the dark roles into `themes/dark.css`, fonts into their file, the logo dot colour into `--logo-dot` (the mark is a currentColor mask of `assets/logo-mark.svg`; an upload replaces it in the logo block CSS, with `--logo-aspect`), folds a CSS-only style to `:root` or moves a JS-backed style's runtime into `services/style.js`, then rebuilds `build/`. The preview reads `/__default_component_ds/`.
- **Starter:** GENERATED from the document starter by `editor/tools/ds/starter/make_starter.py`, so tokens and class names stay identical (that is what lets one customizer and the style overlays serve both kinds). Edit the generator's block catalog (`blocks.py`) and shared behaviors (`services.py`), not the output, and rerun it when `editor/default-design-system` changes. The motion tokens live in the document starter's `styles.css`, so both kinds share one scale.
- **Global DS library:** a component DS counts as built with `build/ds.css` in place of `styles.css`, so it lists, imports, diffs and promotes; pull copies the whole tree and restamps the link instead of rewriting a trio.
- **Writer guard:** `serve.py:_ds_write_into_project` (the document trio writer behind `POST /__design_system` and the document branch of global pull) refuses an existing component DS with `_DsKindConflict`, so `POST /__design_system` answers 409 and nothing on disk changes. `"kind": "document"` in the body replaces it on purpose (the rebuilt meta has no kind; the block folders stay); pull from a document global opts in because it has already replaced the whole tree.
- **DS node:** the "Use template design system" modal opens on the same Gallery based / Code based radio group (preselected from the DS on disk), then the same customizer with that `kind`; Code based posts `dsKind: "component"` to `/__seed_default_ds`. The node branches on the `kind` that `GET /__design_system?id=` returns: for a component DS its chat brief, Build prompt, Build tooltip and source-read port name the block sources and `build_ds.py --strict` instead of the trio and its POST.
- **Global reconcile:** the "merge with agent" brief branches on the `kind` that `GET /__global_ds/status` returns (falling back to `EDITOR_DS_<id>.meta.kind`): for a component DS the agent stops if the global is not a component DS, merges the block sources (tokens/, foundations/, themes/, services/, icons/, assets/, components/, patterns/, shells/, DESIGN.md) in the project folder, keeps the project's meta.json and never touches build/, rebuilds with `build_ds.py --strict`, then pushes and checks status as the document brief does.
- **Tests:** `editor/tests/test_component_ds.py`, `editor/tests/test-component-ds-runtime.cjs` (Playwright), `editor/tests/test-component-ds-behaviors.cjs` (Playwright: the starter's shared behaviors and motion), `editor/tests/test-edit-component-ds-insert.cjs`.

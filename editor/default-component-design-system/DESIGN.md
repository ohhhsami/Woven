---
name: Template Component System
id: default
kind: component
genre: restrained institutional product UI (neutral product, Plus Jakarta Sans, pill controls)
font: Plus Jakarta Sans 300/400/500/600/700 (Google Fonts CDN)
---

# Template Component System

The template design system as **blocks you place**, not classes you retype. Every component,
pattern and shell is a folder with its own template, styles, props and examples. Pages write
`<ds-button variant="outline" label="Save">` (or `DS.html("button", {...})` from JS) and the
runtime swaps in the exact DS markup. Drift becomes a check error instead of a review comment.

Same look, tokens and class names as the document template (`editor/default-design-system`), so
the customizer's colours, roundness, type, spacing and styles apply to both kinds the same way.

## Build a page

1. In `<head>`: `<link rel="stylesheet" href="<ds>/build/ds.css">` and `<script src="<ds>/build/ds-runtime.js"></script>`.
2. Pick a shell: `ds-app` (signed-in app), `ds-site` (marketing or shop), `ds-auth` (sign-in),
   `ds-phone` (a mobile app screen).
3. Fill it with blocks from `build/CATALOG.md`. Every block lists its props, slots and when to use it.
4. Page CSS styles page classes only (layout grids, spacing between sections). It never selects a DS
   class, and blocks never get inline styles: use props.
5. Raw HTML that no block covers goes in `<ds-custom reason="why">`.

`templates/` holds nine reference pages that show the composition: landing, storefront, app,
dashboard, dense data, document, form, mobile home and sign in.

## Registers

- **Dashboard.** `ds-stat-hero` for the one headline figure, `ds-chart` inside `ds-chart-card`
  (bar, line, area, donut; the legend uses the same series colours), `ds-metric-tile` and
  `ds-kpi-strip` for the secondary figures.
- **Dense data.** `ds-table look="flat"` or `look="dense"` with `cell--num` and `cell--delta` cells,
  `ds-sparkline look="cell"` for row trends, `ds-toolbar` above the table, `ds-grid-badge` and
  `ds-grid-legend` for categorical cells and icon keys. `.tnum` locks tabular figures on any text.
- **Document.** `ds-doc` with `ds-doc-block` paragraphs, headings, lists and quotes; boxless fields
  are `ds-field bare` around `ds-input bare` or `ds-textarea bare`.
- **Mobile.** `ds-phone` with `ds-appbar` first in the screen, `ds-mobile-list` rows, a full-width
  `ds-segmented block`, and `ds-tabbar` in its tabbar slot.
- **Shop.** `ds-topbar look="store"` (categories, search, cart) and `ds-footer look="store"`.

## Principles

- **One primary action per view.** Outline for the rest, text or tertiary for low emphasis.
- **Colour carries meaning.** Brand colours (tag, badge) label things; semantic colours (status,
  alert, toast) report state. Never use a semantic colour for decoration.
- **Controls are pills, surfaces are soft squares.** Buttons, tags, tabs and switches ride the
  pill end of the radius scale; cards and inputs stay at 8 to 16px.
- **Quiet elevation.** 10 percent black shadows, used to lift overlays and section cards only.
- **Sentence case** everywhere; button labels up to four words.

## Tokens (tokens/tokens.css)

```
Ramps      --{primary|secondary|tertiary|error|success|attention|info|neutral}-{50..950}
Surfaces   --surface --surface-default --surface-medium --surface-strong --surface-inverse
Brand      --primary-surface --primary-surface-muted --primary-surface-subtle --primary-fg --primary-border
On-colour  --on-primary --on-secondary --on-tertiary
Text       --fg-default --fg-muted --fg-subtle
Type       --font --font-heading --font-mono; --text-display .. --text-xs; --w-light .. --w-semibold
Space      --space-3xs (2) .. --space-3xl (56), base 16
Radius     --radius-xs (2) .. --radius-2xl (32), --radius-pill
Shadow     --shadow-xs .. --shadow-xl, --shadow-hard
Charts     --series-1 .. --series-5, --chart-grid, --chart-axis
```

Typography utilities from `foundations/typography.css` (`.display`, `.h1` to `.h6`, `.text-s`,
`.text-muted`, `.title-page` ...) may be used on raw text elements.

## Styles and schemes

`themes/dark.css` is the dark scheme (`<html data-theme="dark">`). The other `themes/*.css` are the
style overlays the customizer offers; a project keeps only the style it picked, baked as its
default look. Glassmorphism and analog also carry a small runtime, which the bake moves into
`services/style.js` so it ships inside `build/ds-runtime.js`.

## Changing the design system

Edit a block's folder (`component.json`, `template.html`, `style.css`, `behavior.js`,
`examples.json`) or the tokens, then rebuild: `python3 editor/tools/ds/build_ds.py --ds-dir <ds>`.
Never hand-edit `build/`. The spec is `docs/features/component-ds-format.md`.

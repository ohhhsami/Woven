---
materialId: stockinette-knit
name: Stockinette Knit (V-stitch colourwork, every pixel a stitch)
family: analog
category: textile
surfaceFinish: matte
transparency: opaque
scope: both
fxStack: [pixelate]
pairsPrototypes: [aesthetic-cottagecore, aesthetic-pixel-modern-cozy, aesthetic-positivity-kawaii, style-pixel-bitmap, shell-scrapbook-substrate]
images:
  - src: material-stockinette-knit.png
    reason: Material fidelity sample.
---

# Stockinette Knit (V-stitch colourwork, every pixel a stitch)

A machine- or hand-knitted surface where the stitch IS the pixel: rows of interlocking V-shaped loops in soft wool, colourwork (Fair Isle, jacquard-knit intarsia) drawing shapes and letters at stitch resolution, with a halo of fibre fuzz and a slight bulge between rows. The 2026 "AI fabric touch" / "knitted world" wave turns flat shapes, type and whole scenes into this texture.

**Distinct from** `material-felt`, a non-woven matted sheet with no stitch structure; from `material-jacquard-embroidery`, gold thread woven into silk with sheen; from `material-embroidery-stitch`, thread sewn ON top of a ground fabric - knit has no ground, the loops are the fabric; and from `material-pixel-bitmap`, whose square pixels are hard and flat - a knit pixel is a soft V, half again as wide as it is tall, and edges stair-step in stitch units.

## Physical behavior

**Surface finish**: matte - wool fibre, a faint halo of fuzz catching light at loop crowns

**Transparency**: opaque

**Reacts to light**: soft - each V has a lit crown and shadowed valleys; no specular

**Deforms**: yes - stretches and bulges; a pressed area dimples, rows bow slightly around dense colourwork

**Age / wear**: light pilling and fuzz; a dropped stitch or darned patch as the one wear mark

## Implementation strategies

```yaml
css: |
  /* one knit cell = one V: two leaning ellipses, 12px wide x 8px tall row height */
  .knit {
    --st-w: 12px; --st-h: 8px;
    background-color: var(--yarn, oklch(62% 0.12 25));
    background-image:
      radial-gradient(ellipse 30% 70% at 30% 50%, rgba(255,255,255,0.22), transparent 70%),
      radial-gradient(ellipse 30% 70% at 70% 50%, rgba(255,255,255,0.22), transparent 70%),
      linear-gradient(to bottom, rgba(0,0,0,0.18), transparent 35%, transparent 65%, rgba(0,0,0,0.22));
    background-size: var(--st-w) var(--st-h);
    filter: url(#wool-fuzz);   /* feTurbulence + feDisplacementMap at 0.6-1px */
  }
svg: |
  <pattern> holding one V stitch (two rotated ellipse paths, -18deg and +18deg,
  with inner shade strokes) tiled at stitch size; colourwork = a low-res bitmap
  (e.g. 48x32 cells) where each cell picks the yarn colour of its V; fuzz via
  feTurbulence baseFrequency 0.8 numOctaves 2 + feDisplacementMap scale 1
webgl: |
  pixelate the source to the stitch grid (cell aspect 1.5:1), quantise to 3-6
  yarn colours, then shade each cell with a V-stitch normal map and add a
  fibre-noise halo; slight per-row sine bow for bulge
raster: macro photo of stockinette in a neutral yarn as a multiply tile; AI
  image models (Nano Banana Pro, Seedream) for whole knitted scenes and type
usage: |
  object scope: buttons and badges as knitted patches with a ribbed cuff edge
  (vertical 1x1 rib), headings rendered in colourwork at stitch resolution,
  avatars as knitted portraits
  medium scope: a hero or section ground as one knitted panel with a Fair Isle
  border band, content on a calmer single-colour field
```

## Reactive behaviors

**Light**: soft directional shading baked into each V; no moving highlight

**Highlight**: none - wool has no specular

**Depth**: pressed state dimples the panel (inner shadow + 1px scale-down); hover lifts the fuzz halo slightly

**Parallax**: none

## Common implementation mistakes (avoid these)

- square stitches (knit cells are wider than tall; square cells read as cross-stitch or pixel art)
- smooth anti-aliased curves in colourwork (shapes and letters must stair-step in whole stitches)
- too many yarn colours (real colourwork uses 2-6; photographic gradients break the fabric logic)
- a clean vector V pattern with no fibre fuzz (reads as a print of knitting, not wool)
- body text set in knit (only display type and motifs; keep running text on a plain surface)

## Pairs with (prototype slugs)

- `aesthetic-cottagecore`
- `aesthetic-pixel-modern-cozy`
- `aesthetic-positivity-kawaii`
- `style-pixel-bitmap`
- `shell-scrapbook-substrate`

<!-- image: sample-1.png -->
<!-- reason: representative reference shot of this material -->

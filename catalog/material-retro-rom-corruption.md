---
materialId: retro-rom-corruption
name: Retro rom corruption
family: digital
category: digital-effect
surfaceFinish: matte
scope: medium
fxStack: [pixel-sort, pixelate]
transparency: opaque
pairsPrototypes: [style-pixel-bitmap, aesthetic-pixel-8bit-platformer, aesthetic-pixel-arcade, aesthetic-cyberpunk, aesthetic-acid-graphics]
images:
  - src: material-retro-rom-corruption.png
    reason: Material fidelity sample.
---

# Retro rom corruption

A matte surface and deforms: yes (tiles re-index, palette swaps).

## Physical behavior

**Surface finish**: matte

**Transparency**: opaque

**Reacts to light**: no

**Deforms**: yes (tiles re-index, palette swaps)

**Age / wear**: ageless (feels 1980s console)

## Implementation strategies

```yaml
css: |
  image-rendering: pixelated;
  filter: hue-rotate(var(--rom-shift, 0deg)) saturate(2);
webgl: |
  shader samples a palette LUT texture; randomize indices for sprite tiles
  at random intervals; for the deepest corruption, swap tile-index lookup
  tables mid-frame.
raster: pre-rendered glitched sprite sheets at native 8-bit resolution (256×240)
```

## Reactive behaviors

**Light**: palette swap is the only response (binary)

**Highlight**: pointer-press flips a tile region's palette

**Depth**: stepped only (sprite-sheet frame swap)

**Parallax**: stepped (8-pixel scroll register only)

## Common implementation mistakes (avoid these)

- sub-pixel scroll on glitched tiles (older hardware had no sub-pixel)
- more than 4 colors in a single sprite (sprite limit was 3+transparent)
- non-8×8 tile alignment

## Pairs with (prototype slugs)

- `style-pixel-bitmap`
- `aesthetic-pixel-8bit-platformer`
- `aesthetic-pixel-arcade`
- `aesthetic-cyberpunk`
- `aesthetic-acid-graphics`

<!-- image: sample-1.png -->
<!-- reason: representative reference shot of this material -->

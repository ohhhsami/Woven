---
materialId: lenticular-flip
name: Lenticular Flip (ridged lens over interlaced image strips)
family: analog
category: print
surfaceFinish: glossy
scope: object
fxStack: [pattern-refraction]
transparency: translucent (clear PET lens over print)
pairsPrototypes: [aesthetic-toy-aisle-window-box, aesthetic-y2k-futurism, aesthetic-kawaii-brutalism, style-holographic, aesthetic-gyaru-magazine-glitter]
images:
  - src: material-lenticular-flip.png
    reason: Material fidelity sample.
---

# Lenticular Flip (ridged lens over interlaced image strips)

A glossy ribbed plastic card that shows a different image depending on viewing angle: yes - the picture itself changes as you tilt.

## Physical behavior

**Surface finish**: glossy (clear PET / PETG lens sheet, 75 lpi for flip, 100 lpi for 3D depth)

**Transparency**: translucent (clear lens over an opaque interlaced print)

**Reacts to light**: yes - fine vertical specular stripes run along every lens ridge; a broad sheen sweeps across as the angle changes

**Deforms**: no (rigid card); the image appears to deform between states, with a brief striped "ghost" of both frames mid-flip

**Age / wear**: light - scuffed lens ridges, corner whitening, slight yellowing of PET on old cereal-box prizes and trading cards

## Implementation strategies

```yaml
css: |
  /* Two states sliced into vertical strips; pointer x picks which strip set shows */
  .lent { position: relative; --t: 0; /* 0..1 from pointer or device tilt */ }
  .lent > .a, .lent > .b { position: absolute; inset: 0; background-size: cover; }
  .lent > .b {
    -webkit-mask: repeating-linear-gradient(90deg, #000 0 3px, transparent 3px 6px);
    opacity: clamp(0, calc((var(--t) - 0.35) * 4), 1);   /* fast snap, not a crossfade */
  }
  .lent::after { /* lens ridges + moving sheen */
    content: ""; position: absolute; inset: 0; pointer-events: none;
    background:
      repeating-linear-gradient(90deg, rgba(255,255,255,0.10) 0 1px, transparent 1px 3px),
      linear-gradient(100deg, transparent calc(var(--t)*100% - 15%), rgba(255,255,255,0.35) calc(var(--t)*100%), transparent calc(var(--t)*100% + 15%));
    mix-blend-mode: screen;
  }
webgl: |
  per-pixel: lens index = floor(uv.x * lpi); local = fract(uv.x * lpi);
  frame = floor(clamp(tilt + (local - 0.5) * spread, 0., 0.999) * nFrames);
  sample frame texture; add ridge specular = pow(abs(sin(local*PI)), 40.) * sheen
raster: interlaced flip pair from a lenticular print scan as ground truth
```

## Reactive behaviors

**Light**: ridge highlights brighten and a broad sheen band travels with the tilt

**Highlight**: --t drives sheen position; on mobile map DeviceOrientation gamma, on desktop pointer x across the card

**Depth**: optional 3D mode, 3-4 layers offset in x by tilt at different rates (foreground moves most)

**Parallax**: inside the card only; the card frame itself stays flat

## Common implementation mistakes (avoid these)

- a smooth opacity crossfade between images (real lenticular snaps, with a short striped transition)
- missing ridge lines (without the visible ribbing it reads as a hover swap)
- horizontal ridges on a card meant to flip left-right (the ribs run perpendicular to the tilt axis)
- more than three frames in flip mode (it turns to mud; use morph or 3D mode instead)
- applying it to body text (text only works as large, bold, high-contrast frames)

## Pairs with (prototype slugs)

- `aesthetic-toy-aisle-window-box`
- `aesthetic-y2k-futurism`
- `aesthetic-kawaii-brutalism`
- `style-holographic`
- `aesthetic-gyaru-magazine-glitter`

<!-- image: sample-1.png -->
<!-- reason: representative reference shot of this material -->

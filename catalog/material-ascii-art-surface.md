---
materialId: ascii-art-surface
name: ASCII Art Surface (text-as-pixel)
family: digital
category: digital-effect
surfaceFinish: matte
scope: medium
fxStack: [ascii]
transparency: opaque
pairsPrototypes: [recipe-terminal-on-web, aesthetic-web-brutalism]
images:
  - src: material-ascii-art-surface.png
    reason: Material fidelity sample.
---

# ASCII Art Surface (text-as-pixel)

A matte surface.

## Physical behavior

**Surface finish**: matte

**Transparency**: opaque

**Reacts to light**: no

**Deforms**: no

**Age / wear**: ageless

## Implementation strategies

```yaml
css: |
  font-family: ui-monospace, 'IBM Plex Mono';
  line-height: 1;
  letter-spacing: 0;
  white-space: pre;
webgl: |
  Quantize image luminance to an ASCII charset, render
  to a font-grid canvas. Charset density carries luminance.
raster: pre-rendered ASCII PNG for static content
```

## Reactive behaviors

**Light**: pointer can resample the ASCII density

**Highlight**: cursor-position changes character density

**Depth**: none

**Parallax**: stepped

## Common implementation mistakes (avoid these)

- proportional font (must be monospace)
- line-height > 1

## Pairs with (prototype slugs)

- `recipe-terminal-on-web`
- `aesthetic-web-brutalism`

<!-- image: sample-1.png -->
<!-- reason: representative reference shot of this material -->

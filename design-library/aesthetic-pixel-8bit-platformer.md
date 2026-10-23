---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-pixel-8bit-platformer-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-pixel-8bit-platformer-isolated.png
    reason: Signature motif, isolated.
---
# 8-bit platformer pixel art (aesthetic)

**Tag:** `aesthetic`

## Cultural identity

Mid-1980s home consoles built side-scrolling worlds from repeated tiles and tiny sprite palettes. Keep the figure legible against a flat sky and give every prop a distinct silhouette.

## Palette anchor

Pick ONE 4-color sub-palette per 16×16 region - never blend across regions. Era-defining anchors:

- Sky blue `#6B8CFF` (8-bit $22) - a classic overworld color
- Sprite red `#E52521` / brick brown `#B53120`
- Pipe green `#00A800`
- Coin gold `#FBD000` - for highlights, never gradients
- 8-bit greys `#7C7C7C` / `#BCBCBC` / `#FCFCFC` - castle stone 3-step ramp, no in-betweens

Underground swaps backdrop to `#000000`; castle stages use `#3F3F7F` stone on void. The discipline is what reads as 8-bit - not the specific hues.

## Decoration motifs

- ?-block, brick, pipe, cloud, coin, 1-UP mushroom, fire flower icons
- HUD strip with monospace caps: SCORE / TIME / WORLD / LIVES
- Hard 1px black drop-shadow on all text (zero blur)
- Selective 2px black sprite outlines or no outlines - pick one and commit
- console dialog box: 4px white outer border + 2px black inner
- Everything snapped to an 8px grid; 16×16 attribute blocks visible if you squint

## Voice register

ALL CAPS, terse, score-screen cadence. "PRESS START", "1-UP", "WORLD 1-1", "TIME 400", "GAME OVER". No sentences. Punctuation limited to `!` and `×`. Microcopy reads like a status bar, not a paragraph.

## Failure mode

Smooth-edged "pixel" sprites rendered at fractional zoom (sub-pixel blur), Inter body text leaking into the HUD, rounded corners on a `#6B8CFF` background - AI 8-bit cosplay. Or applying the 8-bit 4-color rule to a mono-green brief and drifting into handheld territory. Or using more than 4 colors in a single 16×16 region - instantly reads as "16-bit or later," not 8-bit.

## Best for

Nostalgia games and retro-jams, 80s / early-90s pop-culture brands, score-driven micro-apps, chiptune artist sites, indie game studio landing pages, anything where the audience grew up holding a grey rectangular controller. Also fits gamified habit / streak apps that want a console-childhood cue.

## Pairs well with

- Shells: `shell-mobile-app` (8-bit screen proportions translate cleanly), `shell-bento-grid` (HUD-block reading), `shell-hero-stack` (title-screen cadence), `shell-terminal-frame` (CRT framing), `shell-centered-column` (single-stage focus)
- Styles: `style-pixel-bitmap` (the canonical pairing - bitmap raster, integer scaling, stepped motion)

---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-pixel-modern-cozy-isolated.png
    reason: Signature motif, isolated.
---
# Modern cozy pixel art (aesthetic)

**Tag:** `aesthetic-pixel-modern-cozy`

## Cultural identity

Indie farming and exploration games kept the grid of older consoles and expanded the palette. Painted skies, seasonal colors and small animations make familiar locations feel lived in.

## Palette anchor

- Cool nature greens - Pelican grass `#3a6a4d`, teal-shadow `#2a5a52`
- Sky / water blues - sky `#6ec1e4`, dusk `#2a3a5e`, Junimo accent `#59c9f1`
- Warm accent reds/yellows - Madeline red `#e85a3c`, lantern yellow `#ffd921`, maroon-shadow `#7a2238`
- Warm dirt-grey ramp - `#3a2e2a` → `#6b574a` → `#a89683` → `#e8dcc4` (parchment HUD), never neutral grey

Shadows are *hue-shifted*, never black. The world is *cool* and saturated, never sepia.

## Decoration motifs

- Pixel-locked sprites at 32-48px, hand-pixeled icons (never Lucide/Feather)
- Nine-slice parchment panels with 1px hard two-tone borders
- 2x2 ordered-dither gradients between sky bands - never smooth gradients
- Parallax layers, day/night colour-cycle tint, firefly/sparkle 2x2 white squares
- Dialogue strips with portrait + character name plate
- Forbidden: gaussian blur, smooth gradients, anti-aliased outlines, isometric grid, pillow-shaded rims

## Voice register

Warm, lowercase-friendly, NPC-personality. Exclamation marks allowed; em-dashes for beats. HUD labels are terse and lowercase (`stamina`, `gold`, `day 1`). Dialogue body reads like a friend telling you about their day - "Welcome to the valley!" not "USER_GREETING_01".

## Failure mode

The instant-AI-pixel tell: 32px character beside 8px HUD icon beside 4px font (pixel-size drift); m6x11 rendered at 13.5px so it antialiases; pillow-shaded rim on every sprite; warm sepia wash instead of cool pet greens; `border-radius: 8px` on dialogue boxes; `box-shadow: 0 4px 12px rgba(0,0,0,.2)` gaussian drop-shadow. Any one of these collapses the genre into AI-pixel cosplay.

Sepia and "retro warm filter" are the cardinal sins - this aesthetic is *cool* and saturated, not nostalgic-brown.

## Best for

- Farming / cozy-life sims and their companion apps
- JRPG-flavoured habit trackers, journals, garden / pet apps
- Indie game launchers, indie-adjacent storefronts
- Achievement & progression dashboards where warmth and craft beat density
- Worldbuilding / character-led products where an NPC voice fits

## Pairs well with

- Shells: shell-mobile-app, shell-two-column-app, shell-three-column-app, shell-top-bar-canvas, shell-hero-stack, shell-canvas-floating
- Styles: style-pixel-bitmap, style-flat-design (sparingly, for menu chrome)

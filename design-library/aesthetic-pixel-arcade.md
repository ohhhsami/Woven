---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-pixel-arcade-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-pixel-arcade-isolated.png
    reason: Signature motif, isolated.
---
# Arcade Cabinet pixel / alien shooter era (aesthetic)

**Tag:** `aesthetic-pixel-arcade`

## Cultural identity

Arcade cabinets from the late 1970s and early 1980s used high contrast to pull a player across the room. The earliest screens put colored strips over monochrome phosphor. Later ones used tiny indexed palettes and luminous sprites.

## Palette anchor

Two canonical sub-palettes, never blended:

**Early arcade monochrome + cellophane (1978-79):**
- Ink black `#000000`
- Phosphor white `#fcfcfc`
- Top cellophane strip `#d8261c` (UFO/score zone)
- Bottom cellophane strip `#1ea033` (player/bunker zone)

**Early arcade indexed RGB (1980-82):**
- Paper white `#fcfcfc`
- Navy playfield `#1717a8`
- Signal yellow `#fcc92f`
- Signal red `#dc291e` / `#ff0200`
- Soft pink `#e2a484`
- Bright orange `#fb8113`
- Sky `#98cad3`

Greys are **forbidden** - the era had no greyscale ramp. Midtones come from 2×2 checkerboard dithering between two indexed colours, never from a `#7c7c7c`-style grey.

## Decoration motifs

- The **cabinet bezel as frame** - wooden surround `#3a2418` with yellow trim, a top marquee plate, a bottom control panel.
- **Airbrushed bevelled-block lettering** on the marquee - drop-shadow chrome, the only place display type lives.
- **Cellophane overlay strips** on monochrome playfields (alien shooter) - red top band, green bottom band, never a flat single colour.
- **Scanlines** - 1px horizontal black stripes at ~25-50% opacity over the playfield.
- **CRT vignette** - radial darkening at the corners, faked with `radial-gradient`, never a `filter: blur()`.
- **Indexed sprite grid** - every glyph and motif aligned to an 8×8 or 16×16 cell, no sub-pixel placement.
- **In-bezel HUD vocabulary** - "HI-SCORE", "1UP", "CREDIT 00", "INSERT COIN", "READY!", "GAME OVER", "PUSH START", "EXTEND".

## Voice register

SHOUTED ALL-CAPS in the arcade vernacular. Never sentence case, never lowercase, never marketing copy. English-only (the period ROMs were ASCII-limited). The voice is the attract-mode loop and the high-score table - terse, imperative, scoring-obsessed: "INSERT COIN" / "1UP" / "HI-SCORE 050000" / "PLAYER 1 READY" / "BONUS LIFE AT 10000".

## Failure mode

Press Start 2P at 14px on a charcoal `#1a1a1a` card with `border-radius: 8px`, a soft `0 4px 12px rgba(0,0,0,0.2)` drop shadow, one lone CRT scanline overlay, a neon-pink-and-cyan synthwave grid in the background, and an antialiased SVG maze-game icon next to the real pixel text - that's console-era / synthwave cosplay wearing an arcade-font hat. The other tell: SVG sprites with anti-aliased edges, `border-radius` on anything, a `#7c7c7c` 8-bit grey ramp (wrong era - that's 1983+ console palette), or smooth `cubic-bezier` motion (the era had no compositor, only stepped frame swaps).

## Best for

- Arcade revivals, coin-op museum sites, pinball nostalgia.
- Pre-1983 game-history microsites and brand throwbacks.
- Chiptune releases that genuinely sit in the 1978-82 era - not 1986+ synthwave.
- Any product committing fully to the cabinet-as-frame metaphor - not borrowing one sprite for flavour.

## Pairs well with

- Shells: `shell-mobile-app` (portrait CRT viewport reads natively as a cabinet screen), `shell-terminal-frame` (the bezel reads as a frame), `shell-centered-column` (a single tall playfield), `shell-top-bar-canvas` (marquee strip + playfield + control panel reads as the three canonical cabinet zones).
- Styles: `style-pixel-bitmap` (the visual treatment is mandatory - integer scaling, `image-rendering: pixelated`, indexed colour, 2px hard shadows, stepped 1-2 Hz motion). The aesthetic is incompatible with `style-glassmorphism`, `style-aurorism`, `style-neumorphism`, `style-claymorphism`, `style-holographic`, `style-liquid-glass`, or any treatment that requires blur, curves, or sub-pixel rendering.

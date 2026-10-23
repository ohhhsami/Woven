---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-rgb-gamer-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-rgb-gamer-isolated.png
    reason: Signature motif, isolated.
---
# RGB Gamer (aesthetic)

**Tag:** `aesthetic`

## Cultural identity

Backlit keyboards and translucent computer cases brought saturated lighting into otherwise dark gaming setups. Give each color a physical source and use the layout to echo the hardware.

## Palette anchor

- Ink near-black: `#07090C` base, `#14171C` surface, `#1B1F26` raised
- Hairline: `#2A2F38`
- Text: `#E6E8EC` body, `#8A93A1` muted
- Pick **ONE** saturated accent and commit:
  - electric green `#44D62C`
  - ROG Red `#DE272C`
  - Chroma Cyan `#00F7FF`
  - Sim-rig Amber `#FFB020`
- Rainbow only as a payload gradient on a **single** divider, progress fill, or Chroma demo strip: `#FF2D55 → #FFB020 → #44D62C → #00F7FF → #B14CFF`

## Decoration motifs

- Per-device tile rail (icon-only, one active dot)
- Inline LED status dot - single hue, slow 6s breathing on the active row only
- Chamfered hero card (one per view, never on every button)
- Tracked uppercase section labels - `+120` letter-spacing, 12px
- Mono numerals for any reading: DPI, Hz, RPM, °C, hex codes
- Optional 1px gradient border on the single hero card
- Forbidden: circuit-board SVG backgrounds, neon grid grids, lens flares, hue-rotate on the page, glitch-shake on titles, emoji flames

## Voice register

Terse spec-sheet, avionics-adjacent. Verbs are `ENGAGE`, `SYNC`, `CALIBRATE`, `BIND`, `PROFILE`. Readings sit naked: `TRUE 8000 Hz · 26K DPI · OPTICAL`. No exclamation marks. Never use "gamer" as an adjective. Never "epic", "next-level", "unleash". The operator is competent; the copy respects that.

## Failure mode

Treating RGB as the visual style instead of as the brand-accent payload on a calm dark shell. The cheap version stacks: rainbow gradient text, chamfered clip-path on every button, 20px glow on every border, Orbitron + Audiowide + Press Start 2P competing in the same heading, a tiled circuit-board SVG behind everything, three accent colors on one screen, hue-rotate animation on the page background. The result reads as a 2008 modding-forum signature, not a 2024 control surface.

## Best for

- Gaming peripheral product pages and configurators (keyboards, mice, headsets)
- Custom-PC builder flows and BOM reviewers
- Esports team dashboards and stat pages
- Streamer / DJ control panels
- Sim-rig and flight-stick telemetry
- Mech-keyboard community sites
- Any product where the hardware itself is the identity

## Pairs well with

- Shells: `shell-three-column-app`, `shell-two-column-app`, `shell-top-bar-canvas`, `shell-bento-grid`, `shell-canvas-floating`
- Styles: `style-dense-mono-dark`, `style-flat-design`, `style-neubrutalism` (only if the chamfer/border instinct is dialled way down)

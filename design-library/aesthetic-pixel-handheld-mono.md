---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-pixel-handheld-mono-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-pixel-handheld-mono-isolated.png
    reason: Signature motif, isolated.
---
# Handheld monochrome pixel art (aesthetic)

**Tag:** `aesthetic-pixel-handheld-mono`

## Cultural identity

A first-generation handheld screen offered four values, a small tile grid and little contrast. Clear silhouettes, double-line borders and terse labels made a whole world readable in the palm of a hand.

## Palette anchor (DMG-01)

The locked 4-stop palette - used as discrete tokens, never interpolated; the only legal "gradient" is a 2×2 Bayer dither between two adjacent shades:

- `#9BBC0F` - paper (lightest, the background; never white)
- `#8BAC0F` - mid (substitutes for "light grey")
- `#306230` - shadow (substitutes for "dark grey")
- `#0F380F` - ink (darkest, the type)

There are no greys, no accents. Emphasis comes from inverting a tile (ink-on-paper becoming paper-on-ink) or from a 1-frame blinking cursor. Page background outside the LCD area is black - the canvas is letterboxed, never stretched.

## Decoration motifs

- The handheld double-line text frame: 2px outer + 1px gap + 1px inner
- The flashing ▼ "more text" cursor at the end of any dialog that continues
- 8×8 sprite icons aligned hard to the tile grid (item icons, party portraits, status badges)
- Scanline / dither overlay as the only acceptable "texture"
- Inset-pixel "rounded" corners faked at the 8×8 corner tile - never CSS radius
- 1px shadow tile along bottom-right of a window to fake depth - never blurred
- Screen-wipe transitions via 4-step dither cascade, never opacity

Forbidden as decoration: any curve not traced pixel-by-pixel, sub-pixel positioning, opacity below 1.0, colours outside the 4 stops, aspect ratios other than 10:9 (160:144).

## Voice register

Terse. ALLCAPS where the medium allows. Name length capped at ~10 characters. Exclamation marks are content, not decoration. "SPARK USED THUNDERBOLT!" - not "The creature unleashed a thunderbolt attack."

Microcopy direction: the voice of the ROM, not the voice of the manual.

## Failure mode

AI-generated "pixel art" with anti-aliased edges, five-plus unique greens, soft drop-shadows, Press Start 2P set at 12px (that font is 8-bit-era 4-px-cap; this aesthetic is 7-px-cap), CSS gradients in place of Bayer dithering, and the LCD stretched to fill the viewport instead of integer-scaled and letterboxed. That is 8-bit-cosplay-in-green, not handheld. The other tell: using #9BBC0F somewhere on a page that otherwise has a white background - the swamp green only reads as handheld when the whole 160×144 frame commits.

## Best for

Nostalgia-coded indie tools, retro game UIs, status/dashboard widgets where extreme constraint reads as charm, anything aimed at the indie handheld demographic, hobby trackers, small personal sites, jam game landing pages.

Bad for: anything requiring colour hierarchy, photographic content, accessible body copy at scale, or a brand that needs to feel premium rather than scrappy.

## Pairs well with

- Shells: `shell-mobile-app` (the native frame - a 160×144 LCD is essentially a tiny phone), `shell-terminal-frame` (the letterboxed-LCD-on-black reads as a terminal cousin), `shell-centered-column` (single LCD centred in dark page)
- Styles: `style-pixel-bitmap` (the canonical render)

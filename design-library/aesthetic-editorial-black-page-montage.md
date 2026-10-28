---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-editorial-black-page-montage-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-editorial-black-page-montage-isolated.png
    reason: Signature motif, isolated.
---
# Editorial black page montage (aesthetic)

**Tag:** `aesthetic-editorial-black-page-montage`

## Cultural identity

The magazine of the first postwar generation, laid out like a film edit. Fleckhaus treated the spread as a montage cut: one photograph cropped so tight it becomes abstract (an eye, a knee, a hand on a cigarette), set against a slab of pure black or pure white that is just as deliberate as the picture. The grid is rigid (12 narrow columns, text always locked to it) but what sits on it is restless: scale jumps of 10x between neighbouring images, a single headline word running the full width, a black vertical bar on the right page echoing a column of text on the left.

The stance is **sober grid, provocative content**. Unlike `aesthetic-swiss-modernist`, which disappears behind its grid, this style uses the grid as a stage for confrontation: sex, war, jazz, youth. Unlike `aesthetic-monochrome-tech-editorial`, the photography is of people and bodies, not hardware, and black is used as an active compositional mass rather than a ground.

The defining gesture is **the black slab**: a full-height block of solid black that carries nothing, placed so it pushes the photo and the headline into tension.

## Palette anchor

Black and paper do 95% of the work; colour arrives once per spread, if at all.
- Press black `oklch(13% 0 0)` - covers and slabs, flat, never a gradient
- Coated paper `oklch(97% 0.005 90)` - slightly warm white, not screen white
- Photo greys: full b/w range, contrast pushed so mid-greys are rare
- One headline accent per spread, from Fleckhaus's cover repertoire: signal red `oklch(58% 0.22 28)`, egg-yolk yellow `oklch(86% 0.17 92)`, or cyan `oklch(72% 0.13 220)`
- The cover trick: one typeface, the same headline word, set twice in two contrasting colours on black

## Decoration motifs

Almost none in the decorative sense; the "ornament" is composition:
- Black slabs and white voids sized to whole grid columns (3, 6 or 9 of 12)
- Extreme crops: a face cut at the eyebrows, a single hand filling half a spread
- Repetition: the same photograph repeated 4-12 times in a strip, like a contact sheet
- Scale shock: one image at full bleed, its neighbour the size of a stamp
- Headline type: an ultra-condensed heavy grotesque (Schmalfette Grotesk; web stand-in Anton or League Gothic) set tight, often in lowercase, at 15-25% of the page height
- Body: narrow justified columns in a plain roman, small, with generous column gutters; sources name only the headline face, so any neutral book serif (Times New Roman, Source Serif) is a stand-in, not a documented historical choice
- Occasional psychedelic illustration panel (late 60s) treated as just another photo-sized block

## Voice register

Direct, curious, slightly provocative, addressed to "you, twenty". Short declarative headlines (`the pill.`, `jazz at 3 a.m.`, `who are we?`), lowercase where possible, no exclamation marks. The confidence of a magazine that assumes its reader is smart and impatient. Never corporate, never cute.

## Failure mode

Grey "black" (`#222` with a soft shadow), rounded image corners, photos in colour or with filters, a centred hero with a gradient overlay, Inter at 48px instead of a truly condensed heavy face, and evenly sized image tiles in a tidy bento grid. If every image is the same size, you have built a stock gallery, not a montage. If the black has no job (it is just "dark mode"), the register is gone.

## Best for

- Photography portfolios, documentary and reportage projects
- Culture magazines, festival and film programmes, music journalism
- Fashion and youth brands that want gravity rather than hype
- Long-form storytelling where each scroll-section is a "spread"

## Pairs well with

- Shells: `shell-editorial-broken-grid`, `shell-horizontal-scroll-stage`, `shell-hero-stack`
- Styles: `style-oversized-neo-grotesque`, `style-bold-display`, `style-raster-cutout`
- Recipes: `recipe-editorial-magazine`

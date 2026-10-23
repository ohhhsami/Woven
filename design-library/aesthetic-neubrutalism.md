---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-neubrutalism-isolated.png
    reason: Signature motif, isolated.
---
# Neubrutalism (cultural moment) (aesthetic)

**Tag:** `aesthetic`

## Cultural identity

Independent web designers pushed back against soft shadows and interchangeable startup pages. Flat fills, visible outlines and offset shadows make controls feel direct and tactile.

## Palette anchor

- Ink - pure `#000000` (never `#222`, never `oklch(20% 0 0)`)
- Paper - warm off-white `#FFFDF5` or pure `#FFFFFF`
- One committed primary from: yellow `#FFD23F`, hot-pink `#FF6B9D`, electric-blue `#74B9FF`, lime `#BFFF00`, lilac `#C3B1E1`
- At most one secondary accent
- Greys are forbidden in body work - everything is paper, ink, or accent

Three or more accents on one screen is the genre tell of cheap imitation.

## Decoration motifs

- Sticker-style hand-drawn SVG: squiggles, stars, asterisks, arrows, at `stroke: 3-4px #000`
- Placed at deliberate angles (`rotate(-8deg)`), often overlapping card borders
- Halftone dot fills as section backgrounds
- 24px black-dot grid as the only acceptable pattern
- Emoji only at oversized scale (96px+) treated as graphic, never inline with text
- Lucide-style 1.5px stroke icons are forbidden - they betray the system

## Voice register

Blunt, declarative, lowercase-defiant or ALL-CAPS shouting:
- "ship it."
- "BUY NOW"
- "we made software for people who give a damn"
- "no subscriptions. no bullshit."

Contractions welcome. Never marketing-flat ("Empower your workflow today"). Never enterprise-genteel ("Solutions for modern teams"). The voice matches the visual confidence - if the copy hedges, the shadows look pasted-on.

## Failure mode

The single tell: any `box-shadow` with non-zero blur. The moment a soft `0 2px 8px rgba(0,0,0,0.1)` leaks back in, the whole system collapses into "flat design with thicker borders."

Other tells of cheap imitation:
- Every element gets the identical `5px 5px 0 0 #000` shadow with no size hierarchy - floating-card chaos
- Four accents on one page instead of one committed chromatic
- `border-radius: 8px` sneaking in on "just the buttons"
- Inter 14px doing all type work with no display-face contrast (the size gap IS the genre)
- Yellow `#FFE500` text on white failing 4.5:1 contrast
- The press interaction missing, so cards look pasted rather than liftable
- Pill-radius tags (`border-radius: 9999px`) - disqualifying even on chips

## Best for

Indie creator tools, bootstrapped SaaS landing pages, design-tool marketing, dev-tool conf pages, open-source project sites, music/podcast/festival microsites, no-code platforms, GenZ DTC brands - anything that wants to read as "made by people, not committees."

Refuse for finance, healthcare, enterprise dashboards, or any product where information density beats personality. The genre lives on landing pages and dashboards-as-marketing, not in inspectors.

## Pairs well with

- Shells: `shell-hero-stack`, `shell-bento-grid`, `shell-editorial-broken-grid`, `shell-centered-column`, `shell-mobile-app`
- Styles: `style-neubrutalism`, `style-flat-design`, `style-bold-display`, `style-oversized-neo-grotesque`

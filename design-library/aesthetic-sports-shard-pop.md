---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-sports-shard-pop-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-sports-shard-pop-isolated.png
    reason: Signature motif, isolated.
---
# Sports shard pop (aesthetic)

**Tag:** `aesthetic-sports-shard-pop`

## Cultural identity

A large sporting event needs a graphic system that can move from ticket stubs to stadium screens. Build a family of angular fragments, use them to crop action photography, and carry their slant into the type.

## Palette anchor

Magenta leads; one partner per section, never all four at once outside the emblem. Values are approximations from published artwork, not official specs.
- London magenta `oklch(56% 0.26 355)` - the venue and wayfinding flood
- Shard orange `oklch(70% 0.19 50)`
- Shard green `oklch(80% 0.21 130)` - acid, nearly lime
- Shard blue `oklch(65% 0.15 235)`
- Deep purple `oklch(32% 0.13 300)` - ground for night sessions and wayfinding panels
- White `oklch(99% 0 0)` for type on colour; black only for small print

Per-sport pairing rule: pick two (magenta + orange for athletics energy, blue + green for aquatics) and keep them for the whole section.

## Decoration motifs

- Shard windows: irregular polygons via `clip-path: polygon()` holding photography or video; never rectangles or circles
- Radiating shard field: a grid-derived burst of thin wedge shapes fanning from one off-centre focal point, two colours, used as hero backgrounds and section dividers
- Overlapping translucent shards in multiply where two colours cross
- Slanted headline type: angular, curve-free letterforms (2012 Headline is proprietary; draw display words as SVG polygons, or stand-in Chakra Petch 700 skewed -8deg), body in Futura (stand-in Jost); sources name only these two faces
- Ticket and accreditation furniture: tall pass shapes with shard-cut corners, session codes, seat rows
- Sport pictograms as solid silhouettes sliced by a single shard edge, two-colour per sport

**Raster required:** the full-colour sports and crowd photography inside the shard windows; the shards themselves are pure vector.

## Voice register

Inclusive, energetic, slightly cheeky public-campaign copy: `Everyone's Games.`, `Inspire a generation`, `Get set.`, `Session 14 - Evening`. Short imperative headlines, a lot of numbers (dates, sessions, seats). Never luxury, never ironic, never solemn.

## Failure mode

Rounding the corners or making the shards regular triangles (it turns into a 2010s low-poly wallpaper). Using all four colours at full strength on every screen. Pastel or muted versions of the palette, which kill the deliberate clash. Putting a rectangle photo next to a shard instead of inside it. Strobing colour-cycle animations: the 2007 film was pulled over photosensitive-epilepsy fears, so animate shard position and reveal, never flash rates above 3 per second.

## Best for

- Sports events, marathons, school and community games, fan zones
- City festivals, cultural seasons, public campaigns with a youth target
- Ticketing, schedule and wayfinding apps for big venues
- Brand-toolkit demos where one shape system must flex across sponsors

## Pairs well with

- Shells: `shell-hero-stack`, `shell-bento-grid`, `shell-editorial-broken-grid`
- Styles: `style-bold-display`, `style-raster-cutout`, `style-oversized-neo-grotesque`
- Recipes: `recipe-bento-marketing`, `recipe-y2k-memphis-loud`

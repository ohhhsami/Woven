---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-endless-mirror-grid-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-endless-mirror-grid-isolated.png
    reason: Signature motif, isolated.
---
# Endless mirror grid (aesthetic)

**Tag:** `aesthetic-endless-mirror-grid`

## Cultural identity

Radical architectural collage of the late 1960s took the modernist grid to an impossible scale. Extend one white gridded structure across a found landscape, using perspective and tiny people to make its scale legible.

## Palette anchor

Archival photo tones plus the grid's two values; colour comes only from the photograph.
- Grid white `oklch(97% 0.004 95)` - laminate white, never pure screen white
- Grid line black `oklch(18% 0 0)` - hairline, 1px at desktop, constant pitch
- Faded photo sepia `oklch(68% 0.04 70)` and silver grey `oklch(62% 0.01 250)` - the found-photo range
- Faded sky cyan `oklch(78% 0.06 220)` - the one colour that recurs in the hand-tinted collages
- Optional Quaderna variant: green grid line `oklch(55% 0.12 150)` on white (documented vintage colourway)

No accent colour in the UI chrome; buttons and panels borrow the grid itself.

## Decoration motifs

- Perspective grid planes: white surfaces ruled with square cells (CSS `repeating-linear-gradient` in a `perspective()` transform, or SVG), extending to the horizon over a photo
- Flat Quaderna grid at a fixed pitch (3 cm in print, 24px on screen) wrapping cards, buttons and table surfaces so lines continue across edges and corners
- Collage figures: small cut-out b/w people with a thin white scissor margin, standing or sitting on the grid
- Photomontage seams: the grid slab cut cleanly into a mountain, a river, a skyline; slight paper edge and glue shadow
- Storyboard frames: numbered square panels with short typed captions, like the Fundamental Acts films
- Type: a plain neutral grotesk in small caps for titles (stand-in Helvetica Neue or Inter Tight at modest sizes), typewriter for captions and numbering (stand-in IBM Plex Mono); sources document the images, not a house typeface, so treat these as stand-ins
- Section headers as project titles with year: `THE CONTINUOUS MONUMENT, 1969`

**Raster required:** the archival landscape and city photography and the cut-out figures; the grid itself is pure CSS or SVG.

## Voice register

Calm, declarative, faintly ironic manifesto prose: `Life without objects.`, `The grid continues.`, `Fig. 7 - Life on the supersurface`, `You can go anywhere and stop anywhere.` Numbered statements and figure captions. Never salesy, never playful-cute; utopia delivered with a straight face.

## Failure mode

A glowing neon neon grid grid on black (that is `aesthetic-synthwave-outrun`). A generic graph-paper background behind ordinary cards with no photograph (that is a notebook theme). Grid lines that change pitch, wobble or skip at component edges (the grid must be continuous and indifferent). Glossy 3D-rendered landscapes instead of found, faded photographs. Adding brand colour buttons breaks the neutral-grid ideology.

## Best for

- Architecture, urbanism and design studios, exhibitions and archives
- Speculative-design, research and think-tank sites, essays about systems and infrastructure
- Furniture and object brands with a radical-design pedigree
- Maps, spatial and planning tools that want a conceptual rather than technical register

## Pairs well with

- Shells: `shell-horizontal-scroll-stage`, `shell-infinite-canvas`, `shell-editorial-broken-grid`
- Styles: `style-restrained-hairline`, `style-raster-cutout`, `style-micro-text-frame`
- Recipes: `recipe-editorial-magazine`, `recipe-swiss-grid`

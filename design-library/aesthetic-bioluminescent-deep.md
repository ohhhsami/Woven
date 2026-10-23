---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-bioluminescent-deep-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-bioluminescent-deep-isolated.png
    reason: Signature motif, isolated.
---
# Bioluminescent Deep (aesthetic)

**Tag:** `aesthetic-bioluminescent-deep`

## Cultural identity

Life glowing in the dark: deep-ocean (jellyfish, medusae, plankton trails) or enchanted-forest (fireflies, lantern flora) organisms as the only light source in a void-black world. The register says "alive, rare, self-powered" - organic luminescence instead of neon wiring, which is what separates it from `aesthetic-cyberpunk` (urban, electric, gridded). Nothing here is hardware; even tech metaphors are rendered as creatures and spores. The mood is hushed wonder - an abyss dive, not a rave.

The defining gesture is **the glowing organism** suspended in negative space, its light falling off into true black, particles drifting around it like marine snow.

**Palette anchor:** abyss black `#02050a` - `#04101c`, organism glow cyan `#3ee8ff` / biolum blue `#2e7cff` / jade `#2effb4`, warm variant firefly `#ffd86b`, membrane translucency whites `#dffaff` at low opacity, ink `#e8f4f8`, muted `#5d7888`.

## Motifs / imagery vocabulary

- ONE hero organism: jellyfish, siphonophore, glowing totem/flora - translucent, self-lit, tendrils trailing.
- Marine snow / spore particles drifting slowly (particle-2d/gl territory for live versions).
- Light falloff physics: the glow illuminates nearby water/air, then TRUE black - no ambient fill.
- Depth cues: faint silhouettes of further organisms, scale unknown.
- Tendril/trail lines as the decorative rule vocabulary (fine, organic, curving).
- Optional depth meter / dive HUD chrome for journey formats.

**Raster required:** the organism (photo `surreal-tableau` deep-sea variant, or 3D translucent-material renders). Translucent membranes + subsurface glow are beyond CSS; a radial-gradient blob reads as a lava lamp, not a creature.

## Voice register

Hushed, naturalist, slightly awed: "What grows in the dark." "Signals from the deep." Depth/discovery metaphors over speed metaphors. Never horror framing - the deep is generative, not threatening.

## Failure mode

Neon-blue gradient blobs + glow text-shadow on everything + dense starfield = crypto template. The discipline: ONE organism, physically plausible light falloff, particles sparse, all other UI matte and dark. If the glow doesn't come from something ALIVE, it's just neon.

## Best for

Deep-tech and research ventures, biotech/longevity, ocean and climate science, meditation and sleep products, generative-AI brands wanting "emergent life" metaphors, immersive exhibition pieces.

## Pairs well with

- **Shells:** `shell-scroll-journey-scene` (the dive, canonical), `shell-hero-stack`, `shell-canvas-floating` (organism field).
- **Styles:** `style-restrained-hairline` dark, `style-editorial-italic-accent` (*alive* as the accent), fine mono for depth labels.
- **Aesthetic kin:** `aesthetic-cyberpunk` (electric opposite - useful contrast check), `aesthetic-defi-cosmic` (mystic cousin).
- **Photo/Illust:** photo `surreal-tableau`; illustration `particle-figure` (creatures-from-particles live variant); particle-gl drawer for marine snow.

---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-cyan-water-noir-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-cyan-water-noir-isolated.png
    reason: Signature motif, isolated.
---
# Cyan water noir (aesthetic)

**Tag:** `aesthetic-cyan-water-noir`

## Cultural identity

Use a cyan, navy and white palette for a slow, reflective game interface. Let portraits appear through a moving water surface. Gentle refraction and asymmetric crops suggest memory and distance.

## Palette anchor

- **Seaside cyan** `#1FC2D9` → `#5FDDEC` - primary brand chromatic (modernized from original water noir's navy)
- **Reload navy** `#0A1E3D` - dark substrate, the deep-end of the pool
- **Glass shard white** `#EAF5F9` - text and reflection-highlight color (cool-cast white, never warm)
- **Armband red** `#D62B30` - the single warm accent, used sparingly
- **Bubble pale** `#A8D4DC` - secondary highlight tone
- **Pure black** `#000510` - text contrast and shadow base

Three-color discipline like heist pop, but cyan-navy-paper instead of red-black-paper. The armband red appears as a single accent (often one small dot or tag), never as a button-fill or large area.

## Decoration motifs

**Mandatory signatures (the water grammar):**
- **Submerging transition** - when a menu opens, the previous element appears to sink downward as new content rises from below (slow 600-800ms ease)
- **Bubbles** rising through panels during loading / waiting states (subtle, 3-5 small bubbles per second drifting upward)
- **Glass-shard reflection** - character portraits reflected in faceted-glass surfaces, with displaced color-shift
- **Card-flip with cyan glow trail** - when cards flip to reveal options, a cyan trail follows the flip edge
- **Flowing-water surface ripple** as a background animation behind static panels (very subtle - 1-2% movement)
- **Vertical Japanese text strip** along one side of panels, slightly distorted as if seen through water (slight chromatic aberration)

**Iconography:** custom underwater-inspired symbols (waveforms, droplets, bubbles), always with text labels. Never generic Lucide / Material icons.

**Forbidden:** heist pop's aggressive diagonal slashes, ransom-note typography, halftone silhouettes, chamfered angular corners (those are sibling-only), warm colors beyond the single armband-red dot, fast-cut transitions.

## Voice register

Quiet, contemplative, slightly poetic. Examples:
- "The night is upon us."
- "Memento sample app. / 死を忘れるな."
- "Midnight study group"
- "The floor shifts. Proceed."

Sentence case for body, title case for headlines, lower-fronted serif (Source Serif or similar) for melancholic moments. Translated-from-Japanese register, slightly literary. Never aggressive-CAPS, never marketing-warm, never lowercase-meme.

## Raster requirement

Character portraits (painted-and-photographed style with strong cyan rim-light) and **water-surface texture references** (rippling pool surfaces, condensation on glass, blurred underwater photography) are the brand carriers. Pure SVG water noir doesn't reach the submerged-melancholy register. Follow the [Raster requirements](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree.

## Failure mode

Cyan + navy + white on a page with normal Inter typography and snappy 200ms transitions = "we used blue" cosplay. Water noir's signature is the SPECIFIC slow-water-grammar discipline (submerging transitions, bubble effects, glass-shard reflections, distorted vertical Japanese text) plus the cool-cast cyan palette. Skip those and it reads as generic dark-mode SaaS with a cyan accent.

Second tell: aggressive animation timing. Water noir transitions are 600-800ms, slow and contemplative. Heist pop's 200-300ms snap is the wrong rhythm.

Third tell: warm colors. Water noir's only warm element is the single armband-red dot - adding warm-orange or warm-yellow breaks the cool-cast water register instantly.

Fourth tell: hard-edge geometric chrome. Water noir favors slight asymmetric distortion as if seen through water - pure-precise Swiss grid is the wrong sibling.

Fifth tell: heist pop motifs (diagonal slashes, halftone silhouettes, ransom-note type). The two aesthetics are deliberate opposites - mixing them collapses both registers.

## Best for

- Reflective / contemplative consumer products (journaling apps, meditation, mental-health adjacent)
- Music streaming for ambient / lo-fi / shoegaze / mono-no-aware register
- Indie game studios with melancholic / coming-of-age narrative sensibility
- High-school / coming-of-age fiction sites
- Memorial / commemoration / archive sites
- Aquarium / marine-research / oceanography sites
- Fashion editorial pages with melancholic-youth register

## Pairs well with

- **Shells:** `shell-mobile-app`, `shell-canvas-floating`, `shell-centered-column`, `shell-hero-stack`
- **Styles:** `style-glassmorphism` (the glass-shard reflection variant), `style-liquid-glass`, `style-restrained-hairline`, `style-serif-warm-paper` (inverted to cool/cyan)

---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-clean-virtual-world-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-clean-virtual-world-isolated.png
    reason: Signature motif, isolated.
---
# Clean virtual world (aesthetic)

**Tag:** `aesthetic-clean-virtual-world`

## Cultural identity

Place a crowd of flat, illustrated mascot avatars in an expansive white world. Orbits and gentle drifting establish scale without heavy interface frames. Each character has its own silhouette and bright local palette.

## Palette anchor

- **the white world white** `#FFFFFF` (or `#FCFCFC`) - pure-white infinite backdrop, non-negotiable
- **Block-saturated primaries** for avatars and elements:
  - **Signal red** `#FF3B47`
  - **the white world blue** `#3B9DF5`
  - **Mascot yellow** `#FFD12B`
  - **Avatar green** `#2DCB6E`
  - **Account pink** `#FF7DC9`
  - **Profile orange** `#FF8A3B`
- **Soft grey** `#E5E5E5` - secondary surface tone (UI panels)
- **Pure black** `#0A0A0A` - text and outline

Multiple chromatics ARE the system here (unlike most aesthetics in this library). The diversity of saturated colors against pure-white backdrop IS the white world signature.

## Decoration motifs

**Mandatory signatures:**
- **Pure-white empty space** as the dominant compositional element (60-80% of every frame)
- **Anthropomorphic mascot avatars** as account representations - every user is a unique cute character, never a profile photo. Animals, abstract shapes, food, vehicles - whimsical-diverse menagerie.
- **Floating account / element clouds** - UI elements float in space without ground plane, soft drop-shadow only (suggests perspective without committing to it)
- **Flat-shaded solid-color forms** - avatars are shaded with at most 2-3 flat tones, no gradients, no rim lights
- **Concentric circular "account orbits"** - when avatars move, they sweep along curved paths suggesting an orbital social-graph
- **Account name + speech-bubble labels** in clean rounded type, often with small kawaii flourishes

**Animation grammar:**
- Slow drift / float of avatars in idle states (no rigid grid layout - everything bobs)
- Cute squash-and-stretch on interactions (button presses, profile reveals)
- Expansion/collapse animations that puff outward with elastic ease
- Single-tone background never changes, but everything ON IT moves constantly

**Forbidden:** dark mode, cyberpunk neon, photoreal avatars, glass-blur backdrops, neon grid-emissive edge glow, grit textures, scanlines, VHS overlays. Those belong to the sibling lane (the is colder; street retrofuture is grimier-urban). The white world is bright, white, optimistic.

## Voice register

Friendly, accessible, multilingual-as-mascot-name-tags. Examples:
- "Welcome back, traveler!"
- "Friend request from うさぎ太郎"
- "Network status: 1,000,000,000 active accounts"
- "You have 12 new messages."

Sentence case, often with small mascot-flavor flourishes. Translated-from-Japanese register, slightly cheerful. Never marketing-corporate, never tech-clinical, never edgy-meme.

## Raster requirement

This aesthetic is **rasterized character art carrying the entire identity** - the white world without the mascot avatars is just a white page. Each "account" or "user" must be a hand-designed flat-shaded character with personality. Stock illustrations break the register instantly because the white world avatar style is specifically *whimsical-individual* - every one is different. Follow the [Raster requirements](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree.

## Failure mode

A white page with a generic 3D profile photo and a generic Inter sans interface = generic social-app, not the white world. The white world's signature is the SPECIFIC flat-shaded individual-mascot avatar discipline + pure-white emptiness + floating-without-grid composition + Murakami-superflat color saturation. Skip those and it's just "white minimalism."

Second tell: photoreal avatars or generic profile photos. These avatars are 100% hand-illustrated mascots, never realistic.

Third tell: dark mode. The white world is white-substrate-native - toggling to dark mode collapses the brand.

Fourth tell: rigid grid layout. The white world floats - orbits, drifts, bobs. Stiff grids are wrong.

Fifth tell: heavy chrome / borders / shadows. The white world uses soft drop-shadow only, never heavy outlines or stamps.

Sixth tell: mixing with the cathedral-painterly aesthetic. Keep the bright public space separate from the moodier painted world.

## Best for

- Social network / community platforms (especially with avatar systems)
- Children's / family-oriented digital products
- Virtual event platforms wanting "happy public-internet" register
- Gaming companion / friend-list / online-lobby UIs
- Cute / mascot-driven brand identity work
- Y2K-revival projects (the white world was 2009 but its bright-cute-public-internet vibe is the Y2K-spirit refined)
- VTuber / streamer platform branding
- Wholesome metaverse / spatial-computing products

## Pairs well with

- **Shells:** `shell-canvas-floating` (the canonical use - avatars floating in white space), `shell-mobile-app`, `shell-masonry`, `shell-centered-column`
- **Styles:** `style-flat-design`, `style-claymorphism` (when the avatars want softer dimensionality), `style-skeuomorphism` (for kawaii-mascot detail work), `style-bold-display`

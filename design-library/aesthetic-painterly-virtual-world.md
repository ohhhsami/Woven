---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-painterly-virtual-world-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-painterly-virtual-world-isolated.png
    reason: Signature motif, isolated.
---
# Painterly virtual world (aesthetic)

**Tag:** `aesthetic-painterly-virtual-world`

## Cultural identity

Build a vast virtual concert hall from painted clouds and evening light. Hand-painted figures and small points of light should make the background feel enormous. Use a slow camera and layers of atmospheric perspective.

## Palette anchor

- **Twilight indigo** `#1B1F4F` and `#2D2F6C` - primary substrate
- **Rose pink** `#FFA9C5` - heroine signature chromatic, used as light/identity color
- **Chandelier gold** `#E8C572` - architectural-detail highlight, cathedral chandelier tone
- **Painterly cyan** `#5FBFD9` - distance / atmospheric perspective
- **Dragon midnight** `#0A0E2C` - deep-end, shadow, beast-character base
- **Soft pearl** `#F0E5DC` - text and bright highlight (warm-cast cream, never pure white)
- **Atmospheric blue-grey** `#7A8AAC` - far-distance city haze

Volumetric color depth - atmospheric perspective tints distant elements cooler/cyaner, near elements warmer/pinker. Unlike the white world's flat-saturated palette, this world uses gradients and depth tinting throughout.

## Decoration motifs

**Mandatory signatures:**
- **Infinite linear cityscape** as the background - a horizon-line of architecture continuing into distance, painted volumetrically with atmospheric perspective
- **Cathedral-scale architectural framing** - soaring vertical structures, ornate Eric-Wong-style buildings that read as both modern and gothic
- **hand-painted painted avatars** - characters with painterly volumetric shading, soft rim-light, large expressive eyes (Jin Kim signature)
- **Volumetric god-rays** / atmospheric depth - light shafts through architectural openings, particle dust motes drifting
- **Concentric ring / orb compositional anchors** - circular framings (a circular logo, lighting rigs around heroes, audience rings around stages)
- **Painted volumetric fog** at horizons and distant elements (cyan-to-indigo gradient atmospheric tint)
- **Audience-of-millions silhouettes** - when scale is invoked, vast crowds of small floating avatars stretching into distance

**Animation grammar:**
- **Slow camera dolly / orbit** through cathedral spaces (always moving, always sublime)
- **Cross-fade with painterly bloom** during transitions
- **Particles** (dust, fireflies, light shimmer) constantly drifting in the foreground
- **Architectural reveal** - pulling back to show vast scale is a recurring motion

**Forbidden:** flat-shaded saturated avatars (those are the white world), cute kawaii mascot register, dark-grungy cyberpunk neon, pure-white backgrounds, sticker-flat UI chrome. the has volumetric paint at every layer.

## Voice register

Lyrical, slightly literary, occasionally melancholic. Examples:
- "Welcome to the hall."
- "5 billion accounts await."
- "Our guest has arrived."
- "A voice echoes through the cathedral."

Sentence case for body, title case for headlines, often paired with poetic Japanese subtitles. Never marketing-corporate, never tech-clinical, never cute-mascot - the tone is *cinematic*, like film opening credits.

## Raster requirement

This aesthetic ABSOLUTELY needs raster - painted volumetric backgrounds, hand-painted character art, atmospheric perspective cityscapes, god-rays and particles. An SVG-only version is just a dark page with painterly gradient - losing the entire architectural-cathedral-cinematic identity. Follow the [Raster requirements](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree.

## Failure mode

A dark-mode page with painterly cyan-pink gradient and a vague cathedral SVG = generic fantasy-game-marketing cosplay, without the cathedral scale. The aesthetic's signature is SPECIFIC: Eric Wong infinite-linear-city architecture + Jin Kim painted avatars + volumetric god-rays + atmospheric perspective tinting + concentric ring/orb framing + slow camera-orbit motion. Skip those and it doesn't read as a virtual concert hall.

Second tell: flat-saturated mascot avatars. That's the white world (the 2009 sibling). These avatars are PAINTED, volumetric, hand-painted.

Third tell: pure-white backdrop. The flat variant uses white, the painted variant uses evening indigo. Mixing breaks both.

Fourth tell: no architectural-cathedral compositional anchor. The signature is the SCALE of the architecture dwarfing the avatars - without the architecture, just floating avatars on indigo, it reads as generic dark-fantasy.

Fifth tell: cute / kawaii register. This world is mature, sublime, sometimes melancholic - not cute. Save cute for the white world.

Sixth tell: snappy heist-style transitions. Use a slow cinematic dolly. Snap-cuts break the cathedral pacing.

## Best for

- Premium VR / spatial-computing platform branding
- Music streaming for orchestral / classical / cinematic-score / opera register
- Film / theatre / opera companion sites
- Memorial / cathedral / sacred-architecture digital experiences
- High-end fashion (haute couture) brand pages with romantic-cinematic register
- Concert hall / symphony / live-performance streaming
- Luxury hotel / destination microsites with cinematic-architectural sensibility
- Web3 / NFT projects positioning as "digital cathedral" rather than crypto-degen

## Pairs well with

- **Shells:** `shell-canvas-floating` (the canonical use - avatars in vast painterly space), `shell-hero-stack` (cinematic-poster-style hero), `shell-centered-column` (when the architecture frames a single column of content)
- **Styles:** `style-aurorism`, `style-liquid-glass`, `style-glassmorphism`, `style-cream-humanist` (inverted to dark, for the literary moments)

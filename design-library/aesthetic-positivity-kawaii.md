---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-positivity-kawaii-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-positivity-kawaii-isolated.png
    reason: Signature motif, isolated.
---
# Positivity Kawaii (aesthetic)

**Tag:** `aesthetic`

## Cultural identity

Japanese stationery and mascot culture shaped this cheerful illustration style. Use rounded silhouettes, tiny faces and generous empty space. Keep each gesture recognizable at sticker scale.

## Palette anchor

Warm cream `#FFF8F0` or blush mist `#FDF2F4` as page ground - never pure white (reads clinical, pill-bottle).

Pastel section grounds: mint `#E8F5EE`, sky `#E6F1FA`, lavender `#F0EBF8`, blush `#FFE4EC`. One tinted ground per screen, never all four at once.

Mascot/accent hues: blush `#FFB3CC`, mint `#A8E6CF`, sky `#B3D9F2`, lavender `#C9B8E6`, butter `#FFE9A8`.

Warm ink: `#3D2E3A` (plum-tinted black) - never `#000000`. One saturated accent (cherry `#FF6B9D` or marigold `#FFB347`) reserved for the single primary CTA per screen.

## Decoration motifs

- **One mascot per screen**, hand-drawn raster (round-faced or claymation pet), idle breathing animation. The mascot is the protagonist - affirmations come *from* it.
- **Sticker-grammar sparkles**: 3-4 hand-drawn SVG sparkles, hearts, stars, flowers - scattered with deliberate asymmetry, never tiled.
- **Wavy underline or squiggle** under the headline (one, not three).
- **Tinted pastel drop shadows** - `rgba(255,179,204,0.25)` blush-tinted, never pure-black shadow.
- **Soft contact shadow** under the mascot so it sits on the ground rather than floating.
- **Affirmation banner** beneath the mascot ("you showed up today") - it is part of the visual vocabulary, not just copy.

## Voice register

Gentle adult second-person. "let's begin." "small wins count." "rest is productive too." "you showed up today."

Forbidden: baby-talk ("sweetie", "yay!", "woohoo!"), exclamation-mark spam, emoji-in-body-text, "amazing job!!", anything that treats the adult user as a toddler. The kawaii is in the visual register; the words stay calm and dignified.

Lowercase or sentence-case for affirmations. Microcopy is short, breathy, present-tense.

## Raster requirement

The mascot must read as drawn-by-a-person, not generated geometric SVG. Follow the [**Raster requirements**](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree before drawing - if a real raster mascot cannot be sourced, switch aesthetic rather than fake it with vector blobs.

## Failure mode

Comic Sans + every pastel at max saturation with no dominant hue + sparkles scattered on every surface + pure-black shadows instead of tinted + a 3D claymation pet rendering next to flat 2D UI chrome + "you're amazing sweetie!" baby-talk copy + `#FFFFFF` page background making the pastels look like pill bottles + hearts on every single button + uniform 20px radius everywhere + a parallax-bouncing mascot at 120ms (reads as anxious, not playful).

The cheap version mistakes saturation and exclamation marks for warmth. The real thing is restrained, warm-grounded, and gentle.

## Best for

Self-care companions and habit trackers, period and fertility apps, meditation and sleep tools, journaling and gratitude apps, kids' and family learning, study-buddy and pomodoro timers, language-learning streak rewards, supportive-finance apps for first-time savers, therapy-adjacent check-ins.

Anywhere the user arrives anxious and needs to feel **met**, not motivated.

## Pairs well with

- **Shells:** shell-mobile-app (the native home), shell-centered-column (web companion), shell-hero-stack (marketing site), shell-bento-grid (feature grids on landing pages)
- **Styles:** style-claymorphism (the natural surface treatment - chunky pillow cards), style-neumorphism (softer alternative), style-sf-pro-ios (when shipping as an iOS app), style-flat-design (for the most restrained variant)

---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-angular-heist-pop-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-angular-heist-pop-isolated.png
    reason: Signature motif, isolated.
# Orchestrator hint for the plan gate. NOT a mandate: the gate still proposes
# and the user still decides. It exists because this entry's defining quality
# NEEDS a medium a CSS build cannot reach, and that intent was previously only
# prose no gate could read.
suggestsOrchestrator:
  - sound-orchestrator
suggestsOrchestratorWhy: Animation pacing is sound-effect-synced: every UI motion lands on a click or paper-crinkle.
---
# Angular heist pop (aesthetic)

**Tag:** `aesthetic-angular-heist-pop`

## Cultural identity

Treat every menu as a screen-printed heist poster. Combine ransom-note lettering, hard diagonal cuts and halftone portraits in red, black and paper white. Motion should land on a beat and settle immediately.

## Palette anchor

- **Poster red** `#E50914` (or `#D31E2A`) - the active passionate red, the genre's whole identity
- **Pure black** `#0A0A0A` - never `#222`, never softened
- **Off-white paper** `#F5F0E5` (slightly warm, never pure white) - secondary substrate
- **Health-bar yellow** `#FFD700` and **MP cyan** `#4FC3F7` - the ONLY sub-colors permitted, and exclusively for HP/MP gauges (literally the only place the canonical game allowed sub-color)
- **Halftone dot black** for shadow tone variations

Three-color discipline is non-negotiable: red, black, paper. Adding a fourth chromatic to a heist-style screen instantly breaks the register.

## Decoration motifs

**Mandatory signatures:**
- **Angular edged boxes** - every container has at least one corner cut diagonally (chamfered), never four rounded corners, never four 90° corners
- **Halftone character silhouettes** - full-figure pose silhouettes in red-over-black, halftone-dotted, used as compositional anchors at edges of frame
- **Ransom-note typography** - display text mixes multiple typefaces and weights *within a single word*, like a magazine cutout pasted together (catalog serif + chunky sans + slanted script in one wordmark)
- **Red diagonal slash motion line** - when a menu opens, a thick red line draws diagonally across the screen, then the menu appears in its wake (the canonical "red line draws the eye"). ALWAYS present at menu state changes.
- **Vertical text strips** - small vertical Japanese text running up the side of panels (decorative + flavor)
- **Negative-space arrow shapes** carved into red blocks (the All-Out Attack visual)

**Animation grammar:**
- Slash-and-swipe transitions (left-right wipes with a thick black or red leading edge), 200-300ms ease-out
- Tilted-rotation reveal - elements rotate from -15° to 0° as they enter
- Multi-layer asymmetric parallax during scrolling
- Sound-effect-synced animation pacing (every UI motion in canonical heist pop has a slot-machine *click* or paper-crinkle sound)

**Forbidden:** rounded buttons, gradient fills, soft drop shadows, generic Material / Lucide icons, more than 3 colors on screen, centered-symmetric compositions, smooth fade-in/out transitions (slash and cut, never fade).

## Voice register

Sharp, confident, slightly mischievous. Examples:
- "THE CLOCK STARTS NOW"
- "TEAM UP"
- "Your skills will be needed."
- "The shadow has been defeated."

Title-case bold for headlines, ALL-CAPS for system actions, sentence case for dialog. Translated-from-Japanese register (slightly elevated phrasing). Never lowercase-defiant, never marketing-corporate, never gamer-bro "let's go."

## Raster requirement

This aesthetic needs raster for the **halftone character silhouettes** and the **painted character portraits** that anchor each scene. SVG-only heist pop is just red rectangles tilted slightly - without the silhouette artwork and painted portraits, the heist register doesn't land. Follow the [Raster requirements](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree.

## Failure mode

Red + black + white color palette on a page with normal centered Inter typography and standard rounded buttons = "we used red" cosplay, not heist pop. The aesthetic's signature is the SPECIFIC kinetic-typography + chamfered-corner + ransom-note + halftone-silhouette + diagonal-slash discipline. Skip any one of those and it doesn't read as heist pop.

Second tell: more than 3 colors on screen. Heist pop is famously disciplined - even sub-colors only appear on HP/MP gauges. A green button next to a red button next to a blue link instantly breaks the register.

Third tell: smooth transitions. Heist pop cuts and slashes - fading is the wrong rhythm.

Fourth tell: symmetric centered compositions. Heist pop is asymmetric-tilted by design.

Fifth tell: clean single-typeface wordmarks. The ransom-note typography is the genre tell.

## Best for

- Music streaming / album drops (especially rap, electronic, indie-rock)
- Indie game studio sites with heist / action / stylish-anime sensibility
- Streetwear / sneaker collab drop pages
- Conference / event sites for design and gaming
- Crypto / web3 with "stylish heist" positioning
- Anime / manga sites with action register
- High-energy product launches (sports drinks, energy products, gaming peripherals)

## Pairs well with

- **Shells:** `shell-mobile-app`, `shell-canvas-floating`, `shell-editorial-broken-grid`, `shell-hero-stack`
- **Styles:** `style-neubrutalism` (the sticker-tilted-shadow grammar overlaps), `style-bold-display`, `style-oversized-neo-grotesque`, `style-pixel-bitmap` (for the halftone discipline)

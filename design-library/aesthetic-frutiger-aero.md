---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-frutiger-aero-isolated.png
    reason: Signature motif, isolated.
---
# Frutiger Aero (aesthetic)

**Tag:** `aesthetic-frutiger-aero`

## Cultural identity

Early broadband-era interfaces imagined technology as clean, bright and easy to touch. Wet highlights, blue skies, curved glass and sharp green grass made software feel like part of the natural world.

## Palette anchor

Sky, water, grass - never sepia, never paper-white.

- Anchor blue `#0689e4`
- Deep blue `#0032db`
- Sky `#6fd7ec`
- Ice `#9ceff2`
- Grass green `#71ab23`
- Amber accent `#fbb905` (status only, never primary)

Greys are warm-blue-tinted, never neutral. Body ink sits around `oklch(22% 0.02 240)` - never `#000`.

## Decoration motifs

Choose ONE atmospheric motif per page and commit:

- Bubbles rising (foreground sharp + background blurred for depth)
- Water droplets on glass
- A single dolphin or koi silhouette
- Grass blades along the bottom edge
- Aurora bokeh
- Lens flare in one corner

Photographic or carefully-3D-rendered only. **Vector dolphins forbidden.** Layering depth (one motif near, one far) beats piling five motifs on top of each other.

Typography is single-family humanist sans - Segoe UI, Lucida Grande, Myriad, Frutiger - with open apertures on a / c / e / s. No mono, no serif: this aesthetic does not code-switch.

## Voice register

Warm-corporate optimistic, full sentences, contractions allowed. "Welcome back, Sarah." "Your photos are ready to share." "Sign in to your account." Never terse-technical, never ironic, never all lowercase. The era believed in the customer.

## Failure mode

- `backdrop-filter: blur()` over a flat grey page with no photographic plate to refract - there is nothing for the glass to be glass *of*
- Button highlight covering the full button height instead of the canonical top 45% - the wet-button gloss collapses into a generic gradient
- Geometric sans (Inter, Poppins, Geist) instead of humanist - the warmth dies instantly
- AI-generated vector dolphins / fish pasted into corners (Demopoulos: "ruins the aura")
- Pure-black text on pure-white cards instead of warm-blue-tinted surfaces
- Modern `0 8px 24px` floating-card shadows instead of period-correct convex `inset 0 1px 0 white` + `0 1px 3px black`
- More bubbles to compensate for a missing photographic plate - the plate is non-negotiable

## Best for

- Nostalgic consumer launches - music players, photo apps, messaging
- Mid-2000s product-anniversary microsites
- Kids' and family software
- Weather, travel, and mapping apps with real-place imagery
- Eco-tech and sustainability brands (blue + green + nature is exactly the brief)
- Music-discovery sites with album-art-as-backdrop

## Pairs well with

- Shells: `shell-mobile-app`, `shell-bento-grid`, `shell-hero-stack`, `shell-canvas-floating`, `shell-top-bar-canvas`, `shell-centered-column`, `shell-two-column-app`
- Styles: `style-glassmorphism`, `style-aurorism`, `style-skeuomorphism`, `style-holographic`, `style-liquid-glass`

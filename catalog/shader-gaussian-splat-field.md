---
shaderId: gaussian-splat-field
name: Gaussian Splat Field (source rebuilt as soft anisotropic splats with ragged floaters)
family: filter
category: image-effect
subCategory: particle
role: overlay
defaultBlend: normal
animated: yes
needsSource: yes
stackable: yes
pairsPrototypes: [aesthetic-dreamcore, aesthetic-surreal-dream-stage, aesthetic-luxury-cinematic-dark, recipe-object-stage-hero]
notForUseWhen: body text, UI chrome, data tables, anything that must read crisp at small size
images:
  - src: shader-gaussian-splat-field.png
    reason: Gaussian Splat Field (source rebuilt as soft anisotropic splats with ragged floaters) - shader fill preview.
---

# Gaussian Splat Field (source rebuilt as soft anisotropic splats with ragged floaters)

The 2025-26 radiance-field look as a 2D fill: a source photo or render is re-drawn as thousands of soft, oriented, semi-transparent ellipses that line up with its edges, so the centre reads near-photoreal while the silhouette frays into smeared blobs, stretched needles and stray "floaters" drifting off into the background.

## Stack contract

- **Role:** FILTER - resamples a SOURCE beneath into splats; it never adds new content, only redistributes it.
- **Layer:** mid - over a dark or flat ground so floaters read; type sits ABOVE, unaffected.
- **Default blend when stacked:** `normal` (splats are alpha-composited back to front); `screen` only for a hologram variant.
- **Animated:** yes - a slow virtual camera orbit (splats shear and reveal gaps), or a "resolve" where splats shrink from huge to fine on scroll.
- **Applies to:** the layer below (a portrait, product shot, architectural photo or a 3D render).

## Implementation strategies

```yaml
webgl: |
  // 1. structure tensor of the source -> per-cell orientation + anisotropy
  // 2. scatter N splats (jittered grid, denser where gradient is high)
  // 3. each splat: colour = source at its centre, covariance from orientation,
  //    size grows with distance from the "camera focus" (u_focus) and with u_degrade
  float g = exp(-0.5 * dot(d, inverse(cov) * d));   // gaussian footprint
  col = mix(col, splatCol, g * u_opacity);            // back-to-front over
  // 4. floaters: a small % of splats get random offset + stretch along one axis
  //    toward the frame edge, low opacity, no depth sorting (they cross the subject)
engine: |
  Splat renderers such as gsplat.js and Spark (three.js) can show
  an actual .ply/.spz capture; use this shader when only a 2D source exists.
  Export a transparent sequence to composite a capture into video.
css: |
  no CSS equivalent; a static fallback is a pre-rendered PNG of the splat pass
  with the edge frays baked in
```

## Parameters (knobs)

- `splatCount` (density), `minSize` / `maxSize`, `anisotropy` (round blobs vs long needles), `focus` (screen point where splats are finest), `degrade` (0 = near-photoreal, 1 = impressionist mush), `floaterRate`, `floaterStretch`, `orbit` (fake camera shear angle), `opacity`.

## Stacking recipes

- Splat Field over a b/w portrait + `channel-mixer` false-colour = hologram transmission (the Superman register).
- Splat Field at `degrade 0.6` over a product render + `material-film-grain-monochrome` = lo-fi 90s music-video dimensional video.
- Splat Field on a dark ground, `orbit` animated on scroll, crisp type above = spatial-capture hero.

## Common mistakes (avoid these)

- Round dots of equal size (that is `pixelate` or `halftone`); real splats are oriented ellipses whose size varies with detail.
- Uniform blur everywhere; the look needs a sharp core and frayed periphery.
- No floaters, or floaters that are bright and opaque; they should be faint, stretched, and mostly at the silhouette.
- Splatting text or UI; keep type out of the filter.
- Calling it "AI art"; this is a capture and reconstruction artefact, and its credibility comes from looking measured, not generated.

## Pairs with (prototype slugs)

- `aesthetic-dreamcore`
- `aesthetic-surreal-dream-stage`
- `aesthetic-luxury-cinematic-dark`
- `recipe-object-stage-hero`

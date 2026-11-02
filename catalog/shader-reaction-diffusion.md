---
shaderId: reaction-diffusion
name: Reaction-Diffusion (Gray-Scott Turing pattern growth)
family: source
category: generative-fill
subCategory: field
role: background
defaultBlend: normal
animated: yes
needsSource: no
stackable: yes
pairsPrototypes: [aesthetic-organic-overgrowth, aesthetic-bioluminescent-deep, aesthetic-data-sublime-datamatics, recipe-scientific-infra-marketing, aesthetic-solarpunk]
notForUseWhen: dense tables, long-form reading surfaces, low-power mobile without float textures
images:
  - src: shader-reaction-diffusion.png
    reason: Reaction-Diffusion (Gray-Scott Turing pattern growth) - shader fill preview.
---

# Reaction-Diffusion (Gray-Scott Turing pattern growth)

Two virtual chemicals feed and consume each other on a grid, growing self-organising spots, stripes, coral, labyrinths and fingerprint whorls that keep crawling. Biological, not geometric: it looks like animal skin, lichen or a petri dish, and it can be seeded from type or a logo so the pattern grows out of the letterforms.

## Stack contract

- **Role:** SOURCE - produces its own field (concentration of chemical B) with no source image.
- **Layer:** base, or a mid layer masked into type or a shape.
- **Default blend when stacked:** `normal`; `multiply` when printed onto a paper ground, `screen` for a glowing variant on black.
- **Animated:** yes - grows from seeds, then drifts slowly; can be frozen at any frame as a static texture.
- **Applies to:** nothing below; output is a scalar field mapped through a 2-4 stop colour ramp.

## Implementation strategies

```yaml
webgl: |
  // ping-pong two float textures (RG = A,B), run 8-16 steps per frame
  vec2 c = texture(u_state, uv).rg;
  vec2 lap = -c
    + 0.2  * (texture(u_state, uv+vec2(px.x,0)).rg + texture(u_state, uv-vec2(px.x,0)).rg
            + texture(u_state, uv+vec2(0,px.y)).rg + texture(u_state, uv-vec2(0,px.y)).rg)
    + 0.05 * (/* four diagonals */);
  float abb = c.r*c.g*c.g;
  float A = c.r + (1.0*lap.r - abb + u_feed*(1.0-c.r)) * u_dt;
  float B = c.g + (0.5*lap.g + abb - (u_kill+u_feed)*c.g) * u_dt;
  out = vec4(clamp(A,0.,1.), clamp(B,0.,1.), 0, 1);
  // display pass: ramp(smoothstep(0.2, 0.35, B))
engine: |
  WebGL2 with float or half-float render targets (OES_texture_float on WebGL1).
  Seed B from a text/logo canvas, a pointer brush, or random noise blobs.
  Optional vector-field anisotropy (Ghassaei) to steer stripes along a direction.
css: none - pre-render a frozen frame to PNG/AVIF as a fallback texture
```

## Parameters (knobs)

- `feed` and `kill` rates (preset pairs: mitosis 0.0367/0.0649, coral 0.0545/0.062, spots 0.035/0.065, labyrinth 0.029/0.057, worms 0.078/0.061)
- `stepsPerFrame` (growth speed), `scale` (cell size; render at half or quarter res and upscale)
- `seed` (text, logo, pointer, noise), `anisotropy` (direction field strength)
- `ramp` (2-4 colour stops, threshold sharpness), `freezeAt` (stop after N seconds for a still)

## Stacking recipes

- Reaction-Diffusion seeded from the headline, masked to the hero, ramped ink-on-paper = type that grows like lichen.
- Reaction-Diffusion under `gradient-map` with a bioluminescent ramp, `screen` on black = deep-sea skin.
- Reaction-Diffusion frozen, then `halftone` or `riso-print` over it = printed coral texture for packaging.

## Common mistakes (avoid these)

- Simulating at full device resolution (the cells become pin-pricks and the GPU stalls) - simulate small, upscale with smoothstep.
- Smooth greyscale output (reads as noise) - threshold the B channel hard so edges look grown, not blurred.
- Uncontrolled random seeding that fills the screen with uniform spots - seed from meaningful shapes and leave quiet zones for text.
- Rainbow ramps - two or three stops at most.
- Running it forever on mobile - freeze after growth or pause offscreen.

## Pairs with (prototype slugs)

- `aesthetic-organic-overgrowth`
- `aesthetic-bioluminescent-deep`
- `aesthetic-data-sublime-datamatics`
- `recipe-scientific-infra-marketing`
- `aesthetic-solarpunk`

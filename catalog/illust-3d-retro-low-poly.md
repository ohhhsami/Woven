---
styleId: 3d-retro-low-poly
name: Retro low-poly 3D
category: 3D
subCategory: low-poly-paper
role: subject
pairsPrototypes: [aesthetic-pixel-isometric-tactics, aesthetic-vaporwave, aesthetic-cassette-futurism, aesthetic-pc-98, recipe-terminal-on-web]
notForUseWhen: premium-luxury, restrained editorial, photoreal product
images:
  - src: illust-3d-retro-low-poly.png
    reason: Illustration style sample.
---

# Retro low-poly 3D

Characters, objects, and environments rendered in the **32-bit console low-poly aesthetic** - angular silhouettes, low-resolution texture maps (256×256 for hero, 128×128 for everything else), vertex-jitter / wobble (because the PS1 had no subpixel precision), flat-shaded planes, no antialiasing, affine texture mapping (textures warp on tilted faces). Used for retro-game revival, nostalgic gaming brands, demoscene-adjacent work, vaporwave hybrids, indie-game marketing.

## Visual signatures

- low polygon count - silhouettes obviously faceted, ~300-3000 polys per character
- low-res pixel-textured surfaces - 256×256 for main, 128×128 for secondary
- vertex jitter / wobble (PS1 lacked subpixel precision - vertices snap to nearest pixel each frame)
- flat or Gouraud shading per polygon; no smooth normals
- no antialiasing - visible pixel staircase on every edge
- affine texture warping - textures distort obviously on tilted faces (perspective-correct mapping was an early-2000s feature)
- limited palette per texture (often <64 colors) due to VRAM constraints
- environments often use sprite-billboards for distant objects

## Prompt keywords

**Primary**: PS1 low-poly, vertex jitter, affine texture, 256×256 pixel texture, 32-bit console aesthetic, faceted silhouette

**Material**: flat-shaded polygon, pixel-textured, no antialiasing, affine warp on tilted faces

**Line**: hard pixel staircase edges, no smooth curves

**Color**: limited palette per texture, often desaturated or VHS-era

**Style**: vertex-wobble, low-poly silhouette, sprite-billboard distant objects

**Avoid (negative prompt)**: antialiased, smooth normals, high-poly, photoreal, subpixel precision, modern shaders, soft shadow

## Example prompt template

> late-1990s low-poly 3D [SUBJECT - character / object / environment], roughly
> 500-2000 polygons, obviously faceted silhouette, 256×256 pixel-textured
> surfaces with limited palette and visible pixel staircase edges, no
> antialiasing, vertex-jitter giving slight wobble, affine texture warp on
> tilted faces, flat-shaded polygons with hard normals, dark-VHS-era desaturated
> palette, sprite-billboard distant detail, late-1990s 32-bit console aesthetic,
> rendered as if at native 320×240 then upscaled.

## When to use

Retro-game brands, indie-game marketing, vaporwave-hybrid editorial, demoscene-adjacent music releases, gen-Z nostalgia merchandising, low-poly horror revival.

## When NOT to use

premium-luxury, restrained editorial, photoreal product, anything wanting clean modern render

## Pairs with (prototype slugs)

- `aesthetic-pixel-isometric-tactics`
- `aesthetic-vaporwave`
- `aesthetic-cassette-futurism`
- `aesthetic-pc-98`
- `recipe-terminal-on-web`

<!-- image: sample-1.png -->
<!-- reason: representative reference shot of this style -->

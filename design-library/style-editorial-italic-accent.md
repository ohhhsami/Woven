---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: style-editorial-italic-accent-ui.png
    reason: Style surface UI mockup.
  - src: style-editorial-italic-accent-isolated.png
    reason: Signature surface, isolated.
---
# Editorial italic accent (style)

**Tag:** `style-editorial-italic-accent`

## Surface treatment

A grotesque sans headline in which EXACTLY ONE word (or short phrase) is swapped to an italic serif - the accent word is the emotional payload of the sentence; everything around it stays engineering-plain. This is a typography micro-style that layers onto a host style rather than replacing it.

### The rule

- One italic-serif accent per headline, at most two headline instances per page
- The accent word is chosen editorially: it carries the feeling (*instantly*, *smarter*, *eternal*, *storytelling*, *home*) - never a function word, never the product name
- Same optical size as the host headline; serif sits on the same baseline, slightly tightened spacing on entry/exit

### Type stack

- Host sans: Inter / Geist / Söhne / Neue Haas Grotesk, 500-600
- Accent serif, pick by register:
  - **Refined**: Canela, GT Sectra Fine, Freight Display Italic
  - **Classic**: Times Ten Italic, Playfair Display Italic
  - **Sharp/luxe**: Italiana, Cormorant Italic (light weights at display sizes only)
- Accent weight reads ONE step lighter than the sans (e.g. sans 600 + serif 500 italic)

### Color

- Default: accent inherits headline ink - the contrast is structural, not chromatic
- Permitted variant: accent in the page's single accent color, ONLY if buttons stay neutral
- Forbidden: gradient fills on the accent word

### Scale & rhythm

- Display 48-88px; the move dies below ~32px (body-size italic serif just looks like emphasis)
- Subheads may echo with a smaller italic-serif lead-in word, max once per section

## Failure mode

Every headline on the page gets an italic word; the accent lands on function words ("the", "your"); a third typeface joins; the serif is bolder than the sans so it shouts instead of whispers. The move works because it's scarce - one violin note in a monospace orchestra.

## Best for

SaaS heroes that need warmth without losing engineering credibility, luxury/lifestyle landings, calm-tech and wellness products, storytelling agencies - any brief that says "premium but human".

## Pairs well with

- Styles (as host): `style-silk-chrome-flow` (the signature 2026 pairing), `style-aurorism`, `style-restrained-hairline`, `style-bold-display`
- Aesthetics: `aesthetic-pastoral-serene`, `aesthetic-luxury-cinematic-dark`, `aesthetic-cosmic-horizon`, `aesthetic-surreal-dream-stage`
- Shells: any - this is a typography layer, not a layout

---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-triangular-industrial-hud-isolated.png
    reason: Signature motif, isolated.
---
# Triangular industrial HUD (aesthetic)

**Tag:** `aesthetic-triangular-industrial-hud`

## Cultural identity

Keep the industrial setting clean and precise. Use triangles to construct icons, panel corners, clothing details and modular architecture. Floating panels should feel projected into the scene, with fine lines and restrained caution colors.

## Palette anchor

- **Industrial steel** `#2C3138` - primary dark substrate (cool grey, not blue, not green)
- **Cast concrete** `#A8AEB4` - secondary mid-grey for panels
- **Hi-vis caution amber** `#FFB000` - single warning chromatic
- **Industrial cyan** `#3FB5C5` - UI active state, holographic projection
- **Pure white** `#FAFAFA` - primary text, hologram fill
- **Deep ink** `#0C0E12` - text contrast and shadow base
- Accent (optional, one only): **Signal orange** `#FF6A2C` for hero / hero-character

Restrained palette discipline - at most 3 hues per screen including substrate. Hi-vis amber and orange are NEVER on screen together; pick one.

## Decoration motifs

**Mandatory - the triangle DNA:**
- **Triangle (equilateral or right-angled) appears at every scale** - in icon construction, in panel corners, in tile-pattern backgrounds, in mechanical-device silhouettes, in architectural facade vocabulary, in cursor / pointer shapes
- The triangle is *modular* - composed shapes break down to triangle primitives, never to circles or squares
- **Hexagonal grids** as a secondary background pattern (triangles tessellated)

**Engineering signage vocabulary:**
- **Hairline 1px frame** around every floating panel (no shadow, no blur - line only)
- **Hi-vis amber hazard chevrons** on safety-critical UI states
- **Catalogue / equipment-spec readouts** with mono numerals (Series IDs, calibration values, capacity counters)
- **Holographic projection grain** - subtle vertical-scanline overlay (1-2% opacity) on UI panels to suggest projected-from-emitter, not flat-overlay
- **Triangle-corner accents** on interactive elements (4 small triangular ticks at panel corners - Industrial's signature flourish)

**Iconography:** custom triangulated symbols, no Lucide / Material defaults. Always small text labels under icons.

**Forbidden:** soft skeuomorphism (no gradient buttons, no rounded corners > 4px, no soft shadows), Aurora-mesh chromatics, decorative ornament that isn't structural, friendly mascot characters.

## Voice register

Corporate-tactical, declarative, mildly clinical - sibling of DORFic but warmer and less hostile. Examples:
- "Operations / Sector 04 Operational"
- "Operator dispatched: Unit 06, calibration nominal."
- "Cargo throughput: 2,400 units / shift"
- "Signal authorization confirmed."

Title case for headlines, sentence case for body, ALL-CAPS tracked for system labels. Never warm-marketing, never gamer-bro, never lowercase-defiant. The voice matches the engineered visual register.

## Raster requirement

Character art (clean-line painted illustrations of operators in techwear) and architectural concept art (industrial city renderings) are the brand carriers. UI chrome alone is engineering-clean but emotionally cold - it needs the character/architecture raster to read as Industrial. Follow the [Raster requirements](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree.

## Failure mode

Generic dark-mode dashboard with cyan accents and "industrial-looking" graph cards - that's enterprise-fintech-dashboard cosplay. Industrial's specific tell is the TRIANGLE DNA discipline at every scale + the holographic-projection grain + the triangle-corner-tick frame accents. Skip those and it collapses to generic B2B.

Second tell: weathered / grimy / oil-stained surfaces. That's dieselpunk. Industrial is engineered-CLEAN - surfaces are matte-precision, not weathered.

Third tell: rounded corners > 4px. Industrial is sharp.

Fourth tell: multi-color UI states (success-green + warning-yellow + error-red + info-blue all on one screen). Industrial's discipline is hi-vis amber for warning, cyan for info, nothing else. Most "states" use weight/opacity instead of color.

Fifth tell: missing the triangle DNA. If no triangulated geometry appears in icon, frame, or background pattern, the visual identity is gone.

## Best for

- B2B engineering / industrial software (logistics, robotics, manufacturing, defence-adjacent)
- Game UI prototypes (especially tactical RPG, strategy, sim-management)
- Premium hardware product launches
- Crypto / web3 with "infrastructure" positioning (DePIN-adjacent - though we just removed that aesthetic, the brief lives on)
- Architecture / engineering firm portfolios
- Conference sites for game-dev / hardware / industrial-design industries

## Pairs well with

- **Shells:** `shell-canvas-floating` (the projected-hologram canonical use), `shell-three-column-app`, `shell-top-bar-canvas`, `shell-bento-grid`
- **Styles:** `style-dense-mono-dark`, `style-restrained-hairline`, `style-oversized-neo-grotesque`, `style-flat-design`

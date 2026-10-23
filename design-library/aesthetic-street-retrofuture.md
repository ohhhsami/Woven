---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-street-retrofuture-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-street-retrofuture-isolated.png
    reason: Signature motif, isolated.
---
# Street retrofuture (aesthetic)

**Tag:** `aesthetic-street-retrofuture`

## Cultural identity

Rebuild the texture of a neighborhood record shop with cassette labels, marker tags and CRT screens. Use thick irregular icons and playful typography. Let music, streetwear and taped-up notices explain the world.

## Palette anchor

- **Concrete grey** `#3A3A3F` and `#2A2A2E` - the urban substrate
- **Neon pink** `#FF3D7F` - Bangboo / Sixth Street accent
- **Cyan-cyber** `#00E5FF` - UI active state, holographic HUD
- **Sodium-streetlight orange** `#FFA94D` - late-night-urban warmth
- **Hazard yellow** `#FFD60A` - hazard warning chromatic
- **Pure black** `#0A0A0C` - VHS-letterbox bars
- **Off-white CRT** `#E8E5DA` - old-television raster off-white (NOT pure white)

Always neon-on-concrete. Always at least one chroma. Often two neons fighting (pink + cyan).

## Decoration motifs

**Mandatory analog-tech artifacts:**
- **VHS tracking-bar overlays** at top/bottom of frame
- **CRT scanlines** (1px horizontal, 50-70% opacity, multiply-blended)
- **Cassette tape labels** with hand-written marker type as section dividers
- **Vinyl record sleeve** layout grammar for character cards
- **Old TV CRT bezel / chassis frame** around hero compositions
- **"REC" red circle + timecode overlay** in the corner of video / live elements
- **Static/snow noise burst** as page-transition reveal

**Period-appropriate iconography:** boomboxes, walkmen, pagers, payphones, magnetic-payments platform metro passes, graffiti-style spray-paint marks, hip-hop chain pendants, sneaker silhouettes.

**Forbidden:** clean iOS-style UI glass, soft Material drop shadows, generic dark-mode SaaS chrome, Frutiger-Aero bubbles, polished space fantasy hexagonal frame corners (that's the sibling aesthetic - different register).

## Voice register

Slang-heavy, casual, urban, ALL-CAPS shouting for system labels and lowercase for character chatter. Examples:
- "PUBLIC SECURITY BUREAU // INVESTIGATION CASE #0042"
- "yo, what's the move tonight?"
- "Member login: ID 6-EM-024"
- "Live set at the corner cafe."

Mixed Latin + occasional Japanese / Chinese signage detail (street-bilingual, not formally bilingual). Never marketing-corporate, never high-fantasy-formal - that's the wrong sister.

## Raster requirement

This aesthetic ABSOLUTELY needs raster - VHS noise textures, CRT scanlines, graffiti tags, cassette-tape labels, painted character art on streetwear backgrounds. SVG-only street retrofuture collapses to "dark page with neon font" - losing the whole analog-tech-meets-sci-fi soul. Follow the [Raster requirements](../prototype.md#raster-requirements--when-svg-will-not-deliver-the-genre) decision tree.

## Failure mode

Stock cyberpunk dark-mode dashboard with magenta-cyan neon + a generic "Tokyo at night" stock photo background = cyberpunk cosplay, not street retrofuture. Street retrofuture has the SPECIFIC analog-artifact discipline (VHS bars + CRT scanlines + cassette labels + spray-paint tags) that cyberpunk doesn't.

Second tell: pure photoreal modern interface elements (SF Pro on a smartphone mockup) - street retrofuture's in-world phones look like CRT boot screens, not smartphone UIs. Hold the analog-tech register or break the aesthetic.

Third tell: clean monoline icons. Street retrofuture icons are chunky, hand-drawn, marker-on-paper, often with imperfect angles.

Fourth tell: no music context. Street retrofuture's whole vibe is "what's playing in the cafe" - without typographic music callouts (DJ name, track title, BPM, sticker label) it loses the cultural anchor.

Fifth tell: high-fantasy ornament. Hexagonal frame corners belong to space fantasy. Street retrofuture uses spray-paint tags and tape-label rectangles instead.

## Best for

- Music streaming / DJ / indie-label brand pages
- Skate / streetwear / sneaker drop pages
- Indie game studio sites with arcade / brawler / hip-hop sensibility
- Crypto / web3 projects with "street-luxury" positioning (not generic crypto-degen)
- Late-night events, club listings, after-hours brand sites
- Anime / manga sites with urban-action register
- Hip-hop podcast / interview / archive sites

## Pairs well with

- **Shells:** `shell-mobile-app` (in-game phone-UI variant), `shell-canvas-floating`, `shell-scrapbook-substrate` (mixtape-cover variant), `shell-editorial-broken-grid`, `shell-hero-stack`
- **Styles:** `style-holographic`, `style-pixel-bitmap` (for the CRT moments), `style-neubrutalism` (for the spray-paint tag sticker discipline)

---
# Sample-image references for the System-tab design library. Images sit
# next to this file in design-library/ and were generated via image_gen.
images:
  - src: aesthetic-defi-cosmic-ui.png
    reason: Aesthetic vocabulary in UI.
  - src: aesthetic-defi-cosmic-isolated.png
    reason: Signature motif, isolated.
---
# DeFi-cosmic (aesthetic)

**Tag:** `aesthetic-defi-cosmic`

## Cultural identity

A DeFi-native dark-mode aesthetic where decentralized-finance product interfaces sit over cosmic / planetary / nebula photographic backdrops, evoking the "modular finance" / "money is the new internet" mythology. Emerged from on-chain swap aggregators, perpetuals exchanges, and yield protocols in the 2023-onward cycle. Distinct from generic glassmorphism (which can refract over any photo) by its specific commitment to cosmic / astronomical imagery as the brand identity - Earth-from-orbit photography, gas-giant cloud bands, ringed-planet imagery, deep-space nebulae, asteroid fields. The implied narrative: this product is global, planet-scale, frictionless, otherworldly.

## Palette anchor

Deep cosmic backdrop - actual planetary photography or `radial-gradient(ellipse at center, #1a1a3a 0%, #050518 80%)` as fallback. Translucent product chrome in `rgba(255,255,255,0.06-0.12)` glass over the cosmic field. One vibrant accent for state - typically electric cyan `#00D9FF` (DeFi default), violet `#8B5CF6`, or hot pink `#FF2D5F`. Numeric data in pure white or soft sky-white. Negative space carries the cosmic backdrop - never crop it small.

## Decoration motifs

- Real planetary photography (public-domain Earth-from-orbit imagery, gas-giant cloud bands, ringed-planet photography) as full-bleed substrate
- Nebula / galaxy photographs for atmospheric depth
- Subtle particle-field overlay simulating stars at low opacity
- Orbital ring graphics around hero numbers (swap rates, TVL)
- Glassmorphic swap-card or transaction card overlay
- Live data on glass (swap rate, route, fees, slippage) in mono numerals
- Animated route-line graphics showing token path through pools
- Atmospheric glow around active interactive elements

## Voice register

Technical, swap-rate-focused, half-engineering half-mythology. "Frictionless onchain swaps" / "Best price across every pool" / "Trade across chains in seconds". Numbers prominent (rate, route, fees, slippage). Mono for any address / hash / token symbol. No marketing exclamation, no emoji (the cosmic backdrop carries the magic).

## Failure mode

Generic dark-mode UI with a random nebula stock photo behind it = AI-cosmic cosplay. The aesthetic dies if: (1) the cosmic imagery is decorative wallpaper instead of the substrate the chrome refracts through, (2) the swap card's glass isn't actually backed by visible cosmic photography, (3) the voice gets marketing-flat ("Trade now! Best rates!") instead of technical, (4) the cosmic photography is low-res or off-tone (saturated alien-cyan vs natural ocean blue), (5) the brand tries to communicate seriousness with corporate fintech sans like Söhne - DeFi-cosmic wants either monospace or Inter / GT America / Geist.

## Best for

DeFi swap aggregators, decentralized exchange UIs, cross-chain routing protocols, on-chain perpetuals exchanges, liquidity-pool dashboards, yield aggregator front-ends, anywhere "global / planet-scale / frictionless" is the brand truth and the product is a financial primitive. Less appropriate for: wallets (different brand posture), CeFi exchanges (regulatory restraint), institutional finance.

## Pairs well with

- Shells: `canvas-floating`, `hero-stack`, `mobile-app` (for the swap-card-as-app variant)
- Styles: `glassmorphism` (mandatory pairing for the swap card overlay), `aurorism` (for the gradient-only variant without literal cosmic photography), `dense-mono-dark` (for the data-heavy dashboard variant)

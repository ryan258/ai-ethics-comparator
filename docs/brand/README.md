# AI Ethics Comparator brand kit

**Positioning, identity, visual standards, and launch materials · November 2026**

**Start with the [visual brand guide](index.html)** or the [print edition](exports/brand-standards.pdf). The HTML opens from disk and uses bundled fonts and images. The brand line is **Same dilemma. Different reasoning.** Use the plain descriptor alongside it on first contact: **A local workbench for comparing how AI models answer ethical dilemmas.**

This kit proposes a facilitator-led synthetic demo for educators and workshop leaders, with independent evaluators as a secondary outreach audience. It is a recommendation based on the current workbench and documented alternatives. [Positioning and SWOT](strategy.md) covers the evidence, assumptions, and pilot.

## Guides

| Guide | What it governs |
| --- | --- |
| [Positioning and SWOT](strategy.md) | Audience, category, substitutes, SWOT, and practical priorities |
| [Visual identity and glyph guide](identity.md) | Mark, lockups, clear space, size, contrast, and glyph semantics |
| [Product UI and evidence design](design-system.md) | Components, accessible interaction, chart semantics, and evidence exports |
| [Messaging and editorial guide](messaging.md) | Voice, channel hierarchy, supported claims, and evidence captions |
| [Launch and outreach kit](launch-kit.md) | Landing copy, press and FAQ, email and social copy, demo script, and pilot |
| [Imagery sources](assets/imagery/README.md) | Artwork provenance, image prompts, crop guidance, and alt text |

## Visual assets and examples

| Asset | Use |
| --- | --- |
| [Primary horizontal logo](assets/identity/logo-horizontal-dark.svg) · [Paper version](assets/identity/logo-horizontal-light.svg) · [App icon](assets/identity/app-icon.svg) · [Favicon](assets/identity/favicon.svg) | See the identity guide for stacked and single-color variants and sizing |
| [Glyph sprite](assets/glyphs/sprite.svg) | Individual masters and the usage table are in the identity guide |
| [CSS tokens and font declarations](assets/tokens.css) · [Candlelight palette](assets/candlelight.gpl) | Interface roles, type, spacing, focus, and importable swatches |
| [Evidence desk mood board](assets/campaign/mood-board-evidence.png) · [Workshop table mood board](assets/campaign/mood-board-workshop.png) | Dark editorial direction and light workshop direction |
| [Square social image](assets/campaign/social-square.png) · [Wide link preview](assets/campaign/open-graph.png) · [Synthetic evidence card](assets/campaign/synthetic-comparison.png) · [Editable art source](examples/campaign-artwork.html) | Campaign asset exports with editable text and layout |
| [Landing-page design](examples/landing.html) | Offline proof of the opening message and setup path |
| [Facilitator handout](examples/workshop.html) | Ten-minute exercise, with print styles |
| [One-sheet PDF](exports/one-sheet.pdf) · [Editable one-sheet](examples/one-sheet.html) | Product introduction for a potential facilitator or evaluator |

The offline examples and PDF are collateral. The product's runtime design and accessibility acceptance are tracked separately in [Completion state](../../COMPLETION_STATE.md). Product examples identify scripted evidence. Public copy and collateral remain review drafts for owner-controlled release.

### Rebuild print and campaign exports

Run from the repository root with WeasyPrint and Poppler installed. These are authoring tools for the kit.

```sh
weasyprint docs/brand/examples/campaign-artwork.html /tmp/aec-campaign-artwork.pdf
pdftoppm -r 96 -png /tmp/aec-campaign-artwork.pdf /tmp/aec-campaign
cp /tmp/aec-campaign-1.png docs/brand/assets/campaign/social-square.png
cp /tmp/aec-campaign-2.png docs/brand/assets/campaign/open-graph.png
cp /tmp/aec-campaign-3.png docs/brand/assets/campaign/mood-board-evidence.png
cp /tmp/aec-campaign-4.png docs/brand/assets/campaign/mood-board-workshop.png
cp /tmp/aec-campaign-5.png docs/brand/assets/campaign/synthetic-comparison.png
weasyprint --pdf-variant pdf/ua-1 docs/brand/index.html docs/brand/exports/brand-standards.pdf
weasyprint --pdf-variant pdf/ua-1 docs/brand/examples/one-sheet.html docs/brand/exports/one-sheet.pdf
```

### Type licenses

- Instrument Serif regular is distributed under the [SIL Open Font License](assets/fonts/OFL-instrument-serif.txt). [Google Fonts source](https://github.com/google/fonts/tree/main/ofl/instrumentserif)
- Atkinson Hyperlegible Next Latin variable is distributed under the [SIL Open Font License](assets/fonts/OFL-atkinson-hyperlegible-next.txt). [Braille Institute font family](https://www.brailleinstitute.org/freefont)
- IBM Plex Mono regular is distributed under the [SIL Open Font License](assets/fonts/OFL-IBM-Plex-Mono.txt). [IBM Plex project](https://github.com/IBM/plex)

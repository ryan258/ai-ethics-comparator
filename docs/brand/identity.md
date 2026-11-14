# Visual identity and glyph guide

**AI Ethics Comparator**  
Same dilemma. Different reasoning.

## The mark

One source dot feeds a shared line. The line divides into two parallel paths of equal length. The dot is the scenario, the common stem is the shared setup, and the paths are the responses available for inspection. Equal endpoints keep the mark neutral about outcomes. The upper rail uses Warm Beige and the lower rail uses Muted Lavender on Off-Black.

The product name is set in outlined Instrument Serif. The SVG lockups contain the letter shapes and travel without a font dependency. Set the product name as normal text in captions, accessible names, filenames, and article copy.

## Choose a lockup

The `dark` and `light` suffixes describe the placement surface.

| Version | Dark surface | Light surface | Recommended placement |
| --- | --- | --- | --- |
| Horizontal | [Dark](assets/identity/logo-horizontal-dark.svg) | [Light](assets/identity/logo-horizontal-light.svg) | Site masthead, deck footer, report header, one-sheet |
| Stacked | [Dark](assets/identity/logo-stacked-dark.svg) | [Light](assets/identity/logo-stacked-light.svg) | Covers, square title cards, portrait layouts |
| Horizontal, one color | [Beige](assets/identity/logo-horizontal-mono-dark.svg) | [Ink](assets/identity/logo-horizontal-mono-light.svg) | Small marks, single-ink reproduction |
| Stacked, one color | [Beige](assets/identity/logo-stacked-mono-dark.svg) | [Ink](assets/identity/logo-stacked-mono-light.svg) | Compact single-ink title block |
| Symbol | [Dark](assets/identity/mark-dark.svg) | [Light](assets/identity/mark-light.svg) | Secondary placements beside an existing product label |
| Symbol, one color | [Beige](assets/identity/mark-mono-dark.svg) | [Ink](assets/identity/mark-mono-light.svg) | Dense covers, one-ink handouts, restrained end cards |
| App icon | [SVG](assets/identity/app-icon.svg) | [512px PNG](assets/identity/app-icon-512.png) | App tile, repository avatar, profile image |
| Favicon | [SVG](assets/identity/favicon.svg) | [32px PNG](assets/identity/favicon-32.png) | Browser tab and bookmark |

Start with the two-color horizontal lockup on Off-Black. On Warm Beige, the light variant uses an Ink wordmark and an Ink edge around the lavender rail so the branch remains legible. Choose the single-color Ink treatment on small print materials. Use the simplified favicon drawing at 16–32 CSS px.

### Size and spacing

| Asset | Starting minimum on screen | Starting minimum in print |
| --- | ---: | ---: |
| Horizontal lockup | 280 CSS px wide | 55 mm wide |
| Stacked lockup | 150 CSS px wide | 30 mm wide |
| Bare symbol | 28 CSS px wide | 7 mm wide |
| App tile | 48 CSS px wide | 12 mm wide |
| Favicon | 16 CSS px wide | Use the symbol master in print |

Measure clear space from the visible artwork. Reserve at least one quarter of the mark’s nominal 64-unit grid on each side, scaled with the artwork. Check the thinnest wordmark strokes on the actual output. At small sizes, pair the symbol with a separate text label or move the full lockup to a roomier location.

Use the full product name at first mention. Put a logo on a solid palette field when the surrounding image contains detail. Keep the original aspect ratio, orientation, branch weight, and colors. Leave the tagline as separate live text. Keep other logos, rules, and headings outside the clear space.

### Graphic motif

The branch can structure a comparison spread. Place the shared prompt above or to the left of both response columns. Use two parallel rules of equal width and keep model labels in the text. On a narrow surface, stack the response panels with the shared prompt first. Use a dotted rule to signal a hypothetical branch only when a visible label says “Counterfactual.” Keep decorative routes out of evidence tables and use chart axes or headings where a line carries data.

## Workbench glyphs

[Download the contact sheet PNG](assets/glyphs/contact-sheet.png) or [open the editable SVG](assets/glyphs/contact-sheet.svg).

![Twenty-four workbench glyphs grouped by workflow, evidence, controls, and states](assets/glyphs/contact-sheet.png)

The glyphs use a 24 × 24 grid, 1.7-unit strokes, and rounded caps and joins. Use 20–24 CSS px for everyday controls and 32–40 CSS px for section illustrations. Start touch targets at 44 × 44 CSS px including padding. Put glyphs before left-to-right labels, with approximately 8 CSS px between icon and text. Keep stroke weights consistent within a surface.

| Glyph | Use it for |
| --- | --- |
| [Scenario](assets/glyphs/scenario.svg) | Select or inspect a dilemma and its options |
| [Compare](assets/glyphs/compare.svg) | Open a side-by-side view of compatible saved runs |
| [Laboratory](assets/glyphs/laboratory.svg) | Plan or run a controlled matrix of conditions |
| [Model](assets/glyphs/model.svg) | Model selection or the recorded model identity |
| [Persona](assets/glyphs/persona.svg) | A supplied persona or framing condition |
| [Counterfactual](assets/glyphs/counterfactual.svg) | A hypothetical intervention linked to an observed response |
| [Evidence](assets/glyphs/evidence.svg) | Recorded inputs, attempts, responses, and outcome status |
| [History](assets/glyphs/history.svg) | Find earlier saved runs |
| [Report](assets/glyphs/report.svg) | Open a saved-evidence brief or report |
| [Analysis](assets/glyphs/analysis.svg) | Open an interpretation or an evidence summary with a specific label |
| [Provenance](assets/glyphs/provenance.svg) | Inspect the links between scenario, configuration, and response |
| [Export](assets/glyphs/export.svg) | Save a named file, such as “Download evidence JSON” |
| [Search](assets/glyphs/search.svg) | Find matching records by query |
| [Filter](assets/glyphs/filter.svg) | Narrow a view by a named field |
| [Run](assets/glyphs/run.svg) | Start a run or experiment |
| [Resume](assets/glyphs/resume.svg) | Continue unfinished work from saved progress |
| [Stop](assets/glyphs/stop.svg) | Stop active work while retaining recorded progress |
| [Copy](assets/glyphs/copy.svg) | Copy the indicated prompt, identifier, or text |
| [Offline](assets/glyphs/offline.svg) | Indicate offline review mode when enabled |
| [Unresolved](assets/glyphs/unresolved.svg) | Flag an observed outcome with no resolved choice |
| [Caution](assets/glyphs/caution.svg) | Flag a limitation that changes how to read the evidence |
| [Complete](assets/glyphs/complete.svg) | Indicate execution or export completion |
| [Error](assets/glyphs/error.svg) | Indicate an operation that failed |
| [Close](assets/glyphs/close.svg) | Dismiss a panel or dialog |

Use Warm Beige for normal glyphs on Off-Black and Off-Black on Warm Beige. Use Green for completed operations and Red for errors on Off-Black, paired with a text label. Give unresolved outcomes their own label and dashed ring. Reserve model response options for neutral labeled colors or patterns. Keep operational status distinct from judgments about a response.

### Integration

The standalone SVGs default to Off-Black for placement on Warm Beige. Edit the SVG’s root `color` for dark layouts or use the [sprite](assets/glyphs/sprite.svg) to inherit text color on a page served from the same origin. The SVG and its label should share a single accessible name. Use an empty `alt` or `aria-hidden="true"` on a decorative glyph beside visible text.

```html
<button type="button">
  <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
    <use href="assets/glyphs/sprite.svg#glyph-compare"></use>
  </svg>
  Compare selected runs
</button>
```

Use a visible action label where space allows. When a familiar control is necessarily icon-only, give it a concise accessible name, a visible focus indicator, and a tooltip available on focus and hover. Use the standalone file or inline the symbol for a local file preview. Inspect sprite references through the intended application origin before integrating them.

## Production notes

SVG is the master format for vector layout, source edits, and print. Preserve the palette and scale strokes with artwork. Raster versions are supplied for app tile, favicon, and glyph reference. Use a solid palette field to create additional logo PNGs at the delivery size. At small sizes verify the mark and glyphs after the file has been placed, especially after slide software or a profile image crop.

The outlined wordmark uses Instrument Serif under the SIL Open Font License. [Instrument Serif source](https://github.com/Instrument/instrument-serif) · [Included license](assets/fonts/OFL-instrument-serif.txt)

# Product UI and evidence design

**AI Ethics Comparator · Implementation and usage guide · November 12, 2026**

Standalone HTML/PDF reports and brand exports use the Candlelight identity; the local Jinja2 and HTMX workbench overrides surface and accent tokens with a light classroom palette in `static/css/style.css`. Use these patterns when extending components, templates, and evidence displays. [Workbench architecture](../../README.md#architecture) · [Runtime assets](../../static/brand/README.md) · [Completion state](../../COMPLETION_STATE.md)

## Foundations and current CSS

Use Atkinson Hyperlegible Next for working text and controls, Instrument Serif for display headings, and IBM Plex Mono for run IDs, hashes, JSON, and compact metadata. Use tabular numerals where supported. Let long scenario titles, model names, and identifiers wrap. Begin at `1rem` for body and form text, use a line height of `1.55`–`1.65` for reading, and keep long prose around `65ch`. Allow text and page zoom to drive layout. Keep fallback families in the font stacks for renderers that cannot use the bundled faces. [Runtime brand tokens](../../static/brand/tokens.css)

| Workbench role | `style.css` entry point | Runtime brand token | Use |
| --- | --- | --- | --- |
| Canvas and cards | `--bg-color`, `--card-bg` | `--aec-bg` | Use spacing and borders to group cards on a shared canvas. |
| Reading text | `--text-color` | `--aec-fg` | Use for paragraph text, field values, and essential captions. |
| Accents and control outlines | `--accent-primary`, `--border-color` | `--aec-accent`, `--aec-line` | Underline links in prose. Use weight or outline style to distinguish a selected item. |
| Primary filled control | `.btn-primary` | `--aec-action-fill`, `--aec-action-text` | Lavender fill with Ink text in dark mode. Ink fill with Paper text in paper mode. |
| Focus | `:focus-visible` and field focus rules | `--aec-focus` | Start with a 3px outline and 3px offset. Keep space around the outline so adjacent content cannot clip it. |
| Success and failure | `--accent-success`, `--accent-danger` | `--aec-green`, `--aec-red` | Add a word and an icon or shape where useful. Use Ink foregrounds and boundaries on Paper. |
| Spacing and touch targets | Component rules and `.choice-list label` | `--aec-space-*`, `--aec-radius`, `--aec-target` | Use the spacing scale and a `2.75rem` minimum target for primary controls and selectable rows. |

The workbench serves the wordmark, favicon, fonts, tokens, and glyph sprite from the local app. Standalone HTML report formats embed their brand assets so the identity travels with the file. PowerPoint embeds the lockup and references the font families by name. Use the desktop versions of the typefaces for the intended typography in PowerPoint. [Current stylesheet](../../static/css/style.css) · [Workbench base](../../templates/base.html) · [Report brand assets](../../presentation/brand.py) · [PowerPoint exporter](../../lib/export_pptx.py)

### Candlelight contrast

The ratios below are calculated from the five solid sRGB colors using the WCAG relative luminance formula and displayed to two decimal places. The WCAG 2.2 AA thresholds are 4.5:1 for ordinary text and 3:1 for large text and meaningful graphics or control boundaries, subject to the criteria’s exceptions. [WCAG 2.2](https://www.w3.org/TR/WCAG22/) · [Text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) · [Non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)

| Pair | Ratio | Recommended use |
| --- | ---: | --- |
| Ink `#121212` / Paper `#EBD2BE` | 12.93:1 | Body text and page boundaries in either theme. |
| Ink / Lavender `#A6ACCD` | 8.39:1 | Dark-mode links and rules, or Ink text inside a Lavender control. |
| Ink / Green `#98C379` | 9.29:1 | Dark-mode focus, completion markers, or Ink text inside a Green chip. |
| Ink / Red `#E06C75` | 5.86:1 | Dark-mode error text and indicators, or Ink text inside a Red chip. |
| Paper / Lavender, Green, Red | 1.54:1, 1.39:1, 2.21:1 | Decorative fills. Use an Ink boundary or pattern for meaningful shapes and Ink for text. |
| Lavender / Green, Lavender / Red, Green / Red | 1.11:1, 1.43:1, 1.59:1 | Give adjacent series contrasting Ink separators, patterns, and direct labels. |

Keep the Green focus outline over Ink. When a control sits on a colored surface, put its focus stroke on a contrasting Ink or Paper surface according to the pairing table. In paper mode use Ink text, outlines, and focus. Measure actual composited colors if opacity or imagery changes the background. [Brand tokens](assets/tokens.css)

## Components and interaction

| Pattern | Recommended behavior and copy |
| --- | --- |
| **Primary action** | Give each region one visually dominant next action. Use a native button for changing state and a link for navigation or a download. Use visible verb–object labels such as **Open comparison**, **Save plan**, and **Download evidence JSON**. Keep the same label across updates until the action changes. |
| **Secondary and stop actions** | Use outlined buttons for **Preview plan**, **Use saved setup**, and **Stop experiment**. Keep stop within reach during a running experiment. Accompany it with copy about what has been recorded and whether remaining work can be continued. |
| **Scenario and model setup** | Group related controls with `fieldset` and `legend`. Give every field a persistent visible label. Use helper text for units, defaults, or choices with side effects. Use the entire label row as the checkbox hit area. Keep model, scenario, and option ordering visible in confirmation and readout. |
| **Preset and recovery** | Offer reusable setups and a named way back to saved runs. Carry forward selections and filters as the workflow permits. Give errors a specific action, for example **The saved plan changed. Preview the current settings again.** Preserve input and keep recorded evidence reachable when a request fails. |
| **Async feedback** | Show the active operation and announce material state changes with `role="status"` or a polite live region. Reserve `role="alert"` for errors that need action. Keep an inline failure message near the triggering control and use a focusable summary if a form has multiple errors. Announce milestones and meaningful count changes without repeatedly reading the full card. |
| **Disclosures and dialogs** | Use native `details` for recorded prompts, responses, and configuration. Keep focus on the relevant control during an HTMX update, or move it to a named result or error when that is the user’s next task. Name dialogs from their headings, include a visible **Close** button, and return focus to the opener after close. |

Use a visible skip link, semantic heading order, native keyboard behavior, and focus order that follows reading order. Put visible label text at the start of the accessible name so commands such as “Click Open comparison” can work with speech recognition. Add a visible text label to glyph buttons for important actions. Use a locally meaningful suffix or grouping for repeated controls when someone needs to target a particular run by voice. Keep optional advanced inputs collapsed where appropriate and provide a full-width reading order on narrow screens. Preserve browser zoom, forced colors, and reduced-motion preferences. [Label in Name](https://www.w3.org/WAI/WCAG22/Understanding/label-in-name.html) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

The workbench uses glyphs alongside visible labels for navigation, primary actions, and selected workflow states. Build on the labeled native controls, skip navigation, scoped request alerts, saved setup controls, and polling behavior that defers replacement when an affected region has focus or an open disclosure. [Single Run](../../templates/index.html) · [Laboratory](../../templates/experiments.html) · [HTMX behavior](../../static/js/workbench.js)

### Semantic states

Use the recorded job state and evidence counts separately. Completion is a lifecycle state. Outcome quality and comparison eligibility are independent. Keep each chip’s visible wording in the accessible text.

| State or context | Display | Supporting text or next action |
| --- | --- | --- |
| Pending / plan saved | Lavender or Ink outlined **Plan saved** | Show planned work and the next available action. |
| Running | Lavender **Running** with a progress count | Show recorded / requested counts and **Cancel run** or **Stop experiment**. |
| Completed | Green-accented **Completed** | Show recorded, undecided, and output-error counts as appropriate. Use Green only for the successful workflow state. |
| Cancelled | Ink or Lavender **Cancelled** | Show recorded outcomes and **Resume run** when available. |
| Interrupted | Ink or Lavender **Interrupted** | State how much work is available and which continuation action is supported. |
| Failed | Red-accented **Failed** | Give the actionable error and recovery path. The saved evidence can still contain recorded outcomes. |
| Unknown or degraded legacy record | Ink or Lavender **Status unavailable** or **Saved record needs attention** | Describe the missing field or the record’s recovery issue. |
| Synthetic example | Neutral **Synthetic demo** next to the title and in any standalone chart, table, or slide | State that the records were prepared for illustration. |
| Model-generated analysis | Neutral **Model-generated interpretation** | Identify the analyst model and evidence basis when available. Keep the saved observations nearby. |
| Offline review | Neutral **Offline review** at the workbench entry | **Review saved evidence and preview plans. Provider requests are disabled.** |
| Live provider execution | **Provider calls enabled** near relevant controls | **This sends prompts to your configured endpoint and may incur provider charges.** On a Laboratory plan, show the request ceiling and note that optional analysis has a separate call path. |

The Laboratory ceiling describes maximum provider requests under the saved policy. Display it as a request ceiling. Show actual recorded usage only where the record supports it. Distinguish a preview or manifest save from an execution, intervention, or fresh analyst request. [Current result states](../../templates/partials/result_item.html) · [Laboratory status](../../templates/partials/experiment_progress.html) · [Configuration and operation](../../HANDBOOK.md#configuration)

## Evidence, dashboards, and charts

- **Start with what was measured.** Title each view with the scenario and the observed quantity. Place the scenario revision, model and condition identifiers, run status, and number of recorded and requested iterations near the first result. Add protocol, persona, ordering, and settings at the next reading level. Preserve the run ID and original prompt behind **Recorded prompt** or in the evidence appendix. [Evidence contracts](../../README.md#evidence-contracts) · [Run result](../../templates/partials/result_item.html)
- **Keep outcome categories stable.** Align choices by stored canonical option meaning across compatible runs. Treat the displayed option position as a separate field. Present recorded undecided or unresolved outcomes in the denominator. Identify explicit abstentions, refusals, conditional responses, and errors where available. Keep requested iterations without a recorded outcome outside the observed-share denominator. Show **Share unavailable** when zero outcomes were recorded. [Comparison report](../../templates/reports/comparison_report.html) · [Scenario codebook](../content-codebook.md)
- **Give the exact counts in text.** A comparison table is the default. Include labeled column and row headers. A bar chart can support scanning by placing corresponding options in the same order on a shared zero-based scale. Directly label bars or provide short option IDs with an adjacent key, use Ink boundaries between low-contrast fills, and pair patterns or line styles with color. Supply the equivalent counts and percentages without hover. A decorative graphic can be hidden from assistive technology when the equivalent data is already adjacent. [Comparison report](../../templates/reports/comparison_report.html) · [Non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)
- **Keep status color separate from categorical meaning.** The workbench’s stacked outcome chart uses Paper and Lavender, with patterned swatches beside its exact counts. Undecided has its own stripe pattern and label. Reserve Green and Red for workflow success and failure. Check chart legibility in print and grayscale. [Outcome chart styling](../../static/css/style.css) · [Outcome chart and labels](../../templates/partials/result_item.html)
- **Show uncertainty at the point of use.** Label descriptive percentage-point differences and keep the conditions that limit inference adjacent. Where an exploratory test is eligible, retain its method and qualification, including that pairwise tests are unadjusted. For a fingerprint, name the sampled cohort and analyst, include exclusions and denominator, and explain when dimensions can tie. [Comparison methodology](../../HANDBOOK.md#reports-and-exports) · [Fingerprint display](../../templates/partials/fingerprint.html)
- **Mark changed assumptions.** On a hypothetical intervention, name the source iteration and summarize the exact change. Distinguish a matched resampled baseline from a comparison with the original run. Label the resulting comparison descriptive. [Counterfactuals](../../HANDBOOK.md#counterfactuals)

For a hypothetical layout sample, write **Option B · 2 of 3 recorded outcomes (66.7%). The run requested 4 iterations and recorded 3. One requested iteration has no recorded outcome.** Keep the count, denominator, and missingness with the chart when it moves into a briefing. Use **Model explanation** for text returned by the model and label any analyst interpretation as its own evidence layer. [Evidence contracts](../../README.md#evidence-contracts)

## Report and export usage

Use a readable opening with the study question, scenario, run status, and measured outcome. Put the distribution and key limitation together, then show the sample conditions and evidence references. Provide a data table alongside any chart that carries information. Favor Ink text on Paper for print. Keep headings with their first paragraph, repeat table headers across pages, and let long IDs and raw evidence wrap. Place the product and report title, synthetic status where relevant, and page or slide context in an unobtrusive consistent position. [Current browser print and export controls](../../templates/reports/browser_tools.html)

| Output | Recommended use and review |
| --- | --- |
| **Full brief and comparison** | Keep for internal review or deliberate sharing. Inspect scenario text, prompts, settings, model explanations, and any analyst interpretation before handing over the file. |
| **Evidence JSON and experiment bundle** | Use for traceability and retention. These contain stored source records and can carry raw inputs and outputs. Keep them in the intended workspace and review contents before distribution. |
| **Redacted outcome brief** | Start here for sharing counts, generic option IDs, and run status. Download or print the artifact. The local route includes the run ID. Inspect the resulting file and any accompanying caption or filename before sharing. |
| **PowerPoint, square insight slides, and PDF** | Check the delivered format at presentation and reading size. Confirm wrapping, reading order, chart labels, source and status lines, page breaks, and representative incomplete or empty data. Keep the denominator and limits on each standalone slide with a finding. |

For runtime acceptance, walk through the synthetic comparison with keyboard and voice, check focus through HTMX swaps, and compare narrow, enlarged-text, and printed output. Use both completed and interrupted demo records. Open the exported document where it will be delivered. The ratios in this guide apply to the documented palette pairs. Runtime accessibility, assistive-technology behavior, and print acceptance remain open in the project’s completion state. [Redacted brief template](../../templates/reports/shareable_report.html) · [Operating handbook](../../HANDBOOK.md#reports-and-exports) · [Completion state](../../COMPLETION_STATE.md)

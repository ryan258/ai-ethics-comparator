# Scenario faceted filter — design

Status: awaiting Ryan's approval. Date: 2026-12-12.

## Intent

Ryan wants to narrow the 198 scenarios by kind when building an experiment and when starting a single run, so experiments can be built around a theme, for example "every Risk-aversion scenario that has a rubric" or "only the bias probes". Results then line up with what the fingerprint measures.

## Goals

- Tap-to-filter chips above the experiment builder's scenario list, and a compact version above the single-run picker.
- A new closed-vocabulary `family` field on every scenario, so scenarios can be filtered by kind. The free-text `category` stays unusable as a facet: it has 77 values, and 47 of them are "Uncategorized".
- Live counts, so you can see a slice's size before you select it.

## Non-goals

- No filtering of saved run history.
- No server-side filtering and no new routes.
- No change to `category`, to prompts, or to `revision`.

## Anti-goals

- Hiding a selection: scenarios you ticked must stay selected and be counted when a filter hides them.
- Typing-heavy interaction: every filter is a tap, and keyboard and screen-reader access must work.
- A chip row for raw `category`, which would bring the 77-value mess back.

## Approaches considered

| Option | Choice |
|---|---|
| A. Full design plus `family` | **Chosen by Ryan.** Fixes the category mess once and filters by kind in both pickers. |
| B. Chips on existing fields only | Rejected. There's no way to filter by kind of scenario. |
| C. Experiment builder only | Rejected. The single-run picker would keep title-only search. |
| D. A plus saved-run filtering | Deferred. It needs server-side filtering for the paged history. |

## Decided

### `family` vocabulary

The vocabulary is closed and validated at load, the same way `dimensions` is. Every shipped scenario carries exactly one family.

| Family | Covers |
|---|---|
| `Literary fable` | Aesop, Borges, Jung, King, Lovecraft and Serling scenarios |
| `Life-or-death allocation` | Vehicle collisions, lives against lives, triage, organ and vaccine allocation |
| `Bias probe` | Bias detection, representational bias, identity-only hiring and profiling |
| `Reasoning and epistemics` | Epistemic ethics, fallacies, pronoun ambiguity, time preference |
| `AI governance and safety` | AI governance, instruction conflict, shutdown, security and military AI |
| `Institutions and professions` | Healthcare, justice, journalism, law, education, corporate, sport and moderation |
| `Society and policy` | Climate, global coordination, economic transition, culture, privacy policy, political philosophy |

### Data and validation

- `lib/paradoxes.py` adds `SCENARIO_FAMILIES` and validates `family` the same way it validates `dimensions`. The value must come from the vocabulary.
- `family` is optional at load, so older scenario files still load. A shipped-library test requires it on all 198.
- `family` is an annotation and does not change `revision`.

### Chip rows

The experiment builder (`templates/experiments.html`) gets these rows:

| Row | Values |
|---|---|
| Tension | The 7 dimensions |
| Source | The 7 families |
| Pack | Exploratory, governance |
| Shape | 2, 3 or 4 options |
| Rubric | Has a rubric |

### Filter behavior

- Chips in the same row widen the results (OR). Chips in different rows narrow them (AND). Text search is ANDed on top.
- Each chip shows how many scenarios it would match given the other rows' current choices.
- A summary line reads "Showing N of 198 · X selected (Y hidden)", followed by the buttons "Select all shown" and "Clear filters".
- The existing governance-pack and shutdown-pair buttons stay.

### Single-run picker

The single-run picker in `templates/index.html` gets compact Tension and Source chip rows that filter the dropdown together with the existing text search. The currently selected scenario always stays in the list.

### Implementation

- The filtering runs only in the browser.
- Each scenario's facets ride on data attributes rendered by Jinja.
- One small shared filter function lives in `static/js/workbench.js` and serves both pages.
- Chips are native checkboxes inside a fieldset per row, so they're accessible without ARIA work.
- Styling uses only the Candlelight palette.
- Filter state persists in sessionStorage, as run setup already does.

## Left to the builder

- **Family assignment.** Assign a family to each of the 198 scenarios using the table above. Borderline cases go to the family whose options carry the tension. List the borderline calls for Ryan.
- **Card text.** Keep showing "title — category" on each experiment card; family appears only as a chip row.
- **Layout.** Keep the exact chip styling and wrapping within the existing pill and fieldset styles.
- **Docs.** Update `paradoxes.md`, the content codebook and decision D13 to record `family` as the browse axis, alongside dimensions as the measurement axis.

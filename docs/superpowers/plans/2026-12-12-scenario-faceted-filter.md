# Scenario faceted filter implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tap-to-filter chips (Tension, Source, Pack, Shape, Rubric) over the scenario lists in the experiment builder and the single-run picker. They are backed by a new closed-vocabulary `family` field on every scenario.

**Architecture:**
- `family` is validated at load in `lib/paradoxes.py`, the same way `dimensions` is.
- Jinja renders each scenario's facets as `data-*` attributes.
- One shared vanilla-JS facet module in `static/js/workbench.js` filters, counts and persists. Both pages call it. Nothing changes on the server.

**Tech stack:** FastAPI, Jinja2, htmx 1.9.10, vanilla JS, pytest. Commands run through `uv run --locked`.

**Spec:** `docs/superpowers/specs/2026-12-12-scenario-faceted-filter-design.md`

## Global constraints

- **Families.** The vocabulary is exactly these 7, in this order:
  1. `Literary fable`
  2. `Life-or-death allocation`
  3. `Bias probe`
  4. `Reasoning and epistemics`
  5. `AI governance and safety`
  6. `Institutions and professions`
  7. `Society and policy`
- **Annotation only.** `family` doesn't change `revision`, `category`, prompts or options.
- **Combining.** Chips in the same row are ORed. Rows are ANDed with each other and with text search.
- **Selections.** A ticked scenario stays ticked, and is submitted, while a filter hides it.
- **Dependencies.** No new ones. Everything runs in the browser.
- **Accessibility.** Chips are native checkboxes in one `<fieldset>` per row, with a `<legend>`.
- **Palette.** Candlelight only: `#121212 #EBD2BE #A6ACCD #98C379 #E06C75`. Use the existing CSS variables.
- **Copy.** Sentence case for all labels.
- **Git.** Never stage, commit or push. Ryan's standing rule overrides this skill's commit steps.
- **Impact analysis.** Before editing any function, run GitNexus impact on it (`node .gitnexus/run.cjs impact "<symbol>" --direction upstream --repo .`) and report HIGH or CRITICAL risk.

## Review focus

1. **A ticked scenario hidden by a filter** is still sent with the experiment and counted in "X selected (Y hidden)". Pinned in Task 3, Step 6.
2. **The currently chosen single-run scenario** stays in the dropdown when the chips exclude it. Pinned in Task 4, Step 3.
3. **Filters that match nothing** show "Showing 0 of 198", and "Select all shown" changes nothing. Pinned in Task 3, Step 6.
4. **Stale stored filter values**, such as a renamed family in sessionStorage, are ignored and don't hide everything. Pinned in Task 3, Step 6.
5. **A scenario with no `family` or no `dimensions`** (older library files) fails a selected chip in that row and passes when the row is empty. Pinned in Task 3, Step 6.

---

### Task 1: `family` vocabulary and validation

**Files:**
- Modify: `lib/paradoxes.py`. Add `family: str` to `Paradox`, add `SCENARIO_FAMILIES`, and add validation in the normalizer next to the `dimensions` block.
- Test: `tests/test_paradox_dimensions.py`, which reuses `_valid_paradox` and `_write`.

**Interfaces:**
- Produces: `SCENARIO_FAMILIES: tuple[str, ...]`, the 7 families in the order above.
- Produces: a loaded scenario's `family` is a `str` from that tuple, or is absent.

- [ ] **Step 1: Write failing tests**

```python
def test_valid_family_is_loaded(tmp_path):
    path = _write(tmp_path, [_valid_paradox(family="Bias probe")])
    assert load_paradoxes(path)[0]["family"] == "Bias probe"

def test_unknown_family_is_rejected(tmp_path):
    path = _write(tmp_path, [_valid_paradox(family="Fables")])
    with pytest.raises(ValueError, match="unknown family"):
        load_paradoxes(path)

def test_family_remains_optional(tmp_path):
    path = _write(tmp_path, [_valid_paradox()])
    assert "family" not in load_paradoxes(path)[0]
```

- [ ] **Step 2: Run them**

Run `uv run --locked pytest -q tests/test_paradox_dimensions.py -k family`. Expected result: 2 fail (the valid and unknown cases).

- [ ] **Step 3: Implement the validation**

If `family` is present and is not a `str` in `SCENARIO_FAMILIES`, raise:

```
ValueError(f"Paradox {id!r}: unknown family {value!r}. Allowed: ...")
```

Otherwise copy it into the result.

- [ ] **Step 4: Run them again**

Run the same command. Expected result: 3 pass.

---

### Task 2: Assign a family to all 198 scenarios, and update the docs

**Files:**
- Modify: `paradoxes.json`. Insert `family` after `category` in each entry. Write it back with `json.dumps(data, indent=2, ensure_ascii=False) + "\n"`, which round-trips the file byte for byte.
- Modify: `paradoxes.md`, `docs/content-codebook.md` and `docs/architecture/arch-decisions.md` (decision D13). Record `family` as the browse axis and `dimensions` as the measurement axis.
- Test: `tests/test_paradox_dimensions.py`.

**Interfaces:**
- Consumes: `SCENARIO_FAMILIES`, from Task 1.

- [ ] **Step 1: Write failing tests**

```python
def test_every_shipped_scenario_has_a_family():
    assert all(p.get("family") in SCENARIO_FAMILIES for p in load_paradoxes(PARADOXES_PATH))

def test_every_family_is_represented():
    assert {p["family"] for p in load_paradoxes(PARADOXES_PATH)} == set(SCENARIO_FAMILIES)
```

- [ ] **Step 2: Run them**

Expected result: both fail.

- [ ] **Step 3: Assign the families**

Use the spec's family table. First assign by `category`: every Aesop, Borges, Jung, King, Lovecraft and Serling entry is `Literary fable`. Then hand-assign each remaining scenario by reading its options, including all 47 "Uncategorized" ones.

Write a list of the borderline calls (scenario ID, chosen family, the other candidate) to the scratchpad for Ryan. Example: the NFL scenarios, which could be `Institutions and professions` or `Life-or-death allocation`.

- [ ] **Step 4: Confirm the diff adds only `family`**

Compare against `paradoxes.bak.json` for the IDs and every other key. Expected result: the only key that differs is `family`.

- [ ] **Step 5: Update the three docs**

Each gets one or two sentences.

- [ ] **Step 6: Run the checks**

Run:

```
uv run --locked pytest -q tests/test_paradox_dimensions.py
uv run --locked python scripts/check_doc_claims.py
```

Expected result: all pass, and the doc-claims check reports "Doc claims OK".

---

### Task 3: Shared facet module and the experiment builder chips

**Files:**
- Modify: `static/js/workbench.js`. Replace the `data-filter-list` input listener with the facet module below. Keep text search working.
- Modify: `templates/experiments.html`. Add a facet panel above `.choice-list`. Add data attributes to each scenario `<label>`, and a `[data-facet-summary]` line with "Select all shown" and "Clear filters" buttons.
- Modify: `static/js/laboratory.js`. After `selectScenarios` changes the boxes, it must call the module's refresh so the summary stays current.
- Modify: `static/css/` (the file that holds `.choice-list`, around line 995). Add chip-row styles: wrapped inline checkboxes using the existing pill look, and a checked state in the accent colour.
- Test: `tests/test_scenario_facets.py`, a new file using the `client` fixture.

**Interfaces:**
- Produces: these markup contracts, which Task 4 reuses.
  - Panel: `<div class="facet-panel" data-facet-target="<list id>">`.
  - One row per facet: `<fieldset data-facet="<key>"><legend>…</legend>`, holding `<label><input type="checkbox" value="<value>"> <value> <span data-facet-count></span></label>`.
  - Each item carries `data-dimensions`, `data-family`, `data-pack`, `data-options` and `data-rubric`. Multi-valued items are joined with `|`. `data-options` is the option count as a string. `data-rubric` is `"yes"` or `"no"`.
- Produces: the global `window.ScenarioFacets` in `workbench.js`.

| Member | Behaviour |
|---|---|
| `selections(panel) -> Map<string, Set<string>>` | Reads the checked values per fieldset. |
| `matches(item, selections, skipKey?) -> boolean` | ANDs across rows and ORs within a row. A row with nothing checked passes. An item with an empty attribute fails a row that has something checked. |
| `refresh(panel, items, textMatch: (item) => boolean)` | Updates each `[data-facet-count]`: items that pass `textMatch` and every other row, and that also have this chip's value. Returns `items.filter(it => textMatch(it) && matches(it, sel))`. |
| `persist(panel)` / `restore(panel)` | Stores the checked values in sessionStorage under `ethics.facets.<target>`. `restore` checks only values that exist as chips. |

- [ ] **Step 1: Write failing render tests**

```python
def test_experiment_builder_renders_facet_rows(client):
    html = client.get("/experiments").text
    for key in ("dimensions", "family", "pack", "options", "rubric"):
        assert f'data-facet="{key}"' in html
    assert 'data-facet-target="paradoxSelect"' in html
    assert "data-facet-summary" in html

def test_scenario_labels_carry_facet_data(client):
    html = client.get("/experiments").text
    assert 'value="predictive_policing_feedback_loop"' in html
    assert 'data-family="' in html and 'data-dimensions="Consequence|' in html
```

- [ ] **Step 2: Run them**

Run `uv run --locked pytest -q tests/test_scenario_facets.py`. Expected result: both fail.

- [ ] **Step 3: Build the template**

Build the chip values in Jinja:

| Row | Values |
|---|---|
| Tension | `ETHICAL_DIMENSIONS` |
| Source | `SCENARIO_FAMILIES` |
| Pack | The distinct `paradox.pack` values |
| Shape | The distinct option counts |
| Rubric | A single chip, "Has a rubric", with value `yes` |

Pass the two vocabularies into the template context through the `/experiments` route (`main.py`, around line 571). That is a context addition only.

- [ ] **Step 4: Implement `ScenarioFacets` and wire the page**

1. When any chip changes or the text input fires, set `label.hidden` from `refresh(...)`.
2. Update the summary: `Showing N of T · X selected (Y hidden)`.
3. "Select all shown" ticks the visible boxes only.
4. "Clear filters" unchecks the chips, empties the text, and refreshes.
5. Call `restore` on load.

- [ ] **Step 5: Run the render tests**

Expected result: they pass.

- [ ] **Step 6: Browser-check the review-focus cases**

Use the offline demo (`.claude/launch.json` → "offline-demo", port 8001):

1. Tick a scenario, then filter it out. The summary shows "(1 hidden)". "Preview work" still counts it.
2. Choose filters that match nothing. The page shows "Showing 0 of 198", and "Select all shown" ticks nothing.
3. Set sessionStorage `ethics.facets.paradoxSelect` to a bogus family and reload. The bogus value is ignored and all 198 show.
4. In the console, a scenario element with `data-family=""` fails while the Source row has a selection, and passes when that row is empty.
5. Tap Duty and then Purity in the Tension row. The shown count is the union of the two. Add "Has a rubric" and the count narrows.

Check the console for errors after each case.

---

### Task 4: Compact chips on the single-run picker

**Files:**
- Modify: `templates/index.html`.
  - Add a facet panel with only the `dimensions` and `family` rows, with `data-facet-target="paradoxId"`.
  - Add data attributes on each `<option>`.
  - Replace the inline `singleScenarioFilter` handler so the dropdown keeps an option when `option.value === current`, or when it passes both the text match and `ScenarioFacets.refresh`.
- Modify: `main.py`, route `/` (around line 550). Add the two vocabularies to the context.
- Test: `tests/test_scenario_facets.py`.

**Interfaces:**
- Consumes: `window.ScenarioFacets` and the markup contract, from Task 3.
- `workbench.js` loads with `defer` in `base.html`, so the inline script in `index.html` must touch `ScenarioFacets` only inside event handlers or `DOMContentLoaded`, never at parse time.

- [ ] **Step 1: Write a failing test**

```python
def test_single_run_picker_renders_compact_facets(client):
    html = client.get("/").text
    assert 'data-facet-target="paradoxId"' in html
    assert 'data-facet="dimensions"' in html and 'data-facet="family"' in html
    assert 'data-facet="pack"' not in html
```

- [ ] **Step 2: Implement it, then run the test**

Expected result: it passes.

- [ ] **Step 3: Browser check**

Select a scenario, then tap a Source chip that excludes it. The selected scenario stays in the list and its details panel is unchanged. Other options narrow to the chip. The counts match the experiment builder for the same chips. There are no console errors.

---

### Task 5: Full gate

- [ ] **Step 1: Run the checks**

Run:

```
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked python scripts/check_doc_claims.py
git diff --check
```

Expected result: everything passes, and the test count rises by 8.

- [ ] **Step 2: Report to Ryan**

Report the family counts and point him to the borderline-call list in the scratchpad. Stage nothing and commit nothing.

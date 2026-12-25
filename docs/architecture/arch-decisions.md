# Architectural Decisions — ETC (Easier to Change)

## D1: App Factory + AppServices Dataclass
- **Why ETC**: tests inject `config_override`; adding a service = one field + one init line
- **Rule**: NEVER create module-level service instances — all wiring in `lifespan()` (`main.py`)
- **Rule**: all service access goes through `_get_services(request)` (`main.py`)

## D2: Arsenal Module Pattern (`lib/`)
- **Why ETC**: each module is framework-agnostic and copy-paste portable
- Core modules stay independent of FastAPI, HTTP request types, and router layers. Jinja rendering and view adapters belong in `presentation/`.
- **Rule**: dependencies enter via constructor — no hidden coupling to `main.py`

## D3: Flat JSON Storage + Strict Run IDs
- Human-readable JSON supports local backups and inspection. Process-local locks and atomic file writes coordinate snapshots and manifest updates.
- New run IDs match `^[A-Za-z0-9_-]+-\d{3,}$`. Stored record IDs must agree with the filename.
- Startup reconciles interrupted work. The operator can explicitly create strict copies using `migrate_legacy_run_ids()`. The alias persists on the copy and the original stays on disk.

## D4: N-Way Paradox Support (2-4 Options)
- `{{OPTIONS}}` renders two to four canonical options. The supported range is part of the evidence and response contracts.
- **Rule**: option IDs are sequential ints from 1; legacy `{{GROUP1}}`/`{{GROUP2}}` still works
- **Reference**: `render_options_template()` (`query_processor.py`)

## D5: HTMX Dual-Response Pattern
- **Why ETC**: same endpoint serves JSON or HTML partial based on `HX-Request` header
- **Rule**: partials in `templates/partials/`, full pages in `templates/`
- The run evidence response varies on `HX-Request` and uses `Cache-Control: no-store`. HTMX receives escaped text in an HTML fragment.

## D6: AI Choice Inference Fallback Chain
- The current protocol validates the structured response before accepting a direct choice. A refusal, conditional response, or permitted abstention is a terminal outcome.
- Bounded correction can recover invalid output. Eligible missing choices can use a conservative heuristic and the optional classifier enabled by `AI_CHOICE_INFERENCE_ENABLED`. Inference and correction are recorded as provenance.
- Compatible legacy runs retain their saved protocol.

## D7: Analysis Prompt as External File
- **Why ETC**: `templates/analysis_prompt.txt` editable without code changes
- **Rule**: uses `string.Template.safe_substitute` — NOT f-strings or `.format()`

## D8: Composition Over Inheritance
- `ExperimentRunner` and `CounterfactualEngine` compose `QueryProcessor` + storage
- **Rule**: NEVER subclass service classes — compose via constructor injection

## D9: Scenario Prose as Data
- Scenario definitions and authored annotations are data. The current renderer consumes scenario-specific limitations from `report_overrides.json`. Theme guidance in `report_themes.json` is historical and no longer loaded by `lib/report_prose.py`; unused inline SVG chart helpers (`lib/report_charts.py`) have been removed.
- **Rule**: `presentation/reporting.py` MUST NOT branch on a specific paradox ID
- **Where**: `lib/report_prose.py` owns the rationale-theme taxonomy and all override resolution;
  `presentation/reporting.py` composes report context and never reads the JSON itself
- **Rule**: tests that assert on report prose MUST pass `ReportGenerator(overrides_path=...)` a
  fixture, never the shipped file — otherwise editing the paradox library breaks the test suite
- **Trade-off**: prose templates use `str.format`, so literal braces must be doubled

## D10: Browser-Native Reports
- Single-run and comparison reports are self-contained HTML documents built with Jinja2.
- Print styles and browser Print / Save as PDF handle pagination and PDF export. Download HTML saves a portable copy.
- No server PDF engine or native font/GTK dependencies. Do not add a second rendering backend.
- Opening a report uses saved evidence and does not generate paid narrative calls.
- Single-run documents use the executive brief adapter; comparisons use their own typed context.

## D11: Immutable Historical Execution Evidence
- New runs snapshot their scenario and persist rendered stimulus, canonical options, configuration and per-response order mappings.
- `resolve_paradox()` uses the saved snapshot first, then reconstructs legacy records from their saved prompt/options. It never replaces history with the live library.
- Display, analysis, reporting, resume and counterfactuals use that same resolver.
- Resume keeps the original scenario and stimulus. Applying a corrected scenario requires a new run; record `predecessorRunId` to identify the prior experiment.
- Counterfactuals record their source iteration and hold the selected order fixed while changing the hypothetical evidence. Their report is descriptive.
- Legacy runs without sufficient stored stimulus cannot be reconstructed for counterfactual execution. Missing historical evidence must not be guessed from current content.

## D12: Per-Iteration Option Permutation

- New runs default to per-iteration shuffling where their template can express reordered options. The persisted seed determines the order for each iteration. A correction uses the same ordering as the original attempt.
- The run-level prompt records the canonical rendering. Attempt prompts record the actual rendering and outcome records preserve the displayed and canonical choices where available.
- Compatible legacy runs carrying a run-level `shuffleMapping` keep that fixed permutation. Resume requires enough saved protocol and stimulus information to preserve the design.

## D13: Closed Vocabulary for Scenario Dimensions
- **Why ETC**: `category` is free-text provenance ("Aesop", "Authored: Epistemic Ethics") —
  47 of 197 scenarios had none and 77 distinct values covered 197 items, so nothing could be
  stratified by the ethical tension a scenario stresses.
- **Rule**: `dimensions` draws from `ETHICAL_DIMENSIONS` (`lib/paradoxes.py`) — deliberately
  the SAME seven labels the analyst prompt scores, so scenario design and fingerprint output
  are directly comparable.
- **Rule**: membership is validated at load. An unknown value raises — a typo must not
  silently create an eighth dimension nothing aggregates on.
- **Rule**: no dimension may cover >85% of the library. A saturated tag stratifies nothing;
  `tests/test_paradox_dimensions.py` enforces this.
- **Trade-off**: current assignments are a blind model re-coding against the codebook
  (2026-12-12) that replaced the lexicon first pass; each carries a `dimensionReview` note and
  still needs human review. The backfill protects reviewed records even with `--overwrite`.
- **Browse axis**: `family` (seven closed values, validated at load) groups scenarios by kind
  for the faceted pickers. It is an annotation, so it does not change `revision`; `category`
  stays provenance and is never a facet.

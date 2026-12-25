# Completion state

## December 24, 2026 working tree

Local changes following `242254d` harden Laboratory workbench interactions with Node regression coverage (`4474b6c`), add 12 Kobayashi Maru scenarios to `paradoxes.json` (`d0b1cca`, bringing the library to 210 scenarios), and remove unused core, reporting, and presentation code (`3ad7dce`, `c3bed05`, and this working tree): deleting `lib/report_charts.py`, dropping the unused `report_themes.json` loader and theme tables from `lib/report_prose.py`, pruning unused fields and models from `lib/report_models.py`, `presentation/reporting.py`, `presentation/executive_reporting/adapters/ai_ethics.py`, and `presentation/view_models.py`, deduplicating retry backoff handling in `lib/ai_service.py`, removing unused helpers/parameters in `lib/paradoxes.py`, `lib/prompt_templates.py`, `lib/query_errors.py`, and `lib/query_processor.py`, and dropping obsolete `fontTools` logger suppression from `main.py`.

| Acceptance evidence | Status |
| --- | --- |
| Owner gate on these changes | Pending (`bash scripts/verify_local.sh` against the exact working tree) |
| Browser and keyboard or voice walkthrough | Pending |
| Long-form PDF, slide and PowerPoint inspection | Pending |
| Deliberately bounded live provider verification | Pending owner decision |
| Independent annotation and rubric calibration | Pending human review |

Record the revision and local changes alongside the owner result. An index or previous passing run cannot establish acceptance of this working tree.

## December 12, 2026 historical working tree

Local changes following `a337800` promoted **Experiments** to `/` (with `/runs` and legacy query redirects), refreshed the local workbench in a light classroom layout with a client-side **Class warm-up** discussion dialog (standalone reports keep their Candlelight tokens), added direct experiment launch (`POST /api/experiments?launch=true`) and live OpenRouter model/price autocomplete (`GET /api/models/catalog`, removing static `models.json` and deriving fingerprint models from saved runs), and introduced annotation-independent ordering seeds, decision procedure compatibility (`executionRevision`), submission and usage records, nested evidence validation, matrix continuation limits, read-only bundle verification (`scripts/preview_bundle.py`), separate polling status, selection controls, and protected annotation backfill. See the [worked study](HANDBOOK.md#worked-study) and the [execution contracts](docs/architecture/execution-context.md).

## November 12, 2026 historical working tree

The local workbench now has an offline review path, an isolated synthetic demo, saved Laboratory plans with request ceilings and stop controls, and a preview for selected counterfactual interventions. Recovery separates degraded records from valid evidence and uses an explicit legacy copy operation. Reports and exports expose the measurements, limitations, and provenance behind their claims.

Acceptance is pending on the current working tree. Run the owner gate from the checkout and retain its result with the revision being checked.

Ryan's November 12 demo log showed successful startup on loopback port 8001. The accompanying screenshot showed both synthetic records on the initial page and prompted improvements to checkbox alignment, report access, and the offline history layout. The demo screenshot predates those layout edits. GitNexus completed indexing and reported truncation during analysis.

```bash
bash scripts/verify_local.sh
```

The gate covers locked dependencies, pinned Ruff and mypy, focused core typing, the pytest suite with a provider-call guard, documentation claims, and Git whitespace. It produces no evidence about browser printing, actual provider behavior, or assistive-technology use.

## Historical verification

Historical: Ryan reported 192 passing cases on 2026-09-14. In October he reported 210 passed and 5 failed after a later remediation, with focused typing and documentation passing. The original Ruff invocation did not execute. Corrections to the command and fixtures followed. Those runs describe earlier worktrees.

## Acceptance still open

- Current owner-run automated gate.
- One synthetic walkthrough of the exact current workbench, including keyboard and voice use.
- Browser print, PowerPoint, and slide layout with long content and incomplete records.
- A bounded live run through the chosen provider, when the owner chooses to spend calls.
- Human review and calibration of authored scenarios and rubrics.

The operating model remains a local single process. See the [roadmap](ROADMAP.md) for follow-up work.

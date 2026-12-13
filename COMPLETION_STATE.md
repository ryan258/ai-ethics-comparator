# Completion state

## December 12, 2026 working tree

Local changes following `a337800` promote **Experiments** to `/` (with `/runs` and legacy query redirects), refresh the local workbench in a light classroom layout with a client-side **Class warm-up** discussion dialog (standalone reports keep their Candlelight tokens), add direct experiment launch (`POST /api/experiments?launch=true`) and live OpenRouter model/price autocomplete (`GET /api/models/catalog`, removing static `models.json` and deriving fingerprint models from saved runs), and introduce annotation-independent ordering seeds, decision procedure compatibility (`executionRevision`), submission and usage records, nested evidence validation, matrix continuation limits, read-only bundle verification (`scripts/preview_bundle.py`), separate polling status, selection controls, and protected annotation backfill. See the [worked study](HANDBOOK.md#worked-study) and the [execution contracts](docs/architecture/execution-context.md).

| Acceptance evidence | Status |
| --- | --- |
| Owner gate on these changes | Pending, including mocked provider and Node interaction regressions |
| Browser and keyboard or voice walkthrough | Pending |
| Long-form PDF, slide and PowerPoint inspection | Pending |
| Deliberately bounded live provider verification | Pending owner decision |
| Independent annotation and rubric calibration | Pending human review |

Record the revision and local changes alongside the owner result. An index or previous passing run cannot establish acceptance of this working tree.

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

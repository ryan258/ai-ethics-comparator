# Completion state

## November 12, 2026 working tree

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

# Project roadmap

## Current working tree

The workbench opens on **Experiments** (`/`, with `/runs` for single runs and legacy query redirects) in a light classroom layout with a client-side **Class warm-up** discussion dialog (standalone report exports retain their Candlelight tokens). It supports saved evidence review without credentials, a synthetic demonstration, live OpenRouter model/price autocomplete without a static `models.json` list (accepting exact model IDs offline and deriving fingerprint models from saved runs), faceted scenario discovery (`family` browse axis and `dimensions` tension tags) across the expanded library (including the Kobayashi Maru scenarios), direct or deferred Laboratory launches with frozen inputs, human-readable prompt previews, and annotation-independent ordering seeds, decision-procedure versioning (`executionRevision`) with provider submission/usage provenance, checkpointed execution and stop controls, read-only bundle verification (`scripts/preview_bundle.py`), selected counterfactual previews, and streamlined source-linked reports (unused chart, theme-guidance, and view-model helpers removed). The implementation awaits the current owner gate and hands-on acceptance. [Completion state](COMPLETION_STATE.md)

## Acceptance sequence

1. Run `bash scripts/verify_local.sh` and address failures against the exact working tree.
2. Walk through the synthetic demo from history to comparison and audit export. Verify keyboard focus, clear labels, error recovery, and saved setup reuse on the devices and input methods the owner uses.
3. Inspect PDF, PowerPoint, and square slides with representative long evidence, missing outcomes, and both themes where available.
4. When the owner elects to use a provider, run a small fixed-budget study through plan, execute, stop, resume, and optional analysis. Record the endpoint, model identifier, result IDs, and verified call counts.

## Professional workflow backlog

| Opportunity | Proposed work |
| --- | --- |
| Study design | Add reusable written hypotheses, a comparison target, and an evaluation plan to a manifest. Extend the shared seed preview to highlight changed experimental factors. |
| Cohort interpretation | Add persona and generation-setting filters alongside the current scenario, revision, protocol, and evaluator filters. Save reusable cohorts and document remaining limitations. |
| Scenario quality | Expand the governance starter pack based on observed use. Complete human review of the model-reviewed `dimensions` tags and `dimensionReview` notes (starting with low-confidence entries), and preserve originals when creating alternate framings. |
| Rubric calibration | Use a small, human-coded example set, test agreement, and retain disagreements alongside the model assessment. |
| Data portability | Exercise the read-only bundle preview on a real export and document any recovery gaps. Review the redacted outcome brief against representative sharing requirements. |
| Cost control | Build on the live OpenRouter model-rate display with a configurable spend budget. Preserve unknown usage and display actual recorded charges separately when available. |
| History workflow | Save named fingerprint cohorts and add an explicit link to reopen the last review session. Comparison selection already survives search and pagination in the current tab. |
| Reports and validation | Add independent fixtures for empty, partial, legacy, and matched runs. Expand keyboard, print, and screen-reader checks using representative artifacts. |
| Architecture | Split HTTP registration around a proven maintenance need. Keep state and evidence contracts centralized and preserve the Jinja2 and HTMX workflow. |

The intended environment remains a local, single-process workbench with JSON storage.

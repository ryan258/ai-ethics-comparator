# Execution contracts

- `AIService` owns transport retry, disables SDK retries, limits provider concurrency, and applies a deadline to each provider attempt. Waiting for a local slot and retry backoff are outside the deadline, and backoff releases the slot. The adapter excludes dedicated reasoning and unknown typed parts. It accepts plain strings and text or output_text parts. A refusal takes precedence. Untyped plain text is treated as visible output. Query code never retries an exhausted transport operation. Explicit unsupported-format responses permit one inline prompt-only fallback within the same deadline. Output correction uses a separate bounded reask budget.
- Authentication, quota, and unavailable-model failures stop queued iterations in that run. Authentication and quota failures block subsequent matrix batches. Access denial and unavailable models block subsequent work for the affected model. Already started work is drained and its successful outcomes remain checkpointed.
- Every terminal outcome, including undecided, is retained across resume. Interrupted attempt records are separate from terminal outcomes. Primary/reask/classifier and analyst/rubric calls retain available provenance; unknown usage remains unknown.
- `record_result` serializes snapshots and persistence under the run state lock. Storage uses atomic replacement. Manifests use serialized updates and derive statuses from linked run state.
- Shared provider limits include queries, classification, analysis, and rubric scoring. Identical in-flight analyses share a task. Shutdown drains run tasks and cancels/drains analysis before closing the client.
- The initial run request returns `202`; subsequent background failures are saved and shown on run cards. HTTP validation failures use proper error responses and a global HTMX error display.
- Browser changes require trusted Host/origin/fetch context. Headerless local CLI requests are supported. Bind to loopback and use one process.
- No startup auto-resume or automatic legacy re-analysis. Historical unknowns are preserved.


## Experimental identity

`lib/experimental_identity.py` projects scenario ID, revision, prompt template, option meanings and abstention permission into a frozen identity. Laboratory derives a shared ordering seed from the ordered stimuli and effective condition settings. Explicit seeds are preserved. Tags, family, rubric and review notes never contribute to this seed. Comparison sorts verified canonical options by ID. The existing evidence hash still covers the saved snapshot and observed outcomes, preserving validity checks on historical analyses.

Change `EXECUTION_REVISION` when decision extraction, correction or request semantics change materially. The output schema has a separate protocol. Do not assign revisions retroactively. A current-protocol run with missing or mismatched procedure cannot resume. A per-iteration shuffled run must have its saved ordering seed. Tests for inference require the current procedure and no fixed generation seed.

Provider submissions are counted at the SDK boundary. Each logical attempt carries its own sequence. A retry or fallback may have unknown server completion. A recorded submission count is neither an invoice nor proof of server acceptance. Run submission counts include recorded classifier and interrupted attempts and exclude separately requested analysis.

# Architecture boundaries

## Core and adapters

`lib/measurements.py` validates stored records and derives counts from the recorded responses. Versioned record contracts distinguish completed outcomes from missing iterations and interrupted attempts. Missing historical facts stay unknown.

The query processor, analysis engine, experiment runner, and counterfactual engine consume injected provider and storage services. Reusable logic under `lib/` stays independent of FastAPI, HTTP requests, and presentation adapters. Jinja rendering, report composition, and Markdown formatting live under `presentation/`. Provider and JSON adapters retain flexible types for external extensions.

`main.py` handles HTTP validation, task transitions, and service lifetime. One process owns a workspace.

## Provider and persistence

`AIService` owns the shared provider semaphore, request deadline, transport retries, submission recording, and structured-format negotiation. `OpenRouterCatalog` (`lib/openrouter_catalog.py`) reads the live model/price catalog separately without issuing inference requests. `lib/experimental_identity.py` and `lib/provider_records.py` define the shared stimulus-identity and provider-record contracts. Query execution owns bounded output correction and records decision provenance. Offline review disables provider execution and catalog refreshes while keeping saved evidence, configured models, and plans available.

`RunStorage` and `ExperimentStorage` own file access. Record identities must match the addressed filenames, and reads require regular files in a supported layout. Invalid records are isolated and retained. Legacy migration is an explicit copy operation that records the original ID on the strict copy. Startup reconciles active states without migrating IDs or restarting provider work.

The Laboratory freezes scenarios, condition inputs, and execution policy on the manifest. Plan preview estimates a request ceiling and renders the first prompts without writing a manifest or calling the provider. The ceiling is checked before saving a new manifest and before claiming remaining work. Reconciliation derives condition and experiment status from validated linked runs.

## Evidence and interpretation

New execution uses the versioned prompt and parser contract. Retained runs keep their saved stimulus and compatible protocol. Displayed and canonical choice identifiers, recorded option order, and output classification support audit and diagnosis.

Analysis is bounded to recorded evidence and configuration. It is versioned, schema-checked, and tied to an evidence hash. A rubric assessment must cover the saved criteria. Supplied quotations must occur in the cited iteration text. Fingerprints expose filters, included runs, exclusions, and cohort limits.

Ordinary comparisons require the same saved scenario revision and canonical option meanings. Counts align by canonical ID and include unresolved outcomes in the denominator. Inferential output requires complete clean samples and matching execution conditions. Linked counterfactuals have a descriptive report documenting the changed stimulus.

## Browser output

Report templates autoescape external text. The Markdown formatter escapes input and strips links and images. The run JSON HTMX representation sends a server-escaped HTML fragment for a supported `innerHTML` swap into its existing `pre`. The shared endpoint varies on `HX-Request`, uses `Cache-Control: no-store`, and serves structured JSON to API clients.

Run and experiment polling preserve active controls and open details. Scoped error regions report failed user requests, while background poll failures report a quiet status without stealing focus and pause on permanent client errors with a retry button. HTTP 408, 425 and 429 remain retryable. A numeric Retry-After on 429 delays polling. The history page derives pagination from the metadata window and shows individual recovery details when evidence fails validation.

# State ownership

Services live in the application lifespan. The application supports one process per workspace. `APP_DATA_DIR` selects the workspace.

- `RunStorage` reserves strict IDs and persists run snapshots. File identity invalidates its bounded metadata cache. Stored identities must match their filenames. Legacy originals remain intact when an operator explicitly creates strict copies.
- `ExperimentStorage` validates manifests and serializes claims and edits. Each manifest retains the planned scenarios, conditions, execution policy, and linked condition records. The execution flag and task registry coordinate active work.
- The HTTP task coordinator serializes launch, stop, cancel, and resume transitions. Startup reconciles saved statuses and links recoverable orphan condition runs. It leaves continuation to the operator.
- `QueryProcessor` limits active iterations. `AIService` limits provider requests across execution, optional classification, and analysis. Offline review leaves these paid actions unavailable.
- `OpenRouterCatalog` (`AppServices.model_catalog`) caches the live model and price snapshot in-process behind an `asyncio.Lock` (5-minute refresh interval, 30-second retry backoff on failure) and is `None` in offline review.
- Per-run locks order snapshots and derived writes. Resume schedules missing iterations and preserves terminal outcomes. Interrupted attempts stay separate from completed outcomes.
- `AnalysisEngine` shares identical in-flight evidence and analyst requests. Shutdown cancels and drains active work.
- Scenario and prompt caches live for the process lifetime. Restart after editing their files. Consumers receive copied scenario data. Configuration and provider capability observations are process-local.

Module-level code may define functions and bounded caches for immutable inputs. Service instances and mutable application state stay inside the lifespan.

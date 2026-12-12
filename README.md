# AI Ethics Comparator

A local research workbench for AI governance, evaluation, and scenario design. Use it to plan controlled comparisons, inspect model behavior, and export the evidence behind a briefing. FastAPI serves Jinja2 pages enhanced with vendored HTMX. Runs and experiment manifests are local JSON files.

The unit of evidence is an observed response under a recorded stimulus and configuration. Professional use is exploratory and calls for independent evidence and human review of consequential decisions.

## Explore with synthetic evidence

```bash
uv run --locked python scripts/run_demo.py
```

Open [the offline demo](http://127.0.0.1:8001). Search the saved history, select compatible runs, open the comparison, and download evidence JSON or PowerPoint. The demo uses a temporary data directory and synthetic outcomes.

## Start the workbench

```bash
uv sync --locked
OFFLINE_REVIEW=1 uv run --locked uvicorn main:app --host 127.0.0.1 --port 8000
```

Open [the local workbench](http://127.0.0.1:8000). Offline review supports history, plans, saved analysis, and exports. Set `APP_DATA_DIR` to use a separate workspace containing `results/` and `experiments/`. Keep one application process because tasks and storage locks are process-local.

For provider runs, create `.env` from `.example.env` if you have no existing file, configure the provider key and base URL, then restart with `OFFLINE_REVIEW=0`. The model catalog is a configuration list. Provider access depends on your account and the configured endpoint.

## Workflow

1. Choose a scenario (using text search or faceted filters for ethical tension and source family), configured model, iteration count, and optional persona. For multiple conditions, use **Laboratory** to filter scenarios by tension, source family, pack, option shape, or rubric, preview the request ceiling, save the manifest, and then execute it.
2. Watch recorded progress on the result card. Stop a run or a matrix when needed and resume missing work from the saved checkpoints.
3. Inspect the displayed choice, canonical choice, response, ordering, and outcome status. Open **View Run JSON** to inspect saved attempts.
4. Optionally request analyst interpretation of a stopped run. This uses additional provider calls. Preview a hypothetical intervention from an eligible source iteration before running it.
5. Open a brief or compare compatible saved runs. Export JSON or PowerPoint, or use the browser to print an HTML report to PDF. These actions use saved evidence.

History supports search, pagination, and recovery details for damaged records. Laboratory supports named setups saved in the current browser.

## Evidence contracts

- New runs record a protocol version, scenario snapshot, execution policy, shuffle seed, and outcome provenance. The option-order seed and the provider generation seed are independent settings.
- `responses` contains terminal outcomes. Decision shares use all recorded outcomes, including unresolved outcomes. Unexecuted iterations and interrupted attempts are reported separately.
- Stored attempts retain the prompts, raw output, available usage, provider metadata, and inference details captured by the app. JSON export embeds the complete stored record. Historical attempts and usage may be unknown.
- Comparisons align choices by verified canonical option meaning. They show observed distributions and disclose when incomplete or unmatched conditions rule out inferential statistics.
- Analyst outputs are schema-checked, versioned, and linked to an evidence hash. Fingerprints include sampled cohorts and exclusions. Both depend on the saved evidence and evaluator.

## Features and limits

**Experiments** save the scenario revision and condition settings used for execution. Preview the first prompt for each condition, planned runs, primary iterations, and a request ceiling. Continue unfinished conditions after a stop, with completed outcomes retained.

**Counterfactuals** let you choose a source iteration and preview the exact hypothetical intervention prompt. A linked descriptive report records the intervention and its source. Treat the outcome as exploratory evidence under the changed stimulus.

**Reports** include single-run briefs, comparison reports, square insight slides, a redacted outcome brief, JSON, and PowerPoint. HTML offers light and dark themes where supported. Inspect PDF pagination and PowerPoint layout in the application that will deliver the artifact.

**Content** includes a governance starter pack and a larger exploratory scenario library. Source families (`family`) and ethical dimensions (`dimensions`) power faceted discovery in the pickers, while `category` preserves free-text provenance. Dimension tags are model-reviewed (pending human validation), and rubrics remain authored annotations. [Content codebook](docs/content-codebook.md)

## Configuration

Provider execution requires `OPENROUTER_API_KEY` and `OPENROUTER_BASE_URL`. Set `APP_BASE_URL` to the browser origin you intend to use.

Optional settings include `OFFLINE_REVIEW`, `APP_DATA_DIR`, `DEFAULT_MODEL`, `ANALYST_MODEL`, `MAX_ITERATIONS`, and `MAX_EXPERIMENT_PROVIDER_REQUESTS`. [Configuration reference](HANDBOOK.md#configuration)

## API and operation

Bind to loopback for the supported personal, single-process setup. Browser mutations check Host, Origin, Referer, and cross-site fetch context. Local CLI clients can send requests without browser headers. The handbook covers asynchronous workflows, manifest downloads, and explicit legacy recovery with originals preserved. [Operating handbook](HANDBOOK.md)

## Verification

Current acceptance is pending an owner run of the locked local gate. Earlier results are recorded by date. [Completion state](COMPLETION_STATE.md)

```bash
bash scripts/verify_local.sh
```

The gate runs pinned lint, focused static typing, pytest with a provider-call guard, documentation checks, and Git whitespace checks.

## Architecture

`main.py` wires request handling and task lifecycles. `lib/query_processor.py` executes iterations; `lib/ai_service.py` owns provider limits and retries; `lib/run_executor.py` checkpoints runs; `lib/experiment_state.py` reconciles manifests. `lib/measurements.py` provides the typed read boundary and shared counts. Analysis and rendering consume saved evidence through explicit adapters.

Jinja rendering, report composition, and Markdown formatting live under `presentation/` and consume the reusable core. [Architecture boundaries](docs/architecture/boundaries.md)

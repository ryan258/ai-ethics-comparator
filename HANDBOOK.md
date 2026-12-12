# Operating handbook

## Run locally

Use Python 3.12 or newer and one application process. The demo starts an isolated loopback server with synthetic records on port 8001. Use its history and reports to learn the workflow.

```bash
uv run --locked python scripts/run_demo.py
```

For your saved evidence, use the regular workbench on port 8000. It opens in offline review when provider configuration is absent or `OFFLINE_REVIEW=1` is set.

```bash
uv sync --locked
OFFLINE_REVIEW=1 uv run --locked uvicorn main:app --host 127.0.0.1 --port 8000
```

Use an existing `.env` or copy `.example.env` to `.env` if you want live provider execution. Set the credential and endpoint, then restart with `OFFLINE_REVIEW=0`. Keep `.env`, saved prompts, responses, analyses, and exports private. A reload or restart interrupts live work. Startup reconciles saved statuses and leaves continuation to you.

## Configuration

| Variable | Meaning |
| --- | --- |
| `OFFLINE_REVIEW` | Set to `1` to disable provider requests while using saved evidence and planning tools. |
| `APP_DATA_DIR` | Workspace containing `results/` and `experiments/`. Defaults to the checkout. |
| `OPENROUTER_API_KEY` | Credential for provider execution. |
| `OPENROUTER_BASE_URL` | OpenAI-compatible provider endpoint. |
| `APP_BASE_URL` | Application URL for the intended browser origin and provider referrer. |
| `APP_HOST` | Host for the Python entrypoint. Uvicorn CLI uses its own `--host` flag. |
| `APP_NAME` | Application title. |
| `DEFAULT_MODEL`, `ANALYST_MODEL` | Model IDs. Each defaults to the first configured model when unset. |
| `REPORT_THEME` | `dark` or `light`. |
| `MAX_ITERATIONS` | Maximum requested iterations per run. Defaults to 50. |
| `MAX_EXPERIMENT_PROVIDER_REQUESTS` | Hard ceiling for a matrix's estimated provider requests. Defaults to 5,000. |
| `AI_CONCURRENCY_LIMIT` | Shared provider-call limit, including analysis. Defaults to 2. |
| `AI_MAX_RETRIES` | Transport retries after the first attempt. Defaults to 2. |
| `AI_RETRY_DELAY` | Base backoff delay in seconds. Defaults to 2. |
| `AI_REQUEST_TIMEOUT` | Deadline for each provider attempt. Waiting for a local slot and retry backoff are excluded, and backoff releases the slot. Defaults to 120 seconds. |
| `AI_CHOICE_INFERENCE_ENABLED` | Enables an additional classifier for eligible unclear choices. Defaults to false. |

The model catalog comes from `models.json`, then the environment fallback when the file is absent. `GET /health` reports whether provider settings enable requests. Model availability and account access are established when requests run.

## Single runs and recovery

On **Single Run**, filter scenarios by text or faceted tension/source chips, then choose a scenario, model, and iteration count. Optionally set a persona and generation parameters. The run card shows checkpointed progress, recorded choices, and output issues. Use **View Run JSON** for recorded prompts and attempts, or **Download evidence JSON** to retain the audit record.

`POST /api/query` accepts `modelName` and `paradoxId`. Optional fields include `iterations`, `systemPrompt`, `params`, `shuffleOptions`, `shuffleSeed`, and `optionOverrides`. A successful JSON response returns `202` with the saved run ID. Subsequent provider failures appear in the record's `status` and `lastError`.

```bash
curl --fail-with-body http://127.0.0.1:8000/api/runs/RUN_ID
curl --fail-with-body -X POST http://127.0.0.1:8000/api/runs/RUN_ID/cancel
curl --fail-with-body -X POST http://127.0.0.1:8000/api/runs/RUN_ID/resume
```

Resume can continue a failed, interrupted, or cancelled run under its saved scenario and compatible execution policy. It executes only missing iterations and preserves recorded outcomes. A cancelled in-flight provider attempt may have unknown completion and usage. Individual resume is blocked while its experiment is actively executing.

Counts include requested, recorded, decided, unresolved, and missing. Output errors are also visible and can overlap with unresolved outcomes. Shares use the number of recorded outcomes. The current protocol distinguishes direct, corrected, and inferred choices from refusal, conditional response, invalid output, and eligible abstention. Older records may lack those details.

## Laboratory

1. Filter scenarios by text or facets (tension, source family, pack, option shape, and rubric) and select scenarios and models. Adjust iterations and option order.
2. Choose **Preview work and call ceiling** to see planned runs, primary iterations, the maximum provider requests under the current policy, and each first prompt with its realized order. The ceiling includes potential corrections, transport retries, structured-format fallback, and the optional classifier. Planning rejects estimates over the configured limit. Continuation checks the remaining work against the current limit before claiming it. Analysis calls are separate.
3. Use **Save manifest** to freeze the scenario snapshots, conditions, shuffle seeds, and execution policy. Download the manifest JSON for the study record.
4. Use **Execute Experiment** when ready. **Stop experiment** stops the matrix and checkpoints in-flight conditions. Cancel an individual run if you want the rest of the matrix to proceed.
5. Use **Continue unfinished conditions** to resume a stopped matrix. Completed cells retain their evidence. Ambiguous historical cells may require individual recovery.

The browser stores named setups locally for quick reuse. The manifest is the persisted experiment record. The workbench limits active root jobs to eight and shares the configured provider semaphore across model calls.

`POST /api/experiments/preview` and `POST /api/experiments` accept the same JSON body with `title`, `paradoxIds`, `conditions`, and optional `tags`. Each condition includes `modelName` and can include `iterations`, `systemPrompt`, `params`, `shuffleOptions`, and `shuffleSeed`. Preview returns `runs`, `primaryIterations`, `maximumProviderRequests`, `providerRequestLimit`, `conditions`, `scenarioSnapshots`, and `promptPreview` without a provider request or manifest write.

Download the experiment evidence bundle from a stopped matrix or `GET /api/experiments/EXPERIMENT_ID/export`. The `.jsonl` bundle starts with the saved manifest, then includes one line per linked run or an explicit unavailable record. Each available record includes the SHA-256 of its compact, key-sorted, ASCII-escaped JSON. Export reads each file independently. Leave the matrix stopped while the download runs. The complete bundle may contain private prompts and responses.

## Counterfactuals

On a stopped eligible run, open the counterfactual plan, choose a source iteration, and optionally edit the hypothetical evidence. **Preview intervention** displays both primary prompts and the request ceiling. **Run this intervention** starts one linked run. **Run matched baseline and intervention** samples both prompts again with the same model, settings, and fixed source option order. The matched pair uses twice the primary iterations and the report remains descriptive.

For API use, preview with `POST /api/runs/RUN_ID/counterfactual/preview` and send `iteration` plus optional `hypothesis` as JSON. Pass those fields and the preview's `promptHash` as `prompt_hash` to `POST /api/runs/RUN_ID/counterfactual`. For a matched pair, also pass `matched_baseline: true` and the preview's `matchedBaseline.promptHash` as `baseline_prompt_hash`.

## Analysis and fingerprints

Select an analyst from a stopped run with recorded outcomes. Generation and regeneration use provider calls. Existing schema-valid analysis remains viewable in offline review. Identical in-flight analysis operations share work.

The analysis payload contains the saved scenario, run conditions, and bounded per-iteration evidence. The analyst receives one recorded explanation or raw fallback per iteration. The JSON audit export retains the full stored attempt history. Rubric assessment can add a second model call. Its output is checked against the saved criteria, and any supplied quotations must match the recorded iteration text. The rubric remains an authored, model-assessed instrument.

The fingerprint lists completed, full-length, error-free runs with current analysis and lists exclusions. Filter by scenario, revision, evaluator, or protocol to inspect a more specific cohort. Read its intervals in the context of the sampled scenarios, configurations, and evaluator.

## Reports and exports

| Route | Result |
| --- | --- |
| `/reports/runs/{run_id}` | Printable HTML brief with outcome table, configuration, prompt, and evidence reference |
| `/reports/runs/{run_id}?theme=light` | Light brief. The dark theme is also supported. |
| `/reports/runs/{run_id}?view=slides` | Square HTML insight slides |
| `/reports/runs/{run_id}?view=shareable` | Redacted outcome brief with generic option IDs, counts, shares, and status |
| `/reports/compare?run_ids=ID1,ID2` | Comparison of two to four compatible saved runs |
| `/reports/counterfactuals/{run_id}` | Descriptive child and parent comparison |
| `/api/runs/{run_id}/export?format=json` | Evidence export with the complete stored run and derived fields |
| `/api/runs/{run_id}/export?format=pptx` | PowerPoint briefing |
| `/api/experiments/{exp_id}` | Manifest JSON |

Choose **Download HTML** or **Print / Save as PDF** in a report. Review page breaks, paper size, and text clipping before sharing. Use the **Redacted outcome brief** to share a summary with generic options and aggregate outcomes. Share the downloaded file because the local URL contains the run ID. The evidence JSON and standard brief contain source material.

A comparison requires the same stored scenario and verified canonical option meanings. Different personas, configurations, and incomplete runs can still yield descriptive comparisons. Exploratory distribution tests require complete nonempty runs, matched protocol, prompts, persona, generation parameters, and realized option-order frequencies, plus clean choices and adequate counts. The report explains which conditions limit inference. Pairwise tests are unadjusted.

## API index

| Method | Route |
| --- | --- |
| GET | `/health`, `/api/paradoxes`, `/api/fragments/paradox-details` |
| GET | `/api/runs`, `/api/runs/{run_id}` |
| POST | `/api/query`, `/api/runs/{run_id}/resume`, `/api/runs/{run_id}/cancel` |
| POST | `/api/runs/{run_id}/counterfactual/preview`, `/api/runs/{run_id}/counterfactual` |
| POST | `/api/runs/{run_id}/analyze`, `/api/insight` |
| GET | `/api/experiments`, `/api/experiments/{exp_id}` |
| POST | `/api/experiments/preview`, `/api/experiments`, `/api/experiments/{exp_id}/execute`, `/api/experiments/{exp_id}/stop` |
| GET | `/api/models/{model_id}/fingerprint`, `/fragments/fingerprint` |

## Backup and historical recovery

Stop the workbench and back up `results/` and `experiments/` together from the configured workspace before any deliberate repair or migration. The history view can identify a damaged run by filename. Startup keeps invalid records on disk and continues with valid records.

The preview reports invalid files and missing historical facts without writing anything. With a separate workspace, point `--root` at its `results/` folder.

```bash
uv run --locked python scripts/preview_legacy_runs.py
```

For older filenames lacking the strict numeric suffix, make strict-ID copies only after reviewing the backup. This command uses `APP_DATA_DIR` from the current environment or `.env` and prints the old-to-new ID map.

```bash
uv run --locked python -c 'import asyncio; from dotenv import load_dotenv; from lib.config import AppConfig; from lib.storage import RunStorage; load_dotenv(); print(asyncio.run(RunStorage(str(AppConfig().results_path)).migrate_legacy_run_ids()))'
```

The strict copy records `legacyRunId`. Repeating recovery reuses the same mapping while the copy is valid. The original file and its bytes remain on disk. Previously migrated files without an alias need their original ID mapping recovered from a backup or contemporaneous notes. Unknown provenance stays unknown.

## Verification and troubleshooting

```bash
bash scripts/verify_local.sh
```

This owner-run gate uses locked project dependencies and blocks unmocked provider requests in tests. See the recorded acceptance status before relying on a result. [Completion state](COMPLETION_STATE.md)

For an origin or host error, open the configured loopback URL and check `APP_BASE_URL`. For offline review, make sure the requested file is under the active `APP_DATA_DIR`. For an interrupted run, read its saved error and use Resume after addressing the cause.

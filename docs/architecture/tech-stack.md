# Technology stack

## Runtime and storage

- Python 3.12 or newer, managed by `uv`.
- FastAPI and Uvicorn for one local process.
- Jinja2, MarkupSafe, Markdown, and vendored HTMX for server-rendered views.
- OpenAI-compatible chat completions via `AsyncOpenAI` when a provider is configured, plus read-only OpenRouter model/price catalog fetches via `httpx`.
- Pydantic for configuration, HTTP input, persisted evidence, and report contracts.
- Local JSON for runs and manifests. Writes use temporary files and atomic replacement. Run creation prefers a hard-link commit and has an exclusive-name fallback.
- HTML reports use browser printing and standalone HTML download. `python-pptx` generates PowerPoint briefings.

## Dependencies and verification

`pyproject.toml` declares dependencies. `uv.lock` records the resolved environment. Use `uv sync --locked` and `uv run --locked` for routine work. Use `uv lock` when deliberately changing dependencies.

The local gate and CI run pinned Ruff, focused core typing (including `lib/openrouter_catalog.py`), pytest with mocked providers, Node interaction tests (`tests/workbench.test.cjs`), documentation checks, and Git whitespace checks. Runtime checks use the committed dependency lock. [Contributor verification](../../CONTRIBUTING.md#local-verification)

## Data and configuration

| Source | Role |
| --- | --- |
| `paradoxes.json` and `scenario_packs.json` | Scenario definitions, authored annotations, and curated packs |
| OpenRouter catalog | Model identifiers and listed token rates for autocomplete |
| `report_overrides.json` | Authored limitations consumed by the current renderer |
| `report_themes.json` | Historical report guidance (not loaded by current code) |
| `results/` and `experiments/` | Workspace data under `APP_DATA_DIR` or the checkout |
| `.env` | Local configuration and optional provider credentials |

Browser review and planning support `OFFLINE_REVIEW=1`. Live provider calls use the configured API key and base URL. The [operating handbook](../../HANDBOOK.md#configuration) lists the settings.

## Visual tokens

The local workbench (`static/css/style.css`) uses a light classroom palette, while standalone HTML/PDF reports and brand exports retain the Candlelight palette (`#121212`, `#EBD2BE`, `#A6ACCD`, `#98C379`, and `#E06C75`).

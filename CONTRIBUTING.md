# Contributing

Keep changes focused, typed, and synchronized with the owning documentation. Follow [AGENTS.md](AGENTS.md) for repository constraints and owner-controlled actions.

## Supported scope

- FastAPI and Python 3.12 or newer
- Server-rendered Jinja2 and vendored HTMX
- Local JSON storage and one application process
- Scenario execution over two to four authored options

## Documentation ownership

| Change | Update |
| --- | --- |
| Setup or project overview | [README](README.md) |
| Route, control, configuration, or recovery behavior | [Operating handbook](HANDBOOK.md) |
| Run, experiment, measurement, or adapter contracts | [Architecture boundaries](docs/architecture/boundaries.md), [state ownership](docs/architecture/state.md) |
| Scenario fields, catalog, or rubric interpretation | [Scenario reference](paradoxes.md), [content codebook](docs/content-codebook.md) |
| Current evidence, verified scope, or next priorities | [Completion state](COMPLETION_STATE.md), [roadmap](ROADMAP.md) |

Mark superseded material as historical and preserve decisions that still explain current behavior. A prior passing result belongs with its date and revision.

## Local verification

Use the relevant existing fixtures to cover the changed boundary. Regression cases should create temporary data and mock provider calls. Add focused coverage when a change repairs a failure the existing suite misses.

For a targeted owner check, run `uv run --locked pytest -q` with the relevant test files. The full owner gate runs lint, provider and core typing, pytest, Node interaction checks, documentation claims, and whitespace checks.

```bash
bash scripts/verify_local.sh
```

Keep model credentials and research files out of fixtures and commits. Use the isolated demo to inspect changes to history, reports, and exports without live provider calls.

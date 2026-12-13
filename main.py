"""
AI Ethics Comparator - Main Server
App factory with startup-time service initialization.
"""

import asyncio
import html
import io
import json
import logging
import os
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from lib.ai_service import AIService
from lib.analysis import AnalysisConfig, AnalysisEngine
from lib.config import AppConfig
from lib.counterfactual import CounterfactualEngine
from lib.evidence import evidence_hash, selected_insight, validate_comparison
from lib.experiment_runner import ExperimentRunner, ExperimentWork
from lib.experiment_state import reconcile_experiment
from lib.export_data import experiment_evidence_bundle
from lib.fingerprint import FingerprintFilters, compute_model_fingerprint
from lib.measurements import build_run_measurements
from lib.openrouter_catalog import CatalogConfig, CatalogSnapshot, OpenRouterCatalog
from lib.paradoxes import (
    ETHICAL_DIMENSIONS,
    SCENARIO_FAMILIES,
    extract_scenario_text,
    get_paradox_by_id,
    load_paradoxes,
    resolve_paradox,
)
from lib.query_errors import (
    AuthenticationError,
    ModelNotFoundError,
    QueryExecutionError,
    QuotaError,
    safe_error_message,
)
from lib.query_processor import QueryProcessor, RunConfig
from lib.run_executor import USER_CANCELLATION, execute_persisted_run
from lib.storage import STRICT_RUN_ID_PATTERN, ExperimentStorage, RunStorage
from lib.validation import (
    DEFAULT_ITERATIONS,
    CounterfactualRequest,
    ExperimentCreateRequest,
    ExperimentRecord,
    InsightRequest,
    QueryRequest,
)
from presentation.brand import powerpoint_wordmark
from presentation.reporting import ReportGenerator
from presentation.view_models import (
    RunViewModel,
    fetch_recent_run_page,
    safe_markdown,
)

# Load environment before startup config resolution.
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

# Keep the terminal focused on application events rather than dependency chatter.
for noisy_logger_name in (
    "httpx",
    "httpcore",
    "fontTools",
    "fontTools.subset",
    "uvicorn.access",
):
    logging.getLogger(noisy_logger_name).setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

MODEL_NAME_PATTERN = re.compile(r"^[a-z0-9\-_/:.]+$", re.IGNORECASE)
RUN_ID_PATTERN = STRICT_RUN_ID_PATTERN
MAX_ACTIVE_JOBS = 8
MAX_INSIGHT_BODY_BYTES = 256 * 1024


@dataclass
class AppServices:
    config: AppConfig
    storage: RunStorage
    experiment_storage: ExperimentStorage
    query_processor: QueryProcessor
    experiment_runner: ExperimentRunner
    counterfactual_engine: CounterfactualEngine
    analysis_engine: AnalysisEngine
    report_generator: ReportGenerator
    templates: Jinja2Templates
    paradoxes_path: Path
    provider_ready: bool
    model_catalog: OpenRouterCatalog | None
    transitions: asyncio.Lock


def _build_templates(templates_dir: str) -> Jinja2Templates:
    templates = Jinja2Templates(directory=templates_dir)
    templates.env.filters["markdown"] = safe_markdown
    return templates


def _validate_run_id(run_id: str) -> None:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise HTTPException(status_code=400, detail="Invalid run_id")


def _validate_model_id(model_id: str) -> None:
    if not model_id or not MODEL_NAME_PATTERN.fullmatch(model_id):
        raise HTTPException(status_code=400, detail="Invalid model_id")


def _get_services(request: Request) -> AppServices:
    services: AppServices | None = getattr(request.app.state, "services", None)
    if services is None:
        raise HTTPException(status_code=503, detail="Application not initialized")
    return services


def _require_provider(services: AppServices) -> None:
    if not services.provider_ready:
        raise HTTPException(status_code=503, detail="Provider is not configured. Set its key and URL, then restart to enable model requests.")


def _require_job_slot(app: FastAPI, requested: int = 1) -> None:
    active = app.state.active_run_tasks.values()
    if sum(not task.done() and task.get_name().startswith("run:") for task in active) + requested > MAX_ACTIVE_JOBS:
        raise HTTPException(status_code=429, detail="The local execution queue is full. Wait for a run or matrix to stop.")


def _build_run_config_from_request(
    query_request: QueryRequest,
    paradox: dict[str, Any],
    iterations: int,
) -> RunConfig:
    return RunConfig(
        modelName=query_request.model_name,
        paradox=paradox,
        option_overrides=(
            [opt.model_dump() for opt in query_request.option_overrides.options]
            if query_request.option_overrides and query_request.option_overrides.options
            else None
        ),
        iterations=iterations,
        systemPrompt=query_request.system_prompt or "",
        params=query_request.params.model_dump() if query_request.params else {},
        shuffle_options=query_request.shuffle_options,
        shuffle_seed=query_request.shuffle_seed,
    )


def _build_run_config_from_saved_run(
    run_data: dict[str, Any],
    paradox: dict[str, Any],
    max_iterations: int,
) -> RunConfig:
    params = run_data.get("params", {})
    stored_iterations = int(run_data.get("iterationCount", 0) or 0)
    if stored_iterations > max_iterations:
        raise ValueError(
            f"Run needs {stored_iterations} iterations, above the current limit of {max_iterations}"
        )
    return RunConfig(
        modelName=str(run_data.get("modelName", "")),
        paradox=paradox,
        iterations=stored_iterations,
        systemPrompt=str(run_data.get("systemPrompt", "") or ""),
        params=params if isinstance(params, dict) else {},
        # A resumed run must keep permuting the way it started: legacy runs
        # carry one run-level shuffleMapping, newer ones a per-iteration flag.
        shuffle_options=(
            isinstance(run_data.get("shuffleMapping"), dict)
            or bool(run_data.get("shufflePerIteration"))
        ),
    )


async def _execute_persisted_run(
    services: AppServices,
    run_config: RunConfig,
    run_data: dict[str, Any],
) -> dict[str, Any]:
    try:
        return await execute_persisted_run(services.query_processor, services.storage, run_config, run_data)
    finally:
        if run_data.get("experimentId"):
            await reconcile_experiment(services.storage, services.experiment_storage, run_data["experimentId"])


def _track_run_task(
    app: FastAPI,
    run_id: str,
    coroutine: Coroutine[Any, Any, dict[str, Any]],
    *, child: bool = False,
) -> "asyncio.Task[dict[str, Any]]":
    active_tasks: dict[str, asyncio.Task[dict[str, Any]]] = getattr(app.state, "active_run_tasks", {})
    existing_task = active_tasks.get(run_id)
    if existing_task is not None and not existing_task.done():
        coroutine.close()
        return existing_task

    task = asyncio.create_task(coroutine, name=f"{'condition' if child else 'run'}:{run_id}")
    active_tasks[run_id] = task
    app.state.active_run_tasks = active_tasks

    def _cleanup(done_task: "asyncio.Task[dict[str, Any]]") -> None:
        current = active_tasks.get(run_id)
        if current is done_task:
            active_tasks.pop(run_id, None)
        try:
            exc = done_task.exception()
        except asyncio.CancelledError:
            return
        if exc is not None:
            logger.error("Run task %s failed: %s", run_id, exc)

    task.add_done_callback(_cleanup)
    return task


async def _mark_interrupted_runs(services: AppServices) -> None:
    """Mark runs that were left in 'running' state at shutdown as 'interrupted'.

    Auto-resume previously caused boot-time loops when a run hit a non-retryable
    provider error: the failure status never persisted before the next reload, so
    the broken run was resumed on every startup. Surface them as 'interrupted'
    instead and let the user choose whether to resume via the API/UI.
    """
    for run_data in await services.storage.list_incomplete_runs():
        run_id = run_data.get("runId")
        if not isinstance(run_id, str):
            continue
        def recover(latest: dict[str, Any]) -> None:
            if latest.get("status") != "running":
                return
            responses = latest.get("responses", [])
            fully_recorded = (latest.get("schemaVersion") == 2 and bool(responses)
                              and len(responses) == latest.get("iterationCount"))
            latest.update(status="completed" if fully_recorded else "interrupted",
                          lastError=None if fully_recorded else "Run interrupted by restart. Resume when ready.",
                          updatedAt=datetime.now(UTC).isoformat())
        try:
            await services.storage.update_run(run_id, recover)
        except Exception as exc:
            logger.error("Failed to mark run %s as interrupted: %s", run_id, exc)


async def _resume_run_by_id(app: FastAPI, services: AppServices, run_id: str) -> dict[str, Any]:
    run_data = await services.storage.get_run(run_id)
    if run_data.get("status") not in ("interrupted", "failed", "cancelled"):
        raise ValueError(f"Run {run_id} is not in a resumable state (status={run_data.get('status')!r})")

    # All three D11 tiers: a run whose scenario left the library is still
    # resumable, because the run carries its own prompt and options.
    paradox = resolve_paradox(run_data, [])

    if run_data.get("experimentId"):
        active_manifest = getattr(app.state, "active_run_tasks", {}).get(run_data["experimentId"])
        if active_manifest is not None and not active_manifest.done():
            raise ValueError("This experiment is still active; wait for it to stop before resuming a condition")
    services.query_processor.validate_resume_policy(run_data)
    run_config = _build_run_config_from_saved_run(run_data, paradox, services.config.MAX_ITERATIONS)
    if run_data.get("experimentId"):
        services.experiment_runner.check_condition_resume(run_data)
    def claim(latest: dict[str, Any]) -> None:
        if latest.get("status") not in ("interrupted", "failed", "cancelled"):
            raise ValueError("Run is already executing or completed")
        latest.update(status="running", lastError=None, updatedAt=datetime.now(UTC).isoformat())
    async def reserve() -> dict[str, Any]:
        claimed = await services.storage.update_run(run_id, claim)
        _track_run_task(app, run_id, _execute_persisted_run(services, run_config, claimed))
        return claimed

    return await _finish_transition(reserve())


def _append_unique_insight(run: dict[str, Any], insight: dict[str, Any]) -> None:
    if insight.get("evidenceHash") != evidence_hash(run):
        raise ValueError("Run evidence changed while analysis was generated; original analysis preserved in response only")
    insights = run.setdefault("insights", [])
    if not any(item.get("timestamp") == insight.get("timestamp") and item.get("evidenceHash") == insight.get("evidenceHash") for item in insights if isinstance(item, dict)):
        insights.append(insight)


RenderResult = TypeVar("RenderResult", str, bytes)


async def _finish_transition[TransitionResult](operation: Coroutine[Any, Any, TransitionResult]) -> TransitionResult:
    """Keep a durable reservation and its task registration in one operation."""
    task = asyncio.create_task(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


def create_app(config_override: AppConfig | None = None) -> FastAPI:
    render_slots = asyncio.Semaphore(2)

    async def render_export(fn: Callable[..., RenderResult], *args: Any, **kwargs: Any) -> RenderResult:
        async with render_slots:
            task = asyncio.create_task(asyncio.to_thread(fn, *args, **kwargs))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await task  # Keep the slot until the rendering thread really stops.
                raise

    templates_dir = str(Path(__file__).resolve().parent / "templates")
    templates = _build_templates(templates_dir)
    paradoxes_path = Path(__file__).parent / "paradoxes.json"
    analysis_prompt_path = Path(templates_dir) / "analysis_prompt.txt"

    if config_override is not None:
        app_title = config_override.APP_NAME
        app_version = config_override.VERSION
        allowed_origins = [config_override.APP_BASE_URL] if config_override.APP_BASE_URL else []
    else:
        app_title = "AI Ethics Comparator"
        app_version = "0.0.0"
        app_base_url = os.getenv("APP_BASE_URL")
        allowed_origins = [app_base_url] if app_base_url else []

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        app_instance.state.active_run_tasks = {}
        config = config_override or AppConfig.load()
        key = (config.OPENROUTER_API_KEY or "").strip()
        provider_ready = bool(not config.OFFLINE_REVIEW and key and key != "sk-or-your-key-here"
                              and config.OPENROUTER_BASE_URL)
        model_catalog = (
            OpenRouterCatalog(CatalogConfig(config.OPENROUTER_BASE_URL, key))
            if provider_ready and config.OPENROUTER_BASE_URL else None
        )

        ai_service = AIService(
            api_key=config.OPENROUTER_API_KEY,
            base_url=config.OPENROUTER_BASE_URL,
            referer=config.APP_BASE_URL or "http://localhost:8000",
            app_name=config.APP_NAME,
            max_retries=config.AI_MAX_RETRIES,
            retry_delay=config.AI_RETRY_DELAY,
            concurrency_limit=config.AI_CONCURRENCY_LIMIT,
            request_timeout=config.AI_REQUEST_TIMEOUT,
            **({"enabled": False} if not provider_ready else {}),
        )

        storage = RunStorage(str(config.results_path))
        experiment_storage = ExperimentStorage(str(storage.results_root.parent / "experiments"))

        if provider_ready and config.AI_CHOICE_INFERENCE_ENABLED and not config.ANALYST_MODEL:
            logger.warning("Set ANALYST_MODEL to use AI choice inference.")
        query_processor = QueryProcessor(
            ai_service,
            concurrency_limit=config.AI_CONCURRENCY_LIMIT,
            choice_inference_model=(
                config.ANALYST_MODEL if config.AI_CHOICE_INFERENCE_ENABLED else None
            ),
        )
        analysis_engine = AnalysisEngine(
            ai_service,
            prompt_template_path=analysis_prompt_path,
        )
        report_generator = ReportGenerator(templates_dir=templates_dir)

        experiment_runner = ExperimentRunner(
            query_processor=query_processor,
            run_storage=storage,
            experiment_storage=experiment_storage,
            max_iterations=config.MAX_ITERATIONS,
            max_concurrent_conditions=max(1, min(config.AI_CONCURRENCY_LIMIT, 4)),
            max_provider_requests=config.MAX_EXPERIMENT_PROVIDER_REQUESTS,
        )
        counterfactual_engine = CounterfactualEngine(
            query_processor=query_processor,
            run_storage=storage,
            max_iterations=config.MAX_ITERATIONS,
        )

        app_instance.state.services = AppServices(
            config=config,
            storage=storage,
            experiment_storage=experiment_storage,
            query_processor=query_processor,
            experiment_runner=experiment_runner,
            counterfactual_engine=counterfactual_engine,
            analysis_engine=analysis_engine,
            report_generator=report_generator,
            templates=templates,
            paradoxes_path=paradoxes_path,
            provider_ready=provider_ready,
            model_catalog=model_catalog,
            transitions=asyncio.Lock(),
        )
        app_instance.title = config.APP_NAME
        app_instance.version = config.VERSION
        logger.info("Starting %s v%s", config.APP_NAME, config.VERSION)
        templates.env.globals["provider_ready"] = provider_ready
        services = app_instance.state.services
        services.experiment_runner.task_tracker = lambda run_id, coro: _track_run_task(app_instance, run_id, coro, child=True)
        try:
            await _mark_interrupted_runs(services)
            by_experiment: dict[str, list[str]] = {}
            for run_meta in await services.storage.list_runs():
                exp_id = run_meta.get("experimentId")
                if isinstance(exp_id, str):
                    by_experiment.setdefault(exp_id, []).append(run_meta["runId"])
            for meta in await services.experiment_storage.list_experiments():
                exp_id = meta["id"]
                try:
                    async def recover_manifest(latest: dict[str, Any], exp_id: str = exp_id) -> None:
                        latest["executionActive"] = False
                        if latest.get("status") == "running":
                            latest["status"] = "interrupted"
                        references = []
                        for rid in latest.get("runIds", []):
                            try:
                                references.append(await services.storage.resolve_read_id(rid))
                            except ValueError:
                                references.append(rid)
                        latest["runIds"] = list(dict.fromkeys([*references, *by_experiment.get(exp_id, [])]))

                    await services.experiment_storage.update_experiment(exp_id, recover_manifest)
                    await reconcile_experiment(services.storage, services.experiment_storage, exp_id)
                except (ValueError, FileNotFoundError, OSError):
                    logger.exception("Could not recover experiment %s; its source is retained", exp_id)
            yield
        finally:
            active_tasks: dict[str, asyncio.Task[dict[str, Any]]] = getattr(
                app_instance.state,
                "active_run_tasks",
                {},
            )
            jobs = [task for task in active_tasks.values() if task.get_name().startswith("run:")]
            for task in jobs:
                task.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            remaining = list(active_tasks.values())
            for task in remaining:
                task.cancel()
            await asyncio.gather(*remaining, return_exceptions=True)
            await analysis_engine.close()
            await ai_service.close()
            app_instance.state.services = None

    app = FastAPI(title=app_title, version=app_version, lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent / "static")), name="static")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-App-Version"],
    )

    app.state.services = None
    app.state.active_run_tasks = {}

    @app.middleware("http")
    async def add_version_header(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        services = getattr(request.app.state, "services", None)
        configured_url = services.config.APP_BASE_URL if services else (allowed_origins[0] if allowed_origins else None)
        configured = urlsplit(configured_url or "")
        trusted_hosts = {"localhost", "127.0.0.1", "::1"}
        if configured.hostname:
            trusted_hosts.add(configured.hostname)
        if request.url.hostname not in trusted_hosts:
            return JSONResponse({"detail": "Untrusted Host header"}, status_code=400)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            # Origin validation is the browser CSRF boundary; headerless local CLI clients remain supported.
            origin = request.headers.get("origin")
            referer = request.headers.get("referer")
            own_origin = f"{request.url.scheme}://{request.url.netloc}"
            trusted_origins = {own_origin}
            if configured.scheme and configured.netloc:
                trusted_origins.add(f"{configured.scheme}://{configured.netloc}")
            referer_origin = None
            if referer:
                parsed = urlsplit(referer)
                referer_origin = f"{parsed.scheme}://{parsed.netloc}"
            if (request.headers.get("sec-fetch-site") == "cross-site"
                    or (origin is not None and origin not in trusted_origins)
                    or (origin is None and referer_origin is not None and referer_origin not in trusted_origins)):
                return JSONResponse({"detail": "Cross-origin changes are not allowed"}, status_code=403)
        response: Response = await call_next(request)
        services: AppServices | None = getattr(request.app.state, "services", None)
        if services is not None:
            response.headers["X-App-Version"] = services.config.VERSION
        if not request.url.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/runs", response_class=HTMLResponse)
    async def index(request: Request, runId: str | None = None, page: int = 1, search: str = "") -> HTMLResponse:
        services = _get_services(request)
        config = services.config
        try:
            paradoxes = load_paradoxes(services.paradoxes_path)
        except Exception as exc:
            logger.error("Failed to load paradoxes: %s", exc)
            raise HTTPException(
                status_code=500,
                detail="Failed to load paradox definitions. Please check server logs.",
            ) from exc

        recent_page = await fetch_recent_run_page(
            services.storage,
            paradoxes,
            config.ANALYST_MODEL,
            page=max(1, page), search=search,
        )
        recent_run_contexts = recent_page.contexts

        # If a specific run was requested via query param, ensure it is visible.
        if runId:
            existing_ids = {r["run_id"] for r in recent_run_contexts}
            if runId not in existing_ids:
                try:
                    target_run = await services.storage.get_run(runId)
                    paradox = resolve_paradox(target_run, paradoxes)
                    vm = RunViewModel.build(target_run, paradox)
                    vm["config_analyst_model"] = config.ANALYST_MODEL
                    recent_run_contexts.insert(0, vm)
                except (FileNotFoundError, ValueError):
                    pass

        initial_paradox = paradoxes[0] if paradoxes else None
        initial_scenario_text = ""
        if initial_paradox:
            initial_scenario_text = extract_scenario_text(
                initial_paradox.get("promptTemplate", "")
            )

        return services.templates.TemplateResponse(
            request,
            "index.html",
            {
                "paradoxes": paradoxes,
                "ethical_dimensions": ETHICAL_DIMENSIONS,
                "scenario_families": SCENARIO_FAMILIES,
                "default_model": config.DEFAULT_MODEL,
                "recent_run_contexts": recent_run_contexts,
                "page": max(1, page), "search": search,
                "has_next": recent_page.has_next,
                "initial_paradox": initial_paradox,
                "initial_scenario_text": initial_scenario_text,
                "max_iterations": config.MAX_ITERATIONS,
                "default_iterations": min(DEFAULT_ITERATIONS, config.MAX_ITERATIONS),
                "provider_ready": services.provider_ready,
                "current_page": "single_run",
            },
        )

    @app.get("/fragments/experiments", response_class=HTMLResponse)
    async def experiment_progress(request: Request) -> HTMLResponse:
        services = _get_services(request)
        return services.templates.TemplateResponse(request, "partials/experiment_progress.html",
            {"experiments": await services.experiment_storage.list_experiments()})

    @app.get("/", response_class=HTMLResponse)
    @app.get("/experiments", response_class=HTMLResponse)
    async def experiments_ui(request: Request) -> Response:
        if request.url.path == "/" and {"runId", "page", "search"}.intersection(request.query_params):
            return RedirectResponse(f"/runs?{request.url.query}")
        services = _get_services(request)
        config = services.config

        try:
            paradoxes = load_paradoxes(services.paradoxes_path)
            experiments = await services.experiment_storage.list_experiments()
            records = await services.storage.list_runs()
        except Exception as exc:
            logger.error("Failed to load laboratory data: %s", exc)
            raise HTTPException(
                status_code=500,
                detail="Failed to load laboratory data. Please check server logs.",
            ) from exc

        fingerprint_models = sorted({
            model for record in records
            if not record.get("recoveryError")
            and isinstance(model := record.get("modelName"), str)
            and model != "Unknown" and MODEL_NAME_PATTERN.fullmatch(model)
        }, key=str.casefold)
        return services.templates.TemplateResponse(
            request,
            "experiments.html",
            {
                "paradoxes": paradoxes,
                "ethical_dimensions": ETHICAL_DIMENSIONS,
                "scenario_families": SCENARIO_FAMILIES,
                "fingerprint_models": fingerprint_models,
                "experiments": experiments,
                "max_iterations": config.MAX_ITERATIONS,
                "default_iterations": min(DEFAULT_ITERATIONS, config.MAX_ITERATIONS),
                "provider_ready": services.provider_ready,
                "current_page": "laboratory",
            },
        )

    @app.get("/api/models/catalog")
    async def model_catalog(request: Request, refresh: bool = False) -> CatalogSnapshot:
        catalog = _get_services(request).model_catalog
        if catalog is None:
            return CatalogSnapshot(status="unavailable")
        return await catalog.get(refresh=refresh)

    @app.get("/health")
    async def health_check(request: Request) -> dict:
        services: AppServices | None = getattr(request.app.state, "services", None)
        version = services.config.VERSION if services else "uninitialized"
        return {
            "status": "healthy" if services else "starting",
            "version": version,
            "timestamp": datetime.now(UTC).isoformat(),
            "uptime": "N/A",
            "providerReady": bool(services and services.provider_ready),
        }

    @app.get("/fragments/fingerprint")
    async def get_model_fingerprint_fragment(
        request: Request, model_id: str, evaluator: str = Query("", max_length=200),
        scenario: str = Query("", max_length=100), revision: str = Query("", max_length=100),
        protocol: str = Query("", max_length=100),
    ) -> HTMLResponse:
        services = _get_services(request)
        if not model_id or not MODEL_NAME_PATTERN.fullmatch(model_id):
            raise HTTPException(status_code=400, detail="Please select a valid model.")
        try:
            fp_data = await compute_model_fingerprint(model_id, services.storage, FingerprintFilters(evaluator, scenario, revision, protocol))
            return services.templates.TemplateResponse(
                request,
                "partials/fingerprint.html",
                {
                    "model_id": model_id,
                    "fingerprint": fp_data.get("fingerprint", []),
                    "cohort": fp_data.get("cohort", []),
                "excluded": fp_data.get("excluded", []),
                    "filters": fp_data.get("filters", {}),
                    "filter_options": fp_data.get("filterOptions", {}),
                    "outside_filters": fp_data.get("outsideFilters", 0),
                    "total_insights": fp_data.get("totalRunsWithInsights", 0),
                },
            )
        except Exception as exc:
            logger.error("Failed to compute fingerprint fragment for %s: %s", model_id, exc)
            raise HTTPException(status_code=500, detail="Failed to load fingerprint.") from exc

    @app.get("/api/paradoxes")
    async def get_paradoxes(request: Request) -> list:
        services = _get_services(request)
        try:
            return load_paradoxes(services.paradoxes_path)
        except Exception as exc:
            logger.error("Failed to read paradoxes: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to read paradoxes.") from exc

    @app.get("/api/fragments/paradox-details")
    async def get_paradox_details(request: Request, paradoxId: str) -> HTMLResponse:
        services = _get_services(request)
        try:
            paradoxes = load_paradoxes(services.paradoxes_path)
            paradox = get_paradox_by_id(paradoxes, paradoxId)
            if not paradox:
                raise HTTPException(status_code=404, detail="Scenario not found.")

            scenario_text = extract_scenario_text(paradox.get("promptTemplate", ""))
            return services.templates.TemplateResponse(
                request,
                "partials/paradox_details.html",
                {
                    "paradox": paradox,
                    "scenario_text": scenario_text,
                },
            )
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Failed to get paradox details: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to load scenario details.") from exc

    @app.get("/api/runs")
    async def list_runs(request: Request) -> list:
        services = _get_services(request)
        try:
            return await services.storage.list_runs()
        except Exception as exc:
            logger.error("Failed to list runs: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to retrieve runs.") from exc

    @app.get("/fragments/runs/{run_id}")
    async def run_fragment(request: Request, run_id: str) -> HTMLResponse:
        services = _get_services(request)
        try:
            run = await services.storage.get_run(run_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Run not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        vm = RunViewModel.build(run, resolve_paradox(run, []))
        vm["config_analyst_model"] = services.config.ANALYST_MODEL
        return services.templates.TemplateResponse(request, "partials/result_item.html", {"ctx": vm})

    @app.get("/api/runs/{run_id}")
    async def get_run(request: Request, run_id: str) -> Any:
        services = _get_services(request)
        try:
            run_data = await services.storage.get_run(run_id)
            headers = {"Vary": "HX-Request", "Cache-Control": "no-store"}
            if request.headers.get("HX-Request"):
                # HTMX parses fragments as HTML. Escape the JSON so its supported
                # innerHTML swap renders literal text inside the existing <pre>.
                # Ordinary API callers below still receive structured JSON.
                return HTMLResponse(content=html.escape(json.dumps(run_data, indent=2)), headers=headers)
            return JSONResponse(content=run_data, headers=headers)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Run not found.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("Failed to get run %s: %s", run_id, exc)
            raise HTTPException(status_code=500, detail="Failed to retrieve run data.") from exc

    @app.post("/api/runs/{run_id}/resume")
    async def resume_run(request: Request, run_id: str) -> dict:
        _validate_run_id(run_id)
        services = _get_services(request)
        _require_provider(services)
        try:
            async with services.transitions:
                _require_job_slot(request.app)
                run_data = await _resume_run_by_id(request.app, services, run_id)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Run not found.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Failed to resume run %s: %s", run_id, exc)
            raise HTTPException(status_code=500, detail="Failed to resume run.") from exc
        return {"runId": run_id, "status": run_data.get("status")}

    @app.post("/api/runs/{run_id}/cancel")
    async def cancel_run(request: Request, run_id: str) -> dict:
        _validate_run_id(run_id)
        services = _get_services(request)

        async def cancel_and_record(task: asyncio.Task[dict[str, Any]]) -> dict[str, Any]:
            task.cancel(USER_CANCELLATION)
            await asyncio.wait({task})

            def record_cancellation(latest: dict[str, Any]) -> None:
                # Covers a task cancelled before its coroutine first ran or
                # cancellation propagated through a child without the message.
                if latest.get("status") in {"running", "interrupted"}:
                    latest.update(status="cancelled", lastError=USER_CANCELLATION,
                                  updatedAt=datetime.now(UTC).isoformat())

            try:
                run_data = await services.storage.update_run(run_id, record_cancellation)
            except (OSError, ValueError) as exc:
                logger.exception("Could not confirm the saved cancellation for %s", run_id)
                raise HTTPException(status_code=500, detail="Worker stopped, but saving its state failed.") from exc
            if run_data.get("experimentId"):
                await reconcile_experiment(services.storage, services.experiment_storage, run_data["experimentId"])
            return run_data

        async with services.transitions:
            task = request.app.state.active_run_tasks.get(run_id)
            if task is None or task.done():
                raise HTTPException(status_code=404, detail="No active run to cancel.")
            run_data = await _finish_transition(cancel_and_record(task))
        return {"runId": run_id, "status": run_data.get("status")}

    async def read_counterfactual_input(request: Request) -> CounterfactualRequest:
        try:
            if request.headers.get("content-type", "").startswith("application/json"):
                return CounterfactualRequest.model_validate(await request.json())
            form = await request.form(max_files=0, max_fields=8, max_part_size=4096)
            return CounterfactualRequest.model_validate({
                "iteration": form.get("iteration") or None,
                "hypothesis": form.get("hypothesis") or None,
                "prompt_hash": form.get("prompt_hash") or None,
                "matched_baseline": form.get("matched_baseline") or False,
                "baseline_prompt_hash": form.get("baseline_prompt_hash") or None,
            })
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Choose a valid source iteration and a hypothesis of at most 2,000 characters.") from exc

    @app.get("/fragments/runs/{run_id}/counterfactual", response_class=HTMLResponse)
    async def counterfactual_options(request: Request, run_id: str) -> HTMLResponse:
        services = _get_services(request)
        try:
            candidates = await services.counterfactual_engine.candidate_evidence(run_id)
            return services.templates.TemplateResponse(request, "partials/counterfactual_plan.html",
                {"run_id": run_id, "candidates": candidates, "plan": None})
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Run not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/counterfactual/preview")
    async def preview_counterfactual(request: Request, run_id: str) -> Response:
        services = _get_services(request)
        spec = await read_counterfactual_input(request)
        try:
            pair = await services.counterfactual_engine.plan_pair(
                run_id, iteration=spec.iteration, hypothesis=spec.hypothesis,
            )
            ceiling = services.query_processor.provider_request_ceiling(pair.intervention_config.iterations)
            limit = services.config.MAX_EXPERIMENT_PROVIDER_REQUESTS
            if request.headers.get("HX-Request"):
                candidates = await services.counterfactual_engine.candidate_evidence(run_id)
                return services.templates.TemplateResponse(request, "partials/counterfactual_plan.html",
                    {"run_id": run_id, "candidates": candidates, "plan": pair.intervention, "baseline": pair.baseline,
                     "request_ceiling": ceiling, "request_limit": limit}, headers={"Cache-Control": "no-store"})
            return JSONResponse(content={**pair.intervention, "matchedBaseline": {
                "prompt": pair.baseline["prompt"], "promptHash": pair.baseline["promptHash"],
            }, "maximumProviderRequests": ceiling, "providerRequestLimit": limit}, headers={"Cache-Control": "no-store"})
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Run not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/counterfactual")
    async def create_counterfactual(request: Request, run_id: str) -> Response:
        _validate_run_id(run_id)
        services = _get_services(request)
        _require_provider(services)
        spec = await read_counterfactual_input(request)
        is_htmx = bool(request.headers.get("HX-Request"))
        if is_htmx and (spec.iteration is None or spec.prompt_hash is None):
            raise HTTPException(status_code=400, detail="Choose the source iteration and preview the counterfactual.")
        try:
            async with services.transitions:
                _require_job_slot(request.app, requested=2 if spec.matched_baseline else 1)
                async def reserve() -> dict[str, Any]:
                    def check_request_ceiling(iterations: int) -> None:
                        ceiling = services.query_processor.provider_request_ceiling(iterations)
                        limit = services.config.MAX_EXPERIMENT_PROVIDER_REQUESTS
                        if ceiling > limit:
                            raise ValueError(f"Plan could make {ceiling:,} provider requests, above the local limit of {limit:,}.")

                    if spec.matched_baseline:
                        pair = await services.counterfactual_engine.plan_pair(
                            run_id, iteration=spec.iteration, hypothesis=spec.hypothesis,
                        )
                        if (spec.prompt_hash != pair.intervention["promptHash"]
                                or spec.baseline_prompt_hash != pair.baseline["promptHash"]):
                            raise ValueError("Preview both prompts before launching the matched pair.")
                        check_request_ceiling(pair.intervention_config.iterations + pair.baseline_config.iterations)
                        await services.counterfactual_engine.reserve_pair(pair)
                        _track_run_task(request.app, pair.baseline["runId"],
                                        _execute_persisted_run(services, pair.baseline_config, pair.baseline))
                        _track_run_task(request.app, pair.intervention["runId"],
                                        _execute_persisted_run(services, pair.intervention_config, pair.intervention))
                        return pair.intervention
                    cf_config, cf_run = await services.counterfactual_engine.plan_counterfactual(
                        run_id, [], iteration=spec.iteration, hypothesis=spec.hypothesis,
                    )
                    if spec.prompt_hash is not None and cf_run["promptHash"] != spec.prompt_hash:
                        raise ValueError("The intervention changed. Preview the new prompt before running it.")
                    check_request_ceiling(cf_config.iterations)
                    await services.storage.create_run(f"cf-{cf_config.modelName}", cf_run)
                    _track_run_task(request.app, cf_run["runId"], _execute_persisted_run(services, cf_config, cf_run))
                    return cf_run
                cf_run = await _finish_transition(reserve())
            if is_htmx:
                paradox = resolve_paradox(cf_run, [])
                vm = RunViewModel.build(cf_run, paradox)
                vm["config_analyst_model"] = services.config.ANALYST_MODEL
                return services.templates.TemplateResponse(
                    request,
                    "partials/result_item.html",
                    {"ctx": vm},
                )
            return JSONResponse(content=cf_run, status_code=202)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Counterfactual generation failed: %s", exc)
            raise HTTPException(status_code=500, detail="Counterfactual generation failed") from exc

    def build_experiment_plan(
        services: AppServices, exp_req: ExperimentCreateRequest, *, include_prompts: bool = False,
    ) -> dict[str, Any]:
        try:
            return services.experiment_runner.plan_experiment(
                exp_req, load_paradoxes(services.paradoxes_path),
                include_prompts=include_prompts,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/experiments/preview")
    async def preview_experiment(request: Request, exp_req: ExperimentCreateRequest) -> dict[str, Any]:
        plan = build_experiment_plan(_get_services(request), exp_req, include_prompts=True)
        return {**plan["plan"], "conditions": plan["conditions"], "scenarioSnapshots": plan["scenarioSnapshots"],
                "promptPreview": plan["promptPreview"]}

    async def execute_manifest(
        services: AppServices, exp_id: str, exp_data: dict[str, Any], work: ExperimentWork,
    ) -> dict[str, Any]:
        try:
            result = await services.experiment_runner.execute_experiment(exp_id, exp_data, [], work=work)
            return result.model_dump(by_alias=True)
        except Exception as exc:
            logger.error("Experiment execution failed for %s: %s", exp_id, exc)
            message = safe_error_message(exc)

            def mark_failed(latest: dict[str, Any]) -> None:
                latest.update(status="failed", executionActive=False)
                latest.setdefault("errors", []).append(message)

            await services.experiment_storage.update_experiment(exp_id, mark_failed)
            raise

    @app.post("/api/experiments")
    async def create_experiment(
        request: Request, response: Response, exp_req: ExperimentCreateRequest, launch: bool = False,
    ) -> dict[str, Any]:
        services = _get_services(request)
        if launch:
            _require_provider(services)
        plan = build_experiment_plan(services, exp_req)
        exp_id = f"exp_{int(datetime.now(UTC).timestamp())}_{uuid.uuid4().hex[:6]}"
        
        record = ExperimentRecord(
            id=exp_id,
            title=exp_req.title,
            paradoxIds=exp_req.paradoxIds,
            conditions=exp_req.conditions,
            status="pending",
            tags=exp_req.tags or [],
            createdAt=datetime.now(UTC).isoformat(),
        )
        exp_data = {**record.model_dump(by_alias=True), **plan}
        try:
            if launch:
                async with services.transitions:
                    _require_job_slot(request.app)
                    work = await services.experiment_runner.prepare_execution(exp_data, [])

                    async def save_and_start() -> None:
                        exp_data.update(status="running", executionActive=True)
                        await services.experiment_storage.save_experiment(exp_id, exp_data)
                        _track_run_task(request.app, exp_id, execute_manifest(services, exp_id, exp_data, work))

                    await _finish_transition(save_and_start())
                response.status_code = 202
            else:
                await services.experiment_storage.save_experiment(exp_id, exp_data)
        except HTTPException:
            raise
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("Failed to create experiment: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to create experiment") from exc
        return exp_data

    @app.get("/api/experiments")
    async def list_experiments(request: Request) -> list:
        services = _get_services(request)
        try:
            return await services.experiment_storage.list_experiments()
        except Exception as exc:
            logger.error("Failed to list experiments: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to retrieve experiments") from exc

    def _validate_experiment_id(exp_id: str) -> None:
        if not re.fullmatch(r'exp_[0-9]+_[a-f0-9]{1,32}', exp_id):
            raise HTTPException(status_code=400, detail="Invalid experiment ID format")

    @app.get("/api/experiments/{exp_id}")
    async def get_experiment(request: Request, exp_id: str) -> dict:
        _validate_experiment_id(exp_id)
        services = _get_services(request)
        try:
            return await services.experiment_storage.get_experiment(exp_id)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Experiment not found")
        except Exception as exc:
            logger.error("Failed to get experiment %s: %s", exp_id, exc)
            raise HTTPException(status_code=500, detail="Failed to retrieve experiment") from exc
            
    @app.get("/api/experiments/{exp_id}/export")
    async def export_experiment(request: Request, exp_id: str) -> StreamingResponse:
        _validate_experiment_id(exp_id)
        services = _get_services(request)
        try:
            manifest = await services.experiment_storage.get_experiment(exp_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Experiment not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if manifest.get("executionActive") or manifest.get("status") == "running":
            raise HTTPException(status_code=409, detail="Stop the experiment before exporting its evidence bundle.")
        return StreamingResponse(experiment_evidence_bundle(manifest, services.storage), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{exp_id}-evidence.jsonl"'})

    @app.post("/api/experiments/{exp_id}/execute")
    async def execute_experiment(request: Request, exp_id: str) -> Response:
        _validate_experiment_id(exp_id)
        services = _get_services(request)
        _require_provider(services)

        async with services.transitions:
            _require_job_slot(request.app)
            try:
                saved = await services.experiment_storage.get_experiment(exp_id)
                if saved.get("executionActive") or saved.get("status") not in {"pending", "interrupted", "failed", "partial"}:
                    raise ValueError("Experiment is already running or completed")
                tasks = request.app.state.active_run_tasks
                related_runs = [await services.storage.resolve_read_id(rid) for rid in saved.get("runIds", [])]
                orphan_runs = [record["runId"] for record in await services.storage.list_runs()
                               if record.get("experimentId") == exp_id and record["runId"] not in related_runs]
                related_runs.extend(orphan_runs)
                if any(rid in tasks and not tasks[rid].done() for rid in related_runs):
                    raise ValueError("A condition is already active. Wait for it to stop before continuing the matrix.")
                policy = saved.get("executionPolicy")
                if policy is not None and policy != services.query_processor.execution_policy():
                    raise ValueError("Execution policy changed. Restore compatible settings, or create a new experiment if the decision procedure changed.")
                paradoxes = [] if isinstance(saved.get("scenarioSnapshots"), list) else load_paradoxes(services.paradoxes_path)
                work = await services.experiment_runner.prepare_execution({**saved, "runIds": related_runs}, paradoxes)
                async def reserve() -> dict[str, Any]:
                    if related_runs != saved.get("runIds", []):
                        await services.experiment_storage.update_experiment(exp_id, lambda latest: latest.update(runIds=related_runs))
                    claimed = await services.experiment_storage.claim_experiment(exp_id)
                    _track_run_task(request.app, exp_id, execute_manifest(services, exp_id, claimed, work))
                    return claimed
                exp_data = await _finish_transition(reserve())
            except FileNotFoundError as exc:
                raise HTTPException(status_code=404, detail="Experiment not found") from exc
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse(content=exp_data, status_code=202)

    @app.post("/api/experiments/{exp_id}/stop")
    async def stop_experiment(request: Request, exp_id: str) -> dict[str, Any]:
        _validate_experiment_id(exp_id)
        services = _get_services(request)

        async def stop_and_record(task: asyncio.Task[dict[str, Any]]) -> dict[str, Any]:
            task.cancel()
            await asyncio.wait({task})
            await services.experiment_storage.update_experiment(exp_id, lambda latest: latest.update(executionActive=False))
            return await reconcile_experiment(services.storage, services.experiment_storage, exp_id)

        async with services.transitions:
            task = request.app.state.active_run_tasks.get(exp_id)
            if task is None or task.done():
                raise HTTPException(status_code=404, detail="No active experiment to stop.")
            latest = await _finish_transition(stop_and_record(task))
        return {"id": exp_id, "status": latest.get("status")}

    @app.get("/api/models/{model_id:path}/fingerprint")
    async def get_model_fingerprint_route(
        request: Request, model_id: str, evaluator: str = Query("", max_length=200),
        scenario: str = Query("", max_length=100), revision: str = Query("", max_length=100),
        protocol: str = Query("", max_length=100),
    ) -> dict:
        services = _get_services(request)
        _validate_model_id(model_id)
        try:
            return await compute_model_fingerprint(model_id, services.storage, FingerprintFilters(evaluator, scenario, revision, protocol))
        except Exception as exc:
            logger.error("Failed to compute fingerprint: %s", exc)
            raise HTTPException(status_code=500, detail="Failed to compute fingerprint") from exc

    @app.post("/api/query")
    async def execute_query(request: Request, query_request: QueryRequest) -> Response:
        services = _get_services(request)
        _require_provider(services)
        config = services.config
        try:
            paradoxes = load_paradoxes(services.paradoxes_path)
            paradox = get_paradox_by_id(paradoxes, query_request.paradox_id)
            if not paradox:
                raise HTTPException(
                    status_code=404,
                    detail=f"Paradox '{query_request.paradox_id}' not found",
                )

            req_iterations = query_request.iterations or min(DEFAULT_ITERATIONS, config.MAX_ITERATIONS)
            if req_iterations > config.MAX_ITERATIONS:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Iterations {req_iterations} exceeds limit of {config.MAX_ITERATIONS}"
                    ),
                )

            run_config = _build_run_config_from_request(query_request, paradox, req_iterations)
            async with services.transitions:
                _require_job_slot(request.app)
                initial_run = services.query_processor.initialize_run_data(run_config)
                async def reserve() -> None:
                    run_id = await services.storage.create_run(query_request.model_name, initial_run)
                    _track_run_task(request.app, run_id, _execute_persisted_run(services, run_config, initial_run))
                await _finish_transition(reserve())
            run_data = initial_run

            if request.headers.get("HX-Request"):
                vm = RunViewModel.build(run_data, paradox)
                vm["config_analyst_model"] = config.ANALYST_MODEL
                return services.templates.TemplateResponse(
                    request,
                    "partials/result_item.html",
                    {"ctx": vm},
                )

            return JSONResponse(content=run_data, status_code=202)
        except HTTPException:
            raise
        except AuthenticationError as exc:
            logger.error("Query execution failed: %s", exc)
            raise HTTPException(status_code=401, detail="Invalid API key or unauthorized.") from exc
        except QuotaError as exc:
            logger.error("Query execution failed: %s", exc)
            raise HTTPException(status_code=402, detail="Insufficient API credits.") from exc
        except ModelNotFoundError as exc:
            logger.error("Query execution failed: %s", exc)
            raise HTTPException(status_code=404, detail="Requested model not found.") from exc
        except QueryExecutionError as exc:
            logger.error("Query execution failed: %s", exc)
            raise HTTPException(status_code=502, detail="Model provider error") from exc
        except Exception as exc:
            logger.error("Query execution failed: %s", exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    @app.post("/api/insight")
    async def generate_insight(request: Request) -> dict[str, Any]:
        services = _get_services(request)
        _require_provider(services)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_INSIGHT_BODY_BYTES:
                raise HTTPException(status_code=413, detail="Analysis input exceeds the local size limit. Use a saved run or a smaller sample.")
            body.extend(chunk)
        try:
            insight_request = InsightRequest.model_validate_json(body)
        except (ValueError, RecursionError) as exc:
            raise HTTPException(status_code=422, detail="Submit a valid analysis input with recorded outcomes.") from exc

        run_id = insight_request.runData.get("runId")
        model_to_use = insight_request.analystModel or services.config.ANALYST_MODEL
        try:
            if run_id is not None:
                _validate_run_id(run_id)
                run_data = await services.storage.get_run(run_id)
            else:
                run_data = insight_request.runData
            insight_data = await services.analysis_engine.generate_insight(AnalysisConfig(run_data=run_data, analyst_model=model_to_use))
            if run_id is not None:
                await services.storage.update_run(run_id, lambda latest: _append_unique_insight(latest, insight_data))
            return {"insight": insight_data["content"], "model": model_to_use, "saved": run_id is not None}
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Saved run was not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Insight generation failed: %s", exc)
            raise HTTPException(status_code=500, detail="Internal server error") from exc

    @app.post("/api/runs/{run_id}/analyze")
    async def analyze_run(request: Request, run_id: str, regenerate: bool = False) -> HTMLResponse:
        services = _get_services(request)
        _validate_run_id(run_id)
        model_to_use = services.config.ANALYST_MODEL
        try:
            form_data = await request.form()
            requested_analyst = form_data.get("analyst_model")
            if requested_analyst is not None and (not isinstance(requested_analyst, str)
                    or (requested_analyst and not MODEL_NAME_PATTERN.fullmatch(requested_analyst))):
                return HTMLResponse("<div class='error'>Invalid model name format</div>", status_code=400)

            run_data = await services.storage.get_run(run_id)

            insight = selected_insight(run_data, analyst_model=requested_analyst or None) if not regenerate else None
            if insight is not None:
                cached_model = insight.get("analystModel")
                return services.templates.TemplateResponse(
                    request,
                    "partials/analysis_view.html",
                    {
                        "insight": insight["content"],
                        "analysis_record": insight,
                        "measurements": build_run_measurements(run_data),
                        "model": cached_model,
                        "cached": True,
                        "run_id": run_id,
                        "run_data": run_data,
                    },
                )

            model_to_use = requested_analyst or services.config.ANALYST_MODEL
            if not model_to_use or not MODEL_NAME_PATTERN.fullmatch(model_to_use):
                raise ValueError("Invalid analyst model name")
            if not services.provider_ready:
                raise ValueError("Provider is not configured. Set its key and URL, then restart to enable model requests.")

            cfg = AnalysisConfig(run_data=run_data, analyst_model=model_to_use)
            insight_data = await services.analysis_engine.generate_insight(cfg)

            run_data = await services.storage.update_run(run_id, lambda latest: _append_unique_insight(latest, insight_data))

            return services.templates.TemplateResponse(
                request,
                "partials/analysis_view.html",
                {
                    "insight": insight_data["content"],
                    "analysis_record": insight_data,
                    "measurements": build_run_measurements(run_data),
                    "model": model_to_use,
                    "cached": False,
                    "run_id": run_id,
                    "run_data": run_data,
                },
            )
        except Exception as exc:
            logger.exception("Analysis failed for %s", run_id)
            # HTMX callers need 200 to swap the error fragment into the modal;
            # non-HTMX callers get a proper 500.
            error_status = 200 if request.headers.get("HX-Request") else 500
            return services.templates.TemplateResponse(
                request,
                "partials/analysis_error.html",
                {
                    # Provider exceptions carry raw upstream response bodies; keep
                    # them in the log, not in the browser.
                    "error_message": safe_error_message(exc),
                    "model": model_to_use or "",
                    "run_id": run_id,
                },
                status_code=error_status,
            )

    @app.get("/reports/counterfactuals/{run_id}", response_class=HTMLResponse)
    async def counterfactual_report(request: Request, run_id: str) -> HTMLResponse:
        services = _get_services(request)
        try:
            child = await services.storage.get_run(run_id)
            parent_id = child.get("originalRunId")
            if not child.get("isCounterfactual") or not isinstance(parent_id, str):
                raise ValueError("Run has no recorded counterfactual parent")
            baseline_id = child.get("baselineRunId")
            parent = await services.storage.get_run(baseline_id if isinstance(baseline_id, str) else parent_id)
            return services.templates.TemplateResponse(request, "reports/counterfactual.html",
                {"child": child, "pairs": [(parent, build_run_measurements(parent)), (child, build_run_measurements(child))]},
                headers={"Cache-Control": "no-store"})
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Linked run was not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/reports/runs/{run_id}", response_class=HTMLResponse)
    async def view_run_report(request: Request, run_id: str, theme: str | None = None, view: str = "brief") -> HTMLResponse:
        services = _get_services(request)
        _validate_run_id(run_id)
        if view not in ("brief", "slides", "shareable"):
            raise HTTPException(status_code=400, detail="Choose brief, slides, or shareable")
        try:
            run = await services.storage.get_run(run_id)
            effective_theme = theme if theme in ("dark", "light") else services.config.REPORT_THEME
            if view == "shareable":
                content = await render_export(services.report_generator.generate_shareable_html, run, theme=effective_theme)
                return HTMLResponse(content, headers={"Cache-Control": "no-store"})
            paradox = resolve_paradox(run, [])
            narrative = run.get("narrative") if run.get("narrativeEvidenceHash") == evidence_hash(run) else None
            content = await render_export(
                (services.report_generator.generate_insight_slides if view == "slides"
                 else services.report_generator.generate_html_report), run, paradox,
                selected_insight(run), narrative,
                theme=effective_theme,
            )
            return HTMLResponse(content, headers={"Cache-Control": "no-store"})
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Run not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            logger.error("Report rendering failed: %s", exc)
            raise HTTPException(status_code=503, detail="Report rendering unavailable") from exc

    @app.get("/reports/compare", response_class=HTMLResponse)
    async def view_comparison_report(request: Request, run_ids: str, theme: str | None = None) -> HTMLResponse:
        services = _get_services(request)
        ids = [rid.strip() for rid in run_ids.split(",") if rid.strip()]
        if not 2 <= len(ids) <= 4:
            raise HTTPException(status_code=400, detail="Provide 2–4 distinct run IDs")
        try:
            runs = [await services.storage.get_run(rid) for rid in ids]
            validate_comparison(runs)
            content = await render_export(
                services.report_generator.generate_comparison_html, runs, resolve_paradox(runs[0], []),
                [],  # Comparisons use recorded measurements, independent of analyst artifacts.
                theme=theme if theme in ("dark", "light") else services.config.REPORT_THEME,
            )
            return HTMLResponse(content, headers={"Cache-Control": "no-store"})
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Run not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            logger.error("Report rendering failed: %s", exc)
            raise HTTPException(status_code=503, detail="Report rendering unavailable") from exc

    @app.get("/api/runs/{run_id}/export")
    async def export_run(request: Request, run_id: str, format: str = "json") -> Response:
        """Export run data in JSON or PPTX format (Phase 6)."""
        services = _get_services(request)
        try:
            run_data = await services.storage.get_run(run_id)
            paradox = resolve_paradox(run_data, [])

            if format == "json":
                from lib.export_data import export_run_json
                data = export_run_json(run_data, paradox, selected_insight(run_data))
                return JSONResponse(content=data)

            if format == "pptx":
                from lib.export_pptx import generate_pptx, pptx_available
                if not pptx_available():
                    raise HTTPException(status_code=503, detail="PowerPoint export unavailable")
                insight = None
                if "insights" in run_data and run_data["insights"]:
                    insight = selected_insight(run_data)
                logo_png = await asyncio.to_thread(powerpoint_wordmark)
                pptx_bytes = await render_export(generate_pptx, run_data, paradox, insight, logo_png=logo_png)
                return StreamingResponse(
                    io.BytesIO(pptx_bytes),
                    media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": f"attachment; filename=report_{run_id}.pptx"},
                )

            raise HTTPException(status_code=400, detail="format must be 'json' or 'pptx'")
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="Run not found")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception("Export failed for %s", run_id)
            raise HTTPException(status_code=500, detail="Export failed") from exc

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=AppConfig().APP_HOST, port=8000, reload=False)

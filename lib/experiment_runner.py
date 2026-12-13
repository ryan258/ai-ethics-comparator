"""
Experiment Runner - Arsenal Module
Handles experiment execution, validation, and error boundary logic.
"""

import asyncio
import copy
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from lib.experiment_state import reconcile_experiment
from lib.experimental_identity import StimulusIdentity, ordering_seed
from lib.paradoxes import Paradox, get_paradox_by_id
from lib.query_errors import (
    AuthenticationError,
    ModelNotFoundError,
    QuotaError,
    safe_error_message,
)
from lib.query_processor import QueryProcessor, RunConfig
from lib.run_executor import execute_persisted_run
from lib.storage import ExperimentStorage, RunStorage
from lib.validation import (
    DEFAULT_ITERATIONS,
    ConditionConfig,
    ExperimentCreateRequest,
    ExperimentRecord,
)


def condition_to_run_config(
    condition: ConditionConfig,
    paradox: Paradox,
    max_allowed_iterations: int,
) -> RunConfig:
    """Convert a validated condition into an executable run configuration.

    Lives here rather than on ConditionConfig so `lib/validation.py` stays a
    pure shape-validation layer with no dependency on the query processor.
    """
    iters = (
        condition.iterations
        if condition.iterations is not None
        else min(DEFAULT_ITERATIONS, max_allowed_iterations)
    )
    if iters > max_allowed_iterations:
        raise ValueError(
            f"Requested iterations ({iters}) exceeds maximum allowed ({max_allowed_iterations})"
        )

    return RunConfig(
        modelName=condition.modelName,
        paradox=paradox,
        systemPrompt=condition.systemPrompt,
        params=condition.params.model_dump(),
        iterations=iters,
        shuffle_options=condition.shuffle_options,
        shuffle_seed=condition.shuffle_seed,
    )


@dataclass(frozen=True)
class ExperimentWork:
    jobs: list[tuple[dict[str, Any], str, RunConfig]]
    existing: dict[str, dict[str, Any]]
    recovered_snapshots: list[Paradox] | None


class ExperimentRunner:
    def __init__(
        self,
        query_processor: QueryProcessor,
        run_storage: RunStorage,
        experiment_storage: ExperimentStorage,
        max_iterations: int = 10,
        max_concurrent_conditions: int = 4,
        max_provider_requests: int | None = None,
    ) -> None:
        self.task_tracker: Callable[[str, Coroutine[Any, Any, dict[str, Any]]], asyncio.Task[dict[str, Any]]] | None = None
        self.query_processor = query_processor
        self.run_storage = run_storage
        self.experiment_storage = experiment_storage
        self.max_iterations = max_iterations
        self.max_concurrent_conditions = max(1, max_concurrent_conditions)
        self.max_provider_requests = max_provider_requests

    def _request_ceiling(self, primary: int) -> int:
        ceiling = self.query_processor.provider_request_ceiling(primary)
        if self.max_provider_requests is not None and ceiling > self.max_provider_requests:
            raise ValueError(
                f"Plan could make {ceiling:,} provider requests, above the local limit of "
                f"{self.max_provider_requests:,}. Reduce the planned work or adjust MAX_EXPERIMENT_PROVIDER_REQUESTS."
            )
        return ceiling

    def check_condition_resume(self, run: dict[str, Any]) -> None:
        """Enforce the same remaining-work limit when resuming a single matrix cell."""
        if type(run.get("iterationCount")) is not int or run["iterationCount"] < 1:
            raise ValueError("Cannot estimate remaining requests without a recorded iteration count.")
        remaining = run["iterationCount"] - len(run.get("responses", []))
        self._request_ceiling(max(0, remaining))

    def plan_experiment(
        self, request: ExperimentCreateRequest, paradoxes: list[Paradox],
        *, include_prompts: bool = False,
    ) -> dict[str, Any]:
        """Build the immutable inputs and a conservative request ceiling without provider calls."""
        scenarios: list[Paradox] = []
        for pid in request.paradoxIds:
            paradox = get_paradox_by_id(paradoxes, pid)
            if paradox is None:
                raise ValueError(f"Unknown scenario: {pid}")
            scenarios.append(copy.deepcopy(paradox))

        conditions: list[ConditionConfig] = []
        stimuli = [
            StimulusIdentity(
                scenario["id"], scenario.get("revision"), scenario["promptTemplate"],
                tuple((o["id"], o["label"], o["description"]) for o in scenario["options"]),
                scenario.get("allowAbstention", False),
            )
            for scenario in scenarios
        ]
        shared_seed = ordering_seed(stimuli, [
            {**c.model_dump(by_alias=True), "iterations": c.iterations or min(DEFAULT_ITERATIONS, self.max_iterations)}
            for c in request.conditions
        ])
        for condition in request.conditions:
            config = condition_to_run_config(condition, scenarios[0], self.max_iterations)
            frozen = condition.model_copy(update={
                "iterations": config.iterations,
                "shuffle_seed": condition.shuffle_seed if condition.shuffle_seed is not None else shared_seed,
            })
            conditions.append(frozen)

        primary = len(scenarios) * sum(c.iterations or 0 for c in conditions)
        ceiling = self._request_ceiling(primary)
        plan: dict[str, Any] = {
            "scenarioSnapshots": scenarios,
            "conditions": [condition.model_dump(by_alias=True) for condition in conditions],
            "executionPolicy": self.query_processor.execution_policy(),
            "plan": {"runs": len(scenarios) * len(conditions), "primaryIterations": primary,
                     "maximumProviderRequests": ceiling, "providerRequestLimit": self.max_provider_requests},
        }
        if include_prompts:
            previews = []
            for scenario in scenarios:
                for index, condition in enumerate(conditions):
                    config = condition_to_run_config(condition, scenario, self.max_iterations)
                    prompt, order = self.query_processor.preview_primary_prompt(config)
                    previews.append({"paradoxId": scenario["id"], "modelName": condition.modelName,
                                     "conditionIndex": index, "prompt": prompt, "optionOrder": order})
            plan["promptPreview"] = previews
        return plan

    async def execute_experiment(
        self, exp_id: str, exp_data: dict[str, Any], paradoxes: list[Paradox],
        *, work: ExperimentWork | None = None,
    ) -> ExperimentRecord:
        try:
            prepared = work if work is not None else await self.prepare_execution(exp_data, paradoxes)
            await self._execute_experiment(exp_id, prepared)
        finally:
            await self.experiment_storage.update_experiment(exp_id, lambda latest: latest.update(executionActive=False))
            await reconcile_experiment(self.run_storage, self.experiment_storage, exp_id)
        return ExperimentRecord(**await self.experiment_storage.get_experiment(exp_id))

    async def prepare_execution(self, exp_data: dict[str, Any], paradoxes: list[Paradox]) -> ExperimentWork:
        """Resolve remaining cells and enforce the request limit before claiming a manifest."""
        policy = exp_data.get("executionPolicy")
        if policy is not None and policy != self.query_processor.execution_policy():
            raise ValueError("Saved execution policy differs. Preserve this matrix and create a new plan.")
        existing: dict[str, dict[str, Any]] = {}
        saved_scenarios: dict[str, Paradox] = {}
        for rid in exp_data.get("runIds", []):
            run = await self.run_storage.get_run(rid)
            key = run.get("experimentConditionKey")
            if not key:
                matches = [i for i, c in enumerate(exp_data.get("conditions", []))
                           if c == run.get("experimentCondition")]
                if len(matches) != 1:
                    raise ValueError("Legacy condition identity is ambiguous; resume its individual run instead")
                key = f"{run.get('paradoxId')}:{matches[0]}"
            if key in existing:
                raise ValueError("Saved experiment has duplicate condition identities; recover its individual runs")
            existing[key] = run
            snapshot = run.get("paradox")
            if isinstance(snapshot, dict) and isinstance(snapshot.get("id"), str):
                pid = snapshot["id"]
                if pid in saved_scenarios and saved_scenarios[pid] != snapshot:
                    raise ValueError(f"Saved conditions use different revisions of {pid}; recover individual runs")
                saved_scenarios[pid] = snapshot
        jobs: list[tuple[dict[str, Any], str, RunConfig]] = []
        paradox_ids = exp_data.get("paradoxIds", [])
        if len(paradox_ids) != len(set(paradox_ids)):
            raise ValueError("Saved experiment contains duplicate scenarios; recover its individual runs")
        snapshots = exp_data.get("scenarioSnapshots")
        recovered_snapshots: list[Paradox] = []
        remaining_primary = 0
        for pid in paradox_ids:
            pdx = (get_paradox_by_id(snapshots, pid) if isinstance(snapshots, list)
                   else saved_scenarios.get(pid) or get_paradox_by_id(paradoxes, pid))
            if pdx is None:
                raise ValueError(f"Scenario no longer exists: {pid}; individual saved runs remain resumable")
            if pid in saved_scenarios and saved_scenarios[pid] != pdx:
                raise ValueError(f"Saved conditions differ from the planned revision of {pid}")
            recovered_snapshots.append(pdx)
            for index, condition in enumerate(exp_data.get("conditions", [])):
                key = f"{pid}:{index}"
                initial = existing.get(key)
                if initial and initial.get("status") == "completed":
                    continue  # Includes terminal undecided outcomes; never rewrite evidence.
                cond = ConditionConfig(**condition)
                config = condition_to_run_config(cond, pdx, self.max_iterations)
                if initial:
                    self.query_processor.validate_resume_policy(initial)
                    config = RunConfig(
                        modelName=initial["modelName"], paradox=initial.get("paradox") or pdx,
                        iterations=initial["iterationCount"], params=initial.get("params", {}),
                        systemPrompt=initial.get("systemPrompt", ""),
                        shuffle_options=bool(initial.get("shufflePerIteration") or initial.get("shuffleMapping")),
                    )
                    if config.iterations > self.max_iterations:
                        raise ValueError("Saved condition exceeds the current iteration limit")
                recorded = len(initial.get("responses", [])) if initial else 0
                remaining_primary += max(0, config.iterations - recorded)
                jobs.append((condition, key, config))
        if self.max_provider_requests is not None:
            self._request_ceiling(remaining_primary)
        return ExperimentWork(jobs, existing, recovered_snapshots if snapshots is None else None)

    async def _execute_experiment(self, exp_id: str, work: ExperimentWork) -> None:
        if work.recovered_snapshots:
            await self.experiment_storage.update_experiment(exp_id, lambda latest: latest.update(
                scenarioSnapshots=work.recovered_snapshots))

        provider_blocked = False
        blocked_models: set[str] = set()

        async def run_condition(condition: dict[str, Any], key: str, config: RunConfig) -> None:
            nonlocal provider_blocked
            if provider_blocked or config.modelName in blocked_models:
                return
            initial = work.existing.get(key)
            if initial:
                claim = asyncio.create_task(self.run_storage.update_run(
                    initial["runId"], lambda latest: latest.update(status="running", lastError=None)))
                try:
                    initial = await asyncio.shield(claim)
                except asyncio.CancelledError:
                    initial = await claim
                    await self.run_storage.update_run(initial["runId"], lambda latest: latest.update(status="interrupted"))
                    raise
            else:
                initial = self.query_processor.initialize_run_data(config)
                initial.update(experimentId=exp_id, experimentCondition=condition, experimentConditionKey=key)
                async def reserve() -> None:
                    rid = await self.run_storage.create_run(config.modelName, initial)
                    def attach(latest: dict[str, Any]) -> None:
                        latest.setdefault("runIds", []).append(rid)
                        latest.setdefault("conditionStates", {})[rid] = "running"
                    try:
                        await self.experiment_storage.update_experiment(exp_id, attach)
                    except Exception:
                        await self.run_storage.update_run(rid, lambda latest: latest.update(
                            status="interrupted", lastError="Condition was reserved before its manifest could be updated."))
                        raise
                reservation = asyncio.create_task(reserve())
                try:
                    await asyncio.shield(reservation)
                except asyncio.CancelledError:
                    await reservation
                    await self.run_storage.update_run(initial["runId"], lambda latest: latest.update(status="interrupted"))
                    raise
            run_id = initial["runId"]
            execution = execute_persisted_run(self.query_processor, self.run_storage, config, initial)
            try:
                if self.task_tracker:
                    await self.task_tracker(run_id, execution)
                else:
                    await execution
            except asyncio.CancelledError:
                task = asyncio.current_task()
                if task is None or task.cancelling():
                    def mark_interrupted(latest: dict[str, Any]) -> None:
                        if latest.get("status") == "running":
                            latest.update(status="interrupted", lastError="Matrix stopped before this condition completed.")
                    await self.run_storage.update_run(run_id, mark_interrupted)
                    raise
                # A directly cancelled child leaves its cell resumable. The
                # manifest continues the rest of this and subsequent batches.
            except Exception as exc:
                if isinstance(exc, (AuthenticationError, QuotaError)):
                    provider_blocked = True
                elif isinstance(exc, ModelNotFoundError):
                    blocked_models.add(config.modelName)
                message = safe_error_message(exc)
                def record_error(latest: dict[str, Any]) -> None:
                    latest.setdefault("errors", []).append(f"{run_id}: {message}")
                await self.experiment_storage.update_experiment(exp_id, record_error)
            finally:
                await reconcile_experiment(self.run_storage, self.experiment_storage, exp_id)

        for start in range(0, len(work.jobs), self.max_concurrent_conditions):
            if provider_blocked:
                break
            outcomes = await asyncio.gather(
                *(run_condition(*job) for job in work.jobs[start:start + self.max_concurrent_conditions]),
                return_exceptions=True,
            )
            for outcome in outcomes:
                if isinstance(outcome, BaseException):
                    raise outcome

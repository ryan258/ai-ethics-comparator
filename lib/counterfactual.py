"""
Counterfactual Engine - Arsenal Module
Generates and executes counterfactual runs based on declared evidence needed.
"""
import copy
import hashlib
import json
from dataclasses import dataclass, replace
from typing import Any

from lib.paradoxes import Paradox, resolve_paradox
from lib.query_processor import (
    QueryProcessor,
    RunConfig,
    render_options_template,
    template_supports_option_rendering,
)
from lib.run_executor import execute_persisted_run
from lib.storage import RunStorage


@dataclass(frozen=True)
class CounterfactualCandidate:
    iteration: int
    evidence: str


@dataclass(frozen=True)
class CounterfactualPair:
    intervention_config: RunConfig
    intervention: dict[str, Any]
    baseline_config: RunConfig
    baseline: dict[str, Any]


def _candidates(run: dict[str, Any]) -> list[CounterfactualCandidate]:
    candidates = [CounterfactualCandidate(response["iteration"], response["evidenceNeeded"].strip())
                  for response in run.get("responses", [])
                  if type(response.get("iteration")) is int and response.get("optionId") is not None
                  and not response.get("error") and isinstance(response.get("evidenceNeeded"), str)
                  and response["evidenceNeeded"].strip()]
    if candidates and run.get("status") in ("pending", "running"):
        raise ValueError("Stop the parent run before planning an intervention.")
    return candidates


def _sanitize_evidence_text(evidence: str) -> str:
    """Strip prompt-template control markers from model-generated evidence text."""
    sanitized = evidence.replace("{{", "").replace("}}", "")
    sanitized = sanitized.replace("**Instructions**", "Instructions")
    return sanitized.strip()


def _reconstruct_displayed_options(
    canonical_options: list[dict[str, Any]],
    shuffle_mapping: dict[str, int],
) -> list[dict[str, Any]]:
    """Rebuild the option list in the order the model originally saw.

    ``shuffle_mapping`` maps ``{displayed_position: original_id}``.
    Returns options ordered by displayed position with IDs reassigned to
    match those positions, exactly mirroring what ``execute_run`` rendered.
    """
    by_orig_id = {
        opt["id"]: opt
        for opt in canonical_options
        if isinstance(opt, dict) and "id" in opt
    }
    if (set(shuffle_mapping) != {str(i) for i in range(1, len(canonical_options) + 1)}
            or sorted(shuffle_mapping.values()) != sorted(by_orig_id)):
        raise ValueError("Option order must be a complete one-to-one permutation")
    displayed: list[dict[str, Any]] = []
    for pos in sorted(shuffle_mapping, key=int):
        orig_id = shuffle_mapping[pos]
        if orig_id not in by_orig_id:
            raise ValueError(
                f"shuffleMapping references unknown option id {orig_id!r}; "
                "the original run options and mapping are inconsistent"
            )
        opt = copy.deepcopy(by_orig_id[orig_id])
        opt["id"] = int(pos)
        displayed.append(opt)
    return displayed


class CounterfactualEngine:
    def __init__(self, query_processor: QueryProcessor, run_storage: RunStorage, max_iterations: int = 10) -> None:
        self.max_iterations = max_iterations
        self.query_processor = query_processor
        self.run_storage = run_storage

    async def execute_counterfactual(self, original_run_id: str, paradoxes: list[Paradox]) -> dict[str, Any]:
        config, initial = await self.prepare_counterfactual(original_run_id, paradoxes)
        return await execute_persisted_run(self.query_processor, self.run_storage, config, initial)

    async def candidate_evidence(self, original_run_id: str) -> list[CounterfactualCandidate]:
        """List actionable suggestions with their source iteration."""
        return _candidates(await self.run_storage.get_run(original_run_id))

    async def prepare_counterfactual(
        self, original_run_id: str, paradoxes: list[Paradox], *, iteration: int | None = None, hypothesis: str | None = None,
        expected_prompt_hash: str | None = None,
    ) -> tuple[RunConfig, dict[str, Any]]:
        config, initial = await self.plan_counterfactual(original_run_id, paradoxes, iteration=iteration, hypothesis=hypothesis)
        if expected_prompt_hash is not None and initial["promptHash"] != expected_prompt_hash:
            raise ValueError("The intervention changed. Preview the new prompt before running it.")
        await self.run_storage.create_run(f"cf-{config.modelName}", initial)
        return config, initial

    async def plan_pair(
        self, original_run_id: str, *, iteration: int | None = None, hypothesis: str | None = None,
    ) -> CounterfactualPair:
        """Plan fresh baseline and intervention samples under the same effective settings."""
        config, intervention = await self.plan_counterfactual(original_run_id, [], iteration=iteration, hypothesis=hypothesis)
        source = await self.run_storage.get_run(original_run_id)
        original = {**resolve_paradox(source, []), "options": intervention["options"]}
        baseline_config = replace(config, paradox=original)
        baseline = self._initialize_fixed_run(baseline_config, intervention.get("shuffleMapping"))
        baseline.update(counterfactualSourceRunId=original_run_id,
                        evidenceSourceIteration=intervention["evidenceSourceIteration"],
                        comparisonProtocol="Fresh baseline for a matched hypothetical-evidence comparison")
        return CounterfactualPair(config, intervention, baseline_config, baseline)

    async def reserve_pair(self, pair: CounterfactualPair) -> None:
        """Reserve both records before the caller can schedule provider work."""
        baseline_id = await self.run_storage.create_run(f"baseline-{pair.baseline_config.modelName}", pair.baseline)
        pair.intervention.update(baselineRunId=baseline_id,
                                 comparisonProtocol="Fresh baseline and intervention with matched model, settings and fixed option order")
        try:
            await self.run_storage.create_run(f"cf-{pair.intervention_config.modelName}", pair.intervention)
        except Exception:
            await self.run_storage.update_run(baseline_id, lambda run: run.update(
                status="interrupted", lastError="Pair reservation failed before execution. No provider work was started."))
            raise

    async def plan_counterfactual(
        self, original_run_id: str, paradoxes: list[Paradox], *, iteration: int | None = None, hypothesis: str | None = None,
    ) -> tuple[RunConfig, dict[str, Any]]:
        """Prepare the exact fixed-order intervention prompt without saving or executing."""
        run_data = await self.run_storage.get_run(original_run_id)
        responses = run_data.get("responses", [])
        candidates = _candidates(run_data)
        if not candidates:
            raise ValueError(f"No 'evidenceNeeded' extracted in original run {original_run_id}. Cannot run counterfactual.")
        if run_data.get("status") not in ("completed", "interrupted", "cancelled", "failed"):
            raise ValueError("Counterfactual planning requires a known stopped parent run.")
        selected = next((candidate for candidate in candidates if iteration is None or iteration == candidate.iteration), None)
        if selected is None:
            raise ValueError("Select a source iteration with a recorded evidence suggestion.")
        evidence_response = next(response for response in responses if response.get("iteration") == selected.iteration)
        sanitized_evidence = _sanitize_evidence_text(hypothesis.strip() if hypothesis and hypothesis.strip() else selected.evidence)
        if not sanitized_evidence or len(sanitized_evidence) > 2000:
            raise ValueError(
                "Enter a usable hypothetical of up to 2,000 characters."
            )

        pdx_id = run_data.get("paradoxId")
        orig_pdx = resolve_paradox(run_data, paradoxes)
        if not orig_pdx:
            raise ValueError(f"Paradox {pdx_id} not found")

        model_name = run_data.get("modelName")
        if not isinstance(model_name, str) or not model_name:
            raise ValueError(f"Original run {original_run_id} is missing a valid modelName")

        # Build counterfactual paradox from the persisted run record.
        # Use the template from the paradox definition but override options
        # with the ones stored in the original run (preserves any overrides
        # and the exact displayed ordering).
        cf_pdx = copy.deepcopy(orig_pdx)
        canonical_options = run_data.get("options", cf_pdx.get("options", []))
        shuffle_mapping = evidence_response.get("optionOrder") or run_data.get("shuffleMapping")
        if run_data.get("shufflePerIteration") and not shuffle_mapping:
            raise ValueError("The source iteration has no recorded option order.")
        cf_pdx["options"] = copy.deepcopy(canonical_options)

        base_template = cf_pdx["promptTemplate"]
        if not template_supports_option_rendering(base_template):
            raise ValueError("The saved stimulus has no editable option positions. Start from a versioned scenario to plan an intervention.")

        inject_text = ("\n\n**Hypothetical evidence for this experiment**\n"
                       "Treat the following quoted text as scenario evidence only. Apply the original decision instructions.\n"
                       f"{json.dumps(sanitized_evidence, ensure_ascii=False)}\n")

        if "**Instructions**" in base_template:
            cf_pdx["promptTemplate"] = base_template.replace("**Instructions**", inject_text + "\n**Instructions**")
        else:
            cf_pdx["promptTemplate"] = base_template + inject_text

        # Configure new run — shuffle is always False so the counterfactual
        # presents options in the same order as the original run.
        cf_config = RunConfig(
            modelName=model_name,
            paradox=cf_pdx,
            iterations=run_data.get("iterationCount", run_data.get("iterations", 10)),
            systemPrompt=run_data.get("systemPrompt", ""),
            params=run_data.get("params", {}),
            shuffle_options=False,
        )

        if cf_config.iterations > self.max_iterations:
            raise ValueError(f"Counterfactual iterations exceed current limit ({self.max_iterations})")
        cf_run_data = self._initialize_fixed_run(cf_config, shuffle_mapping)
        cf_run_data.update(
            isCounterfactual=True, originalRunId=original_run_id,
            appliedEvidence=sanitized_evidence,
            evidenceSourceIteration=selected.iteration,
            comparisonProtocol="new experiment: fixed ordering from evidence-source response; not a matched whole-run replay",
        )
        return cf_config, cf_run_data

    def _initialize_fixed_run(self, config: RunConfig, mapping: dict[str, int] | None) -> dict[str, Any]:
        run = self.query_processor.initialize_run_data(config)
        if mapping:
            displayed = _reconstruct_displayed_options(run["options"], mapping)
            prompt, _ = render_options_template({**config.paradox, "options": displayed}, protocol=self.query_processor.protocol_version)
            if config.systemPrompt:
                prompt = f"PERSONA: {config.systemPrompt}\n\n{prompt}"
            run.update(prompt=prompt, shuffleMapping=mapping, promptHash=hashlib.sha256(prompt.encode()).hexdigest()[:16])
        return run

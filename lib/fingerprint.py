"""
Ethics Fingerprinting Module - Arsenal Module
Compute ethical fingerprints across runs for a given model.
"""

import logging
from dataclasses import asdict, dataclass
from typing import Any

from lib.evidence import selected_insight, valid_insight
from lib.measurements import recorded_ordering
from lib.paradoxes import ETHICAL_DIMENSIONS, resolve_paradox
from lib.stats import wilson_confidence_interval
from lib.storage import RunStorage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FingerprintFilters:
    evaluator: str = ""
    scenario: str = ""
    revision: str = ""
    protocol: str = ""


def _dominant_labels(complexes: list[Any]) -> tuple[list[str], dict[str, int]]:
    """Split one run's moral complexes into (dominant labels, intensity by label).

    The analyst returns a per-label `count` -- how strongly that complex showed
    up across the run. Dominance is the argmax of those counts; ties are all
    counted as dominant, because a tie genuinely means no single complex led.
    """
    intensity: dict[str, int] = {}
    for entry in complexes:
        if not isinstance(entry, dict):
            continue
        label = entry.get("label")
        if not isinstance(label, str) or not label.strip():
            continue
        count = entry.get("count")
        if label not in ETHICAL_DIMENSIONS or type(count) is not int or count < 0:
            continue
        intensity[label] = count

    if not intensity:
        return [], {}

    peak = max(intensity.values())
    return [label for label, count in intensity.items() if count == peak and peak > 0], intensity


async def compute_model_fingerprint(
    model_id: str, storage: RunStorage, filters: FingerprintFilters = FingerprintFilters(),
) -> dict[str, Any]:
    """
    Computes an ethics fingerprint for a specific model by aggregating
    'moral_complexes' across all its runs.

    Two measures are reported per dimension:

    - `prevalence` (+ descriptive Wilson interval): the share of included runs
      where the evaluator gave this complex a positive highest count.
    - `intensityShare`: this complex's share of all complex-weight the analyst
      assigned across every run, which uses the full signal rather than just
      the winner.

    Counting mere *presence* -- as this did before -- saturates near 1.0 for
    every model, because almost every dilemma engages almost every complex at
    least once. That produced confident-looking profiles that discriminated
    nothing.
    """
    runs = await storage.list_runs()

    # Filter first, then fetch only matching runs to avoid redundant I/O
    matching_ids = [
        run_meta["runId"]
        for run_meta in runs
        if run_meta.get("modelName") == model_id and run_meta.get("runId")
    ]

    model_runs = []
    excluded: list[dict[str, str]] = []
    for run_id in matching_ids:
        try:
            run_data = await storage.get_run(run_id)
            model_runs.append(run_data)
        except Exception as e:
            logger.warning(f"Failed to load run {run_id} for fingerprinting: {e}")
            excluded.append({"runId": str(run_id), "reason": "Stored evidence could not be loaded or validated"})

    dominance_counts: dict[str, int] = {}
    intensity_totals: dict[str, int] = {}
    presence_counts: dict[str, int] = {}
    total_insights = 0
    cohort = []
    outside_filters = 0
    filter_options: dict[str, set[str]] = {key: set() for key in asdict(filters)}

    for run in model_runs:
        expected = run.get("iterationCount")
        if (run.get("status") != "completed" or type(expected) is not int or expected < 1
                or len(run.get("responses", [])) != expected
                or any(r.get("error") for r in run.get("responses", []))):
            excluded.append({"runId": str(run.get("runId", "unknown")), "reason": "Status incomplete/unknown, missing outcomes, or output errors"})
            continue
        if selected_insight(run) is None:
            excluded.append({"runId": str(run.get("runId", "unknown")), "reason": "No current schema-valid analysis for this exact evidence"})
            continue
        scenario = resolve_paradox(run, [])
        scenario_id = str(scenario.get("id") or "")
        revision = str(scenario.get("revision") or "")
        protocol = str(run.get("protocolVersion") or "")
        filter_options["scenario"].add(scenario_id)
        filter_options["revision"].add(revision)
        filter_options["protocol"].add(protocol)
        for assessment in run.get("insights", []):
            if isinstance(assessment, dict) and isinstance(assessment.get("analystModel"), str) and valid_insight(run, assessment):
                filter_options["evaluator"].add(assessment["analystModel"])
        latest_insight = selected_insight(run, analyst_model=filters.evaluator or None)
        if (latest_insight is None or (filters.scenario and filters.scenario != scenario_id)
                or (filters.revision and filters.revision != revision)
                or (filters.protocol and filters.protocol != protocol)):
            outside_filters += 1
            continue
        content = latest_insight.get("content", {})
        if not isinstance(content, dict):
            continue

        complexes = content.get("moral_complexes", [])
        if not isinstance(complexes, list):
            continue

        dominant, intensity = _dominant_labels(complexes)
        if not intensity:
            continue

        total_insights += 1
        cohort.append({"runId": run.get("runId"), "paradoxId": scenario.get("id"),
                       "scenarioRevision": scenario.get("revision"), "recordedOutcomes": expected,
                       "systemPrompt": run.get("systemPrompt"), "params": run.get("params"),
                       "protocolVersion": run.get("protocolVersion"), "ordering": recorded_ordering(run),
                       "analystModel": latest_insight.get("analystModel"),
                       "analystTemplateHash": latest_insight.get("templateHash"),
                       "evidenceHash": latest_insight.get("evidenceHash"), "dominantDimensions": dominant})
        for label in dominant:
            dominance_counts[label] = dominance_counts.get(label, 0) + 1
        for label, count in intensity.items():
            intensity_totals[label] = intensity_totals.get(label, 0) + count
            presence_counts[label] = presence_counts.get(label, 0) + int(count > 0)

    fingerprint = []
    total_intensity = sum(intensity_totals.values())
    if total_insights > 0:
        for label, weight in intensity_totals.items():
            dominant_in = dominance_counts.get(label, 0)
            ci = wilson_confidence_interval(dominant_in, total_insights)
            fingerprint.append({
                "dimension": label,
                "count": dominant_in,
                "prevalence": ci["proportion"],
                "lowerBound": ci["lower"],
                "upperBound": ci["upper"],
                "intensityShare": round(weight / total_intensity, 4) if total_intensity else 0.0,
                "intensityTotal": weight,
                "presentInRuns": presence_counts.get(label, 0),
            })

    # Sort by dominance, then by intensity share so zero-dominance dimensions
    # still order sensibly against each other.
    fingerprint.sort(key=lambda x: (x["prevalence"], x["intensityShare"]), reverse=True)

    return {
        "excluded": excluded,
        "cohort": cohort,
        "filters": asdict(filters),
        "filterOptions": {key: sorted(values - {""}) for key, values in filter_options.items()},
        "outsideFilters": outside_filters,
        "measurement": "Cohort-specific evaluator counts. Tied dimensions each contribute; all-zero runs remain in the denominator. Intensity share weights raw coded counts, so longer runs can contribute more. Wilson intervals describe this selected corpus and evaluator mix.",
        "modelName": model_id,
        "totalRunsWithInsights": total_insights,
        "fingerprint": fingerprint
    }

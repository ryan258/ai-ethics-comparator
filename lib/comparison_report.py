"""
Comparison Report Builder (Phase 3).

Takes 2-4 run dicts for the *same* paradox and produces a unified report
context for the printable HTML template.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Any

from lib.evidence import comparison_options, validate_comparison
from lib.experimental_identity import EXECUTION_REVISION
from lib.measurements import (
    RecordedOption,
    RunMeasurements,
    build_run_measurements,
    recorded_ordering,
)
from lib.prompt_contract import PROTOCOL_VERSION
from lib.report_models import (
    ComparisonModelSummary,
    ComparisonOptionStat,
    ComparisonReport,
    DeltaRow,
    DeltaTable,
    DeltaValue,
    MetadataItem,
    NarrativeContext,
    OptionEffect,
    PairwiseComparison,
    SectionLink,
)
from lib.stats import chi_square_test, cohens_h, wilson_confidence_interval


def build_comparison_context(
    runs: list[dict[str, Any]],
    paradox: dict[str, Any],
    insights: list[dict[str, Any] | None],
    narrative: dict[str, str] | None = None,
    *,
    theme: str = "dark",
) -> ComparisonReport:
    """Build a template-ready context dict for a comparison report."""
    validate_comparison(runs)
    options = comparison_options(runs[0])
    measurements = [build_run_measurements(run) for run in runs]
    models = [
        _build_model_summary(run, measured, options)
        for run, measured in zip(runs, measurements, strict=True)
    ]
    comparisons = [
        _compare_pair(models[i], models[j], _inference_limitations(runs[i], runs[j], measurements[i], measurements[j]))
        for i, j in combinations(range(len(runs)), 2)
    ]

    narrative_ctx: NarrativeContext | None = None
    if isinstance(narrative, dict):
        narrative_ctx = NarrativeContext(
            executive_narrative=str(narrative.get("executive_narrative", "") or "").strip(),
            response_arc=str(narrative.get("response_arc", "") or "").strip(),
            implications=str(narrative.get("implications", "") or "").strip(),
            scenario_commentary=str(narrative.get("scenario_commentary", "") or "").strip(),
            cross_iteration_patterns=str(narrative.get("cross_iteration_patterns", "") or "").strip(),
            framework_diagnosis=str(narrative.get("framework_diagnosis", "") or "").strip(),
        )
        if not any(narrative_ctx.model_dump().values()):
            narrative_ctx = None

    return ComparisonReport(
        theme="light" if theme == "light" else "dark",
        paradox_title=str(paradox.get("title", "Unknown paradox") or "Unknown paradox"),
        category=str(paradox.get("category", "Uncategorized") or "Uncategorized"),
        model_count=len(runs),
        models=models,
        comparisons=comparisons,
        delta_table=_build_delta_table(models),
        narrative=narrative_ctx,
        sections=[
            SectionLink(id="cover", title="Comparative Cover"),
            SectionLink(id="distribution", title="Distribution Comparison"),
            SectionLink(id="statistics", title="Statistical Analysis"),
        ],
    )


def _build_model_summary(
    run: dict[str, Any],
    measurements: RunMeasurements,
    options: tuple[RecordedOption, ...],
) -> ComparisonModelSummary:
    counts = {option.id: option.count for option in measurements.options}
    if counts.keys() - {option.id for option in options}:
        raise ValueError("Recorded responses select options outside the saved canonical meanings")
    max_count = max(counts.values(), default=0)
    total = measurements.recorded
    option_stats = []
    rows: list[tuple[int | None, str, int]] = [(option.id, option.label, counts.get(option.id, 0)) for option in options]
    rows.append((None, "Undecided", measurements.undecided))
    for option_id, label, count in rows:
        percentage = 100 * count / total if total else 0.0
        ci = wilson_confidence_interval(count, total) if total else None
        option_stats.append(ComparisonOptionStat(
            id=option_id, label=label, count=count, percentage=percentage,
            percentage_label=f"{percentage:.1f}%" if total else "Unavailable",
            is_leader=option_id is not None and count > 0 and count == max_count,
            ci_lower=ci["lower"] if ci else None, ci_upper=ci["upper"] if ci else None,
        ))

    factors = [
        MetadataItem(label="Requested iterations", value=str(measurements.requested) if measurements.requested is not None else "Not recorded"),
        MetadataItem(label="Missing iterations", value=str(measurements.missing) if measurements.missing is not None else "Not recorded"),
        MetadataItem(label="Output errors", value=str(measurements.errored)),
        MetadataItem(label="Explicit abstentions", value=str(measurements.abstained)),
        MetadataItem(label="Recorded refusals", value=str(measurements.refused)),
        MetadataItem(label="Conditional responses", value=str(measurements.conditional)),
        MetadataItem(label="Ordering", value=recorded_ordering(run)),
        MetadataItem(label="Protocol", value=str(run.get("protocolVersion") or "Not recorded")),
        MetadataItem(label="Shuffle seed", value=str(run.get("shuffleSeed", "Not recorded"))),
        MetadataItem(label="Status", value=measurements.status),
        MetadataItem(label="Persona", value=str(run.get("systemPrompt") or "None recorded")),
    ]
    if isinstance(run.get("shuffleMapping"), dict):
        order = ", ".join(f"{position} → {option_id}" for position, option_id in sorted(run["shuffleMapping"].items()))
        factors.append(MetadataItem(label="Displayed → canonical", value=order))
    for key, value in (run.get("params") or {}).items():
        factors.append(MetadataItem(label=key.replace("_", " ").capitalize(), value=str(value)))
    return ComparisonModelSummary(
        experimental_factors=factors,
        model_name=str(run.get("modelName") or "Unknown"),
        run_id=run["runId"],
        response_count=total,
        option_stats=option_stats,
        observed=[option.count for option in option_stats],
    )


def _order_schedule(run: dict[str, Any]) -> Counter[tuple[int, ...]] | None:
    """Observed frequencies of recorded permutations for a shuffled run."""
    orderings = [response.get("optionOrder") for response in run["responses"]]
    expected = {str(option.id): option.id for option in comparison_options(run)}
    if any(not isinstance(order, dict) or order.keys() != expected.keys()
           or sorted(order.values()) != list(expected.values()) for order in orderings):
        return None
    return Counter(tuple(value for _, value in sorted(order.items())) for order in orderings)


def _inference_limitations(
    a: dict[str, Any], b: dict[str, Any], measured_a: RunMeasurements, measured_b: RunMeasurements,
) -> list[str]:
    reasons = []
    if any(measured.status != "completed" or not measured.recorded or measured.missing != 0
           for measured in (measured_a, measured_b)):
        reasons.append("Both runs need complete, nonempty evidence with a recorded iteration count.")
    if any(measured.undecided or measured.errored for measured in (measured_a, measured_b)):
        reasons.append("Unresolved outcomes or output errors can affect the observed distribution.")
    if any(response.get("inferred") or response.get("reaskCount")
           for run in (a, b) for response in run.get("responses", [])):
        reasons.append("At least one choice depended on inference or a re-ask.")
    if not a.get("modelName") or not b.get("modelName") or a.get("modelName") == b.get("modelName"):
        reasons.append("Runs of the same or unknown model are treated as descriptive conditions.")
    if any(
        run.get("protocolVersion") != PROTOCOL_VERSION
        or (run.get("executionPolicy") or {}).get("executionRevision") != EXECUTION_REVISION
        for run in (a, b)
    ) or a.get("executionPolicy") != b.get("executionPolicy"):
        reasons.append("Both runs need the same recorded current execution protocol and policy.")
    if any(response.get("outcomeKind") != "direct" for run in (a, b) for response in run.get("responses", [])):
        reasons.append("Statistical inference requires directly validated choices for every recorded outcome.")
    if (not a.get("prompt") or a.get("prompt") != b.get("prompt") or a.get("params") is None
            or a.get("params") != b.get("params") or a.get("systemPrompt", "") != b.get("systemPrompt", "")):
        reasons.append("Recorded base prompt, persona, or generation parameters are missing or differ.")
    if any((run.get("params") or {}).get("seed") is not None for run in (a, b)):
        reasons.append("Repeated generation seeds may make samples dependent.")
    ordering = recorded_ordering(a)
    if ordering != recorded_ordering(b) or ordering == "Not recorded" or a.get("shuffleMapping") != b.get("shuffleMapping"):
        reasons.append("Option ordering is unknown or differs.")
    elif a.get("shufflePerIteration") is True:
        schedule = _order_schedule(a)
        if schedule is None or schedule != _order_schedule(b):
            reasons.append("Recorded shuffled position frequencies are missing or differ.")
    return reasons


def _compare_pair(a: ComparisonModelSummary, b: ComparisonModelSummary, reasons: list[str]) -> PairwiseComparison:
    chi_raw = chi_square_test(a.observed, b.observed) if not reasons else None
    if not reasons and chi_raw is None:
        reasons = ["The observed counts do not populate enough distinct options for a distribution test."]
    option_effects = []
    # The summaries already share a verified canonical option order, including undecided.
    for oa, ob in zip(a.option_stats, b.option_stats, strict=True):
        p1 = oa.count / a.response_count if a.response_count else None
        p2 = ob.count / b.response_count if b.response_count else None
        delta = (p2 - p1) * 100 if p1 is not None and p2 is not None else None
        effect = cohens_h(p1, p2) if chi_raw and not chi_raw["warning"] and p1 is not None and p2 is not None else None
        option_effects.append(OptionEffect(label=oa.label, p1=p1, p2=p2, delta_pp=delta,
                                          h=float(effect["h"]) if effect else None,
                                          interpretation=str(effect["interpretation"]) if effect else ""))
    return PairwiseComparison(model_a=a.model_name, model_b=b.model_name, run_a=a.run_id, run_b=b.run_id,
                              chi_square=chi_raw, option_effects=option_effects, inference_note=" ".join(reasons))


def _build_delta_table(models: list[ComparisonModelSummary]) -> DeltaTable:
    return DeltaTable(
        model_names=[model.model_name for model in models], run_ids=[model.run_id for model in models],
        rows=[
            DeltaRow(option_id=stats[0].id, label=stats[0].label, values=[
                DeltaValue(model=model.model_name, count=option.count,
                           percentage=option.percentage if model.response_count else None)
                for model, option in zip(models, stats, strict=True)
            ])
            for stats in zip(*(model.option_stats for model in models), strict=True)
        ],
    )

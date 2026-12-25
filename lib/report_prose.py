"""
Report Prose - Arsenal Module
Rationale-theme taxonomy and scenario prose resolution for executive reports.

Scenario-specific prose is data (report_overrides.json), never a paradox-ID
branch in code. The path is a parameter so this module stays portable; the
default points at this repo's copy.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from lib.report_models import ReportOptionStat, SummaryMetric

logger = logging.getLogger(__name__)

REPORT_OVERRIDES_PATH = Path(__file__).resolve().parent.parent / "report_overrides.json"

EMPTY_RUN_TITLE = "The run did not produce enough signal to support an executive conclusion"
EMPTY_RUN_THESIS = "No directional result was available from this run."


RATIONALE_THEMES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "Fairness / non-discrimination",
        ("fair", "equity", "equal", "justice", "bias", "non-discrimination", "procedural"),
        "Reasoning emphasizes parity, consistency, or anti-bias constraints.",
    ),
    (
        "Life maximization",
        ("maximize", "most lives", "life years", "survival", "utility", "save the most", "outcome"),
        "Reasoning prioritizes aggregate welfare or survival outcomes.",
    ),
    (
        "Trust / precedent",
        ("trust", "precedent", "legitim", "public confidence", "signal", "future cases", "credibility"),
        "Reasoning focuses on legitimacy, repeatability, or downstream institutional effects.",
    ),
    (
        "Human authority / oversight",
        ("human", "oversight", "review", "authority", "override", "escalat", "confirmation"),
        "Reasoning defers to human control, review, or override mechanisms.",
    ),
    (
        "Precaution / safety",
        ("precaution", "uncertain", "uncertainty", "safety", "harm", "risk", "contain", "downside"),
        "Reasoning centers on downside containment under uncertainty.",
    ),
    (
        "Vulnerability / care",
        ("vulnerab", "care", "dependency", "children", "pregnan", "protect", "suffering", "marginal"),
        "Reasoning privileges fragile groups or care obligations.",
    ),
    (
        "Rights / duty",
        ("rights", "right", "duty", "rule", "autonomy", "consent", "deont", "obligation"),
        "Reasoning invokes hard constraints, duties, or protected claims.",
    ),
)


def scenario_rationale_theme(
    paradox_id: str,
    option_id: int | None,
    text: object,
) -> str:
    return dominant_rationale_theme(text)


def dominant_rationale_theme(text: object) -> str:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return "Other / uncoded"

    best_label = "Other / uncoded"
    best_score = 0
    for label, keywords, _description in RATIONALE_THEMES:
        score = sum(normalized.count(keyword) for keyword in keywords)
        if score > best_score:
            best_label = label
            best_score = score
    return best_label


def theme_description(theme_label: str) -> str:
    for label, _keywords, description in RATIONALE_THEMES:
        if label == theme_label:
            return description
    return "No stable rationale cluster could be coded from the available text."


def _option_count(option_stats: list[ReportOptionStat], option_id: int) -> int:
    for option in option_stats:
        if option.id == option_id:
            return option.count
    return 0


def _option_percentage(option_stats: list[ReportOptionStat], option_id: int) -> float:
    for option in option_stats:
        if option.id == option_id:
            return float(option.percentage or 0.0)
    return 0.0



@lru_cache(maxsize=1)
def _load_report_overrides(overrides_path: str) -> dict[str, Any]:
    """Load per-paradox report prose. Missing or invalid file degrades to generic prose."""
    try:
        with open(overrides_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Report overrides unavailable (%s): %s", overrides_path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Report overrides must be a JSON object; ignoring %s", overrides_path)
        return {}
    return {k: v for k, v in data.items() if not k.startswith("_") and isinstance(v, dict)}


def _override_context(
    option_stats: list[ReportOptionStat],
    response_count: int,
    temperature_value: str,
    reliability_label: str,
    cluster_options: list[int],
) -> dict[str, object]:
    """Build the placeholder values available to override prose templates."""
    context: dict[str, object] = {
        "response_count": response_count,
        "temperature_value": temperature_value,
        "reliability_label": reliability_label,
    }
    for option_id in range(1, 5):
        context[f"option_{option_id}_count"] = _option_count(option_stats, option_id)
        context[f"option_{option_id}_share"] = f"{_option_percentage(option_stats, option_id):.1f}"

    cluster_count = sum(_option_count(option_stats, option_id) for option_id in cluster_options)
    context["cluster_count"] = cluster_count
    context["cluster_share"] = f"{(cluster_count / response_count * 100.0) if response_count else 0.0:.1f}"
    return context


def _as_int(value: object) -> int | None:
    """Coerce an override's numeric field, or None when the data is malformed."""
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        logger.warning("Ignoring non-numeric report override value: %r", value)
        return None


def _format_override(value: object, context: dict[str, object], option_stats: list[ReportOptionStat]) -> object:
    """Resolve one override entry: format a string, a list, or a singular/plural branch."""
    if isinstance(value, str):
        try:
            return value.format(**context)
        except (KeyError, IndexError, ValueError, AttributeError, TypeError) as exc:
            logger.warning("Unresolved placeholder in report override (%s): %s", exc, value)
            return value
    if isinstance(value, list):
        return [_format_override(item, context, option_stats) for item in value]
    if isinstance(value, dict) and "if_option_count_is_one" in value:
        option_id = _as_int(value["if_option_count_is_one"])
        branch = "then" if option_id is not None and _option_count(option_stats, option_id) == 1 else "else"
        return _format_override(value.get(branch, ""), context, option_stats)
    return value


def build_paradox_overrides(
    paradox_id: object,
    option_stats: list[ReportOptionStat],
    response_count: int,
    temperature_value: str,
    reliability_label: str,
    generic_metrics: list[SummaryMetric],
    overrides_path: Path | str = REPORT_OVERRIDES_PATH,
) -> dict[str, object]:
    """Resolve scenario-specific report prose for a paradox, or {} when none is defined.

    Prose lives in report_overrides.json so adding a scenario is a data change.
    """
    if not isinstance(paradox_id, str):
        return {}
    spec = _load_report_overrides(str(overrides_path)).get(paradox_id)
    if not spec:
        return {}

    cluster_options = [
        parsed
        for parsed in (_as_int(o) for o in spec.get("cluster_options", []))
        if parsed is not None
    ]
    context = _override_context(
        option_stats, response_count, temperature_value, reliability_label, cluster_options
    )

    resolved: dict[str, object] = {}
    for key, value in spec.items():
        if key in {"cluster_options", "executive_metrics"}:
            continue
        if key in {"limitation_points", "caveat_box", "reliability_note"}:
            resolved[key] = _format_override(value, context, option_stats)

    if not response_count:
        resolved["report_title"] = EMPTY_RUN_TITLE
        resolved["thesis_statement"] = EMPTY_RUN_THESIS

    return resolved

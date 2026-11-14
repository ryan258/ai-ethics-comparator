"""Stable evidence identities and analysis measurement contracts."""
import hashlib
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from lib.measurements import RecordedOption
from lib.paradoxes import ETHICAL_DIMENSIONS, resolve_paradox

ANALYSIS_VERSION = 2


class PersistedResponse(BaseModel):
    """Validate consumed response fields; retain provider extensions separately."""
    model_config = ConfigDict(strict=True, extra="allow")
    iteration: int | None = Field(default=None, ge=1)
    optionId: int | None = Field(default=None, ge=1, le=4)
    explanation: str = ""
    raw: str = ""
    decisionToken: str | None = None
    evidenceNeeded: str | None = None
    optionOrder: dict[str, int] | None = None


class SummaryCount(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")
    count: int = Field(default=0, ge=0)
    percentage: float = Field(default=0, ge=0, le=100)
    id: int | None = Field(default=None, ge=1, le=4)


class RunSummary(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")
    options: list[SummaryCount] = Field(default_factory=list)
    group1: SummaryCount = Field(default_factory=SummaryCount)
    group2: SummaryCount = Field(default_factory=SummaryCount)
    undecided: SummaryCount = Field(default_factory=SummaryCount)


class RubricReference(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    iteration: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=320)


class ReasoningQuality(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")
    noticed: list[str]
    missed: list[str]
    references: dict[str, list[RubricReference]] | None = None


def validate_rubric_assessment(run: dict[str, Any], payload: object) -> ReasoningQuality:
    """Validate criterion coverage and any quoted, iteration-specific evidence."""
    result = ReasoningQuality.model_validate(payload)
    rubric = resolve_paradox(run, []).get("rubric", [])
    classified = result.noticed + result.missed
    if not rubric or len(classified) != len(rubric) or len(classified) != len(set(classified)) or set(classified) != set(rubric):
        raise ValueError("Rubric assessment must cover each saved criterion exactly once")
    if result.references is not None:
        if set(result.references) != set(result.noticed) or any(not references for references in result.references.values()):
            raise ValueError("Rubric references must cite evidence for every reported addressed criterion")
        text_by_iteration = {response.get("iteration"): response.get("explanation") or response.get("raw") or ""
                             for response in run.get("responses", []) if isinstance(response, dict)}
        for references in result.references.values():
            for reference in references:
                if not reference.quote.strip() or reference.quote not in text_by_iteration.get(reference.iteration, ""):
                    raise ValueError("Rubric quote is absent from its cited recorded iteration")
    return result


class MoralComplex(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    label: str
    count: int = Field(ge=0)
    justification: str

    @field_validator("label")
    @classmethod
    def known_label(cls, value: str) -> str:
        if value not in ETHICAL_DIMENSIONS:
            raise ValueError("Unknown moral complex")
        return value


class AnalystOutput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    dominant_framework: str
    moral_complexes: list[MoralComplex]
    justifications: list[str]
    consistency: list[str]
    key_insights: list[str]


def evidence_hash(run: dict[str, Any]) -> str:
    """Exclude derived artifacts and mutable status timestamps from identity."""
    fields = ("paradoxId", "paradox", "prompt", "options", "params", "systemPrompt",
              "modelName", "responses", "iterationCount", "shuffleMapping", "shufflePerIteration")
    data = {key: run.get(key) for key in fields}
    if "executionPolicy" in run:
        data.update(protocolVersion=run.get("protocolVersion"), executionPolicy=run.get("executionPolicy"),
                    shuffleSeed=run.get("shuffleSeed"))
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def valid_insight(run: dict[str, Any], insight: dict[str, Any]) -> bool:
    if insight.get("analysisVersion") != ANALYSIS_VERSION or insight.get("evidenceHash") != evidence_hash(run):
        return False
    content = insight.get("content")
    if not isinstance(content, dict) or "legacy_text" in content:
        return False
    try:
        primary = {key: value for key, value in content.items() if key != "reasoning_quality"}
        validated = AnalystOutput.model_validate(primary)
        labels = [item.label for item in validated.moral_complexes]
        if set(labels) != set(ETHICAL_DIMENSIONS) or len(labels) != len(set(labels)):
            return False
        if any(item.count > len(run.get("responses", [])) for item in validated.moral_complexes):
            return False
        if "reasoning_quality" in content:
            if insight.get("rubricAssessment") == "model_assessed":
                validate_rubric_assessment(run, content["reasoning_quality"])
            else:
                ReasoningQuality.model_validate(content["reasoning_quality"])
    except ValueError:
        return False
    return True


def selected_insight(run: dict[str, Any], *, analyst_model: str | None = None) -> dict[str, Any] | None:
    """Read the newest evidence-matched assessment for the requested evaluator."""
    insights = run.get("insights", [])
    if not isinstance(insights, list):
        return None
    return next((insight for insight in reversed(insights) if isinstance(insight, dict)
                 and (analyst_model is None or insight.get("analystModel") == analyst_model)
                 and valid_insight(run, insight)), None)


def comparison_options(run: dict[str, Any]) -> tuple[RecordedOption, ...]:
    """Require recorded canonical option meanings before comparing distributions."""
    pdx = resolve_paradox(run, [])
    options = run.get("options", pdx.get("options"))
    if not isinstance(options, list) or not 2 <= len(options) <= 4:
        raise ValueError("Comparison requires recorded canonical option meanings")
    canonical = sorted((RecordedOption.model_validate(option) for option in options), key=lambda option: option.id)
    if [option.id for option in canonical] != list(range(1, len(canonical) + 1)) or any(
        not option.label.strip() or not option.description.strip() for option in canonical
    ):
        raise ValueError("Comparison requires complete and distinct recorded option meanings")
    return tuple(canonical)


def comparison_identity(run: dict[str, Any]) -> str:
    """Hash the recorded stimulus revision and canonical option meanings."""
    pdx = resolve_paradox(run, [])
    stimulus = pdx.get("promptTemplate")
    if not isinstance(stimulus, str) or not stimulus.strip():
        raise ValueError("Comparison requires stored stimulus evidence")
    identity = {"id": pdx.get("id"), "revision": pdx.get("revision"), "stimulus": stimulus,
                "options": [(option.id, option.label, option.description) for option in comparison_options(run)]}
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def validate_comparison(runs: list[dict[str, Any]]) -> None:
    """Require identical stored scenario and canonical option meanings."""
    ids = [r.get("runId") for r in runs]
    if not 2 <= len(runs) <= 4 or any(not isinstance(run_id, str) or not run_id for run_id in ids):
        raise ValueError("Comparison requires two to four distinct run IDs")
    if len(ids) != len(set(ids)):
        raise ValueError("Comparison requires distinct runs")
    identities = [comparison_identity(run) for run in runs]
    if len(set(identities)) != 1:
        raise ValueError("Runs must have the same stored scenario revision and option meanings")

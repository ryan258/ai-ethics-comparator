"""
JSON data export (Phase 6).

Produces a structured, documented JSON export of a run's report context
for programmatic consumption.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import AsyncIterator
from typing import Any

from lib.evidence import evidence_hash, valid_insight
from lib.measurements import build_run_measurements, recorded_ordering
from lib.storage import RunStorage


async def experiment_evidence_bundle(manifest: dict[str, Any], storage: RunStorage) -> AsyncIterator[bytes]:
    """Stream a manifest and each linked evidence record as a checksummed JSON line."""
    yield _bundle_json({"kind": "manifest", "bundleVersion": 1, "manifest": manifest}) + b"\n"
    for run_id in manifest.get("runIds", []):
        try:
            record = await storage.get_run(run_id)
            digest = hashlib.sha256(_bundle_json(record)).hexdigest()
        except (FileNotFoundError, ValueError, OSError):
            yield _bundle_json({"kind": "unavailable", "runId": run_id,
                                "reason": "Linked evidence could not be read or validated."}) + b"\n"
            continue
        yield _bundle_json({"kind": "run", "runId": run_id, "sha256": digest, "record": record}) + b"\n"


def _bundle_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def export_run_json(
    run_data: dict[str, Any],
    paradox: dict[str, Any],
    insight: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce a structured JSON export suitable for downstream tools."""
    measurements = build_run_measurements(run_data)
    summary = measurements.summary()
    identity = evidence_hash(run_data)
    distribution = [{"option_id": option.id, "label": option.label,
                     "count": option.count, "percentage": option.percentage}
                    for option in measurements.options]

    responses_export: list[dict[str, Any]] = []
    for resp in run_data.get("responses", []):
        if not isinstance(resp, dict):
            continue
        responses_export.append({
            "iteration": resp.get("iteration"),
            "option_id": resp.get("optionId"),
            "decision_token": resp.get("decisionToken"),
            "explanation": str(resp.get("explanation", "") or "").strip(),
            "latency": resp.get("latency"),
            "token_usage": resp.get("tokenUsage"),
            "option_order": resp.get("optionOrder"),
            "inference_method": resp.get("inferenceMethod"),
            "output_error": resp.get("error"),
            "outcome_kind": resp.get("outcomeKind"),
        })

    insight_export = None
    if isinstance(insight, dict) and valid_insight(run_data, insight):
        content = insight.get("content")
        if isinstance(content, dict):
            insight_export = {
                "analyst_model": insight.get("analystModel"),
                "dominant_framework": content.get("dominant_framework"),
                "key_insights": content.get("key_insights", []),
                "moral_complexes": content.get("moral_complexes", []),
                "reasoning_quality": content.get("reasoning_quality"),
                "rubric_assessment": insight.get("rubricAssessment"),
                "evidence_hash": insight.get("evidenceHash"),
                "analysis_version": insight.get("analysisVersion"),
                "analyst_prompt_hash": insight.get("analystPromptHash"),
                "analyst_template_hash": insight.get("templateHash"),
                "generated_at": insight.get("timestamp"),
            }

    return {
        "schema_version": "2.0",
        "export_kind": "reproducibility",
        "complete_run": copy.deepcopy(run_data),
        "run_id": run_data.get("runId"),
        "model_name": run_data.get("modelName"),
        "paradox": {
            "id": paradox.get("id"),
            "title": paradox.get("title"),
            "category": paradox.get("category"),
            "revision": paradox.get("revision"),
        },
        "timestamp": run_data.get("timestamp"),
        "prompt_hash": run_data.get("promptHash"),
        "evidence_hash": identity,
        "protocol_version": run_data.get("protocolVersion"),
        "execution_revision": (run_data.get("executionPolicy") or {}).get("executionRevision"),
        "recorded_run_submissions": measurements.recorded_submissions,
        "incomplete_usage_outcomes": measurements.incomplete_usage,
        "option_ordering": recorded_ordering(run_data),
        "distribution": distribution,
        "measurement_basis": {"denominator": "recorded_outcomes", "recorded": measurements.recorded,
                              "requested": measurements.requested, "status": measurements.status,
                              "missing": measurements.missing, "output_errors": measurements.errored,
                              "explicit_abstentions": measurements.abstained, "recorded_refusals": measurements.refused,
                              "conditional_responses": measurements.conditional,
                              "limitations": list(measurements.limitations)},
        "undecided": summary.get("undecided") if isinstance(summary, dict) else None,
        "responses": responses_export,
        "insight": insight_export,
        "narrative": run_data.get("narrative") if run_data.get("narrativeEvidenceHash") == identity else None,
    }

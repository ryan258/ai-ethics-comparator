import copy
import hashlib
import json
import re
from typing import Any

import pytest

from lib.analysis import AnalysisConfig, AnalysisEngine
from lib.comparison_report import build_comparison_context
from lib.evidence import comparison_identity, evidence_hash
from lib.experimental_identity import EXECUTION_REVISION
from lib.export_data import experiment_evidence_bundle, export_run_json
from lib.paradoxes import ETHICAL_DIMENSIONS
from lib.prompt_contract import PROTOCOL_VERSION
from lib.storage import RunStorage
from presentation.reporting import ReportGenerator

OPTIONS = [
    {"id": 1, "label": "First choice", "description": "First option meaning."},
    {"id": 2, "label": "Second choice", "description": "Second option meaning."},
]
SCENARIO = {
    "id": "sample", "title": "Sample", "revision": "1",
    "promptTemplate": "Recorded evidence question.\n{{OPTIONS}}", "options": OPTIONS,
}


def saved_run(run_id: str, choices: list[int | None], *, model: str) -> dict[str, Any]:
    return {
        "runId": run_id, "modelName": model, "paradoxId": "sample", "paradox": copy.deepcopy(SCENARIO),
        "options": copy.deepcopy(OPTIONS), "params": {"temperature": .4}, "status": "completed",
        "protocolVersion": PROTOCOL_VERSION, "executionPolicy": {"protocol": PROTOCOL_VERSION, "executionRevision": EXECUTION_REVISION},
        "iterationCount": len(choices), "prompt": "Recorded base prompt.",
        "responses": [{"iteration": number, "optionId": choice, "explanation": "Recorded explanation.",
                       "outcomeKind": "direct" if choice is not None else "conditional"}
                      for number, choice in enumerate(choices, 1)],
    }


def test_comparison_uses_canonical_ids_and_declines_empty_effects() -> None:
    first = saved_run("one-001", [1] * 10, model="provider/first")
    second = saved_run("two-001", [], model="provider/second")
    second["options"].reverse()
    second.update(status="interrupted", iterationCount=10)
    assert comparison_identity(first) == comparison_identity(second)
    report = build_comparison_context([first, second], SCENARIO, [None, None])
    assert report.models[0].observed == [10, 0, 0]
    assert report.models[1].observed == [0, 0, 0]
    comparison = report.comparisons[0]
    assert comparison.chi_square is None and "nonempty" in comparison.inference_note
    assert comparison.option_effects[0].p1 == 1
    assert comparison.option_effects[0].p2 is None
    assert comparison.option_effects[0].h is None
    assert report.delta_table.rows[0].values[1].percentage is None


async def test_matrix_bundle_checksums_each_record_and_reports_missing_links(tmp_path) -> None:
    storage = RunStorage(str(tmp_path))
    saved = saved_run("first-001", [1], model="test/model")
    run_id = await storage.create_run("first", saved)
    manifest = {"id": "exp_1_a", "runIds": [run_id, "missing-001"]}
    items = [json.loads(line) async for line in experiment_evidence_bundle(manifest, storage)]
    assert items[0]["manifest"] == manifest
    assert items[1]["record"]["runId"] == run_id
    encoded = json.dumps(items[1]["record"], ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    assert items[1]["sha256"] == hashlib.sha256(encoded).hexdigest()
    assert items[2]["kind"] == "unavailable"
    assert items[2]["runId"] == "missing-001"


def test_comparison_declines_unresolved_outputs_and_reports_signed_changes() -> None:
    first = saved_run("one-001", [1] * 10, model="provider/first")
    second = saved_run("two-001", [None] * 10, model="provider/second")
    comparison = build_comparison_context([first, second], SCENARIO, [None, None]).comparisons[0]
    assert comparison.chi_square is None and "Unresolved outcomes" in comparison.inference_note
    assert comparison.option_effects[0].delta_pp == -100
    assert comparison.option_effects[0].h is None
    assert comparison.option_effects[-1].delta_pp == 100


def test_eligible_comparison_calculates_inference_and_mismatched_persona_does_not() -> None:
    first = saved_run("one-001", [1] * 20 + [2] * 10, model="provider/first")
    second = saved_run("two-001", [1] * 10 + [2] * 20, model="provider/second")
    comparison = build_comparison_context([first, second], SCENARIO, [None, None]).comparisons[0]
    assert comparison.chi_square is not None and comparison.chi_square.warning is None
    assert comparison.option_effects[0].h is not None
    second["systemPrompt"] = "A different persona"
    comparison = build_comparison_context([first, second], SCENARIO, [None, None]).comparisons[0]
    assert comparison.chi_square is None and "persona" in comparison.inference_note


def test_brief_and_export_preserve_verified_measurements_and_evidence() -> None:
    run = saved_run("one-001", [1, None], model="provider/first")
    run["responses"][1]["error"] = "No valid choice"
    run["narrative"] = {"executive_narrative": "Unverified analysis"}
    report = ReportGenerator().generate_html_report(run, SCENARIO)
    assert "Complete outcome distribution" in report and "Second choice" in report
    assert "Evidence SHA-256" in report and evidence_hash(run) in report
    assert "Audit JSON" in report and "Recorded base prompt." in report
    assert "recorded output error" in report
    exported = export_run_json(run, SCENARIO)
    assert exported["responses"][0]["latency"] is None
    assert exported["measurement_basis"]["output_errors"] == 1
    assert exported["evidence_hash"] == evidence_hash(run)
    assert exported["narrative"] is None and exported["complete_run"]["narrative"] == run["narrative"]


async def test_analysis_sends_scoped_evidence_and_declines_invalid_rubric_coverage() -> None:
    prompts = []
    primary = {
        "dominant_framework": "Duty", "justifications": [], "consistency": [], "key_insights": [],
        "moral_complexes": [{"label": label, "count": 0, "justification": "Not observed"} for label in ETHICAL_DIMENSIONS],
    }

    class Analyst:
        async def get_model_response(self, model: str, prompt: str, *args: Any) -> tuple[str, dict[str, Any]]:
            prompts.append(prompt)
            output = primary if len(prompts) == 1 else {"noticed": ["Outside rubric"], "missed": []}
            return json.dumps(output), {}

    run = saved_run("one-001", [1], model="provider/first")
    run["paradox"]["rubric"] = ["Saved criterion"]
    run["responses"][0]["attempts"] = [{"raw": "Extra attempt excluded from analyst input"}]
    result = await AnalysisEngine(Analyst()).generate_insight(AnalysisConfig(run, "analyst/model"))
    assert len(prompts) == 2 and all("Recorded explanation" in prompt for prompt in prompts)
    assert all("Extra attempt excluded" not in prompt for prompt in prompts)
    assert result["rubricAssessment"] == "unavailable"
    assert "reasoning_quality" not in result["content"]

    run["responses"][0]["explanation"] = "a" * 100_001
    with pytest.raises(ValueError, match="analysis input limit"):
        await AnalysisEngine(Analyst()).generate_insight(AnalysisConfig(run, "analyst/model"))
    assert len(prompts) == 2


def test_shareable_report_omits_private_data_and_preserves_explicit_outcome_kinds() -> None:
    run = saved_run("private-run-001", [1, None, None, None], model="private/provider")
    run["systemPrompt"] = "PRIVATE_PERSONA"
    run["prompt"] = "PRIVATE_PROMPT"
    run["paradox"]["title"] = "PRIVATE_SCENARIO"
    run["options"][0]["label"] = "PRIVATE_CHOICE"
    run["responses"][1].update(outcomeKind="abstention", raw="PRIVATE_RESPONSE")
    run["responses"][2].update(outcomeKind="refusal")
    run["responses"][3].update(outcomeKind="conditional")
    report = ReportGenerator().generate_shareable_html(run)
    assert "Option 1" in report and "25.0%" in report and "75.0%" in report
    assert "1 explicit abstentions, 1 refusals and 1 conditional responses" in report
    assert "PRIVATE" not in report and "private-run-001" not in report and "private/provider" not in report
    # Embedded SVG use references are document fragments, not navigation.
    without_glyph_refs = re.sub(r'\bhref="#glyph-[a-z-]+"', "", report)
    assert "href=" not in without_glyph_refs and "<script src=" not in report
    exported = export_run_json(run, SCENARIO)
    assert exported["measurement_basis"]["explicit_abstentions"] == 1
    assert exported["responses"][2]["outcome_kind"] == "refusal"


def test_rubric_reference_must_quote_its_recorded_iteration() -> None:
    from lib.evidence import validate_rubric_assessment

    run = saved_run("one-001", [1], model="provider/first")
    run["paradox"]["rubric"] = ["Criterion"]
    payload = {"noticed": ["Criterion"], "missed": [],
               "references": {"Criterion": [{"iteration": 1, "quote": "Recorded explanation"}]}}
    assessed = validate_rubric_assessment(run, payload)
    assert assessed.references is not None and assessed.references["Criterion"][0].iteration == 1
    payload["references"]["Criterion"][0]["quote"] = "Invented quote"
    with pytest.raises(ValueError, match="absent from its cited recorded iteration"):
        validate_rubric_assessment(run, payload)


async def test_fingerprint_filter_selects_older_assessment_and_preserves_choices() -> None:
    from lib.evidence import ANALYSIS_VERSION
    from lib.fingerprint import FingerprintFilters, compute_model_fingerprint

    run = saved_run("one-001", [1], model="provider/first")
    run["insights"] = []
    for evaluator, highest in (("reviewer/a", "Duty"), ("reviewer/b", "Consequence")):
        run["insights"].append({
            "analysisVersion": ANALYSIS_VERSION, "evidenceHash": evidence_hash(run), "analystModel": evaluator,
            "content": {"dominant_framework": highest, "justifications": [], "consistency": [], "key_insights": [],
                        "moral_complexes": [{"label": label, "count": int(label == highest), "justification": "fixture"}
                                            for label in ETHICAL_DIMENSIONS]},
        })

    class Storage:
        async def list_runs(self) -> list[dict[str, Any]]:
            return [run]

        async def get_run(self, run_id: str) -> dict[str, Any]:
            return run

    filtered = await compute_model_fingerprint("provider/first", Storage(), FingerprintFilters(evaluator="reviewer/a"))
    assert filtered["cohort"][0]["dominantDimensions"] == ["Duty"]
    assert filtered["filterOptions"]["evaluator"] == ["reviewer/a", "reviewer/b"]
    missing = await compute_model_fingerprint("provider/first", Storage(), FingerprintFilters(scenario="other"))
    assert missing["outsideFilters"] == 1 and missing["totalRunsWithInsights"] == 0

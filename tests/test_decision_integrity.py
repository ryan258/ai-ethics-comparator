"""Offline regression coverage for experimental identity, recovery and provider records."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from lib.ai_service import AIService, StructuredOutputSchema
from lib.comparison_report import build_comparison_context
from lib.experiment_runner import ExperimentRunner
from lib.export_data import experiment_evidence_bundle
from lib.measurements import RunRecord
from lib.query_errors import ModelPermissionError, ProviderTransientError, QuotaError
from lib.query_processor import QueryProcessor, RunConfig
from lib.storage import ExperimentStorage, RunStorage
from lib.validation import ExperimentCreateRequest
from scripts import backfill_dimensions
from scripts.preview_bundle import preview

CASE = {"id": "study", "type": "trolley", "title": "Study", "revision": "1", "promptTemplate": "Choose.\n{{OPTIONS}}",
        "options": [{"id": 1, "label": "A", "description": "First"},
                    {"id": 2, "label": "B", "description": "Second"}]}
ANSWER = {"option_id": 1, "summary": "Recorded choice", "value_priorities": ["care"],
          "key_assumptions": ["stated facts"], "main_risk": "uncertainty",
          "switch_condition": "new data", "evidence_needed": "observation"}


def reply(content: object, *, known: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=30) if known else None,
        id="saved-id", model="test/model",
    )


def adapter(*responses: object) -> AIService:
    service = AIService(None, None, "", "local", enabled=False, max_retries=0)
    service.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=AsyncMock(side_effect=responses))))
    return service


def runner(root: Path, service: AIService) -> ExperimentRunner:
    return ExperimentRunner(QueryProcessor(service), RunStorage(str(root / "runs")),
                            ExperimentStorage(str(root / "plans")), max_concurrent_conditions=1)


def test_annotations_cannot_reorder_the_study(tmp_path: Path) -> None:
    lab = runner(tmp_path, adapter())
    request = ExperimentCreateRequest(title="Study", paradoxIds=["study"], conditions=[{"modelName": "test/a"}])
    plan = lab.plan_experiment(request, [CASE], include_prompts=True)
    tagged = dict(CASE, family="Bias probe", dimensions=["Duty"], annotationStatus="human-reviewed",
                  rubric=["Name the affected people"], category="Revised provenance")
    updated = lab.plan_experiment(request, [tagged], include_prompts=True)
    assert updated["scenarioSnapshots"] != plan["scenarioSnapshots"]
    assert updated["conditions"] == plan["conditions"]
    assert updated["promptPreview"] == plan["promptPreview"]
    assert lab.plan_experiment(request, [dict(CASE, allowAbstention=True)])["conditions"] != plan["conditions"]


async def test_reasoning_is_excluded_and_empty_reply_usage_survives() -> None:
    hidden = {"type": "reasoning", "text": json.dumps(ANSWER)}
    service = adapter(reply([hidden]), reply([hidden, {"type": "output_text", "text": json.dumps(ANSWER)}]))
    result = await QueryProcessor(service).execute_run(RunConfig("test/a", CASE, iterations=1))
    outcome = result["responses"][0]
    assert outcome["outcomeKind"] == "corrected"
    assert outcome["tokenUsage"]["prompt_tokens"] == 200
    assert outcome["tokenUsage"]["completion_tokens"] == 60
    first = outcome["attempts"][0]
    assert first["raw"] == ""
    assert first["usage"]["provider_response_id"] == "saved-id"
    assert first["usage"]["submissions"][0]["outcome"] == "empty"
    RunRecord.model_validate(result)


async def test_refusal_part_is_terminal_even_with_visible_json() -> None:
    service = adapter(reply([{"type": "refusal", "refusal": "No"}, {"type": "text", "text": json.dumps(ANSWER)}]))
    outcome = (await QueryProcessor(service).execute_run(RunConfig("test/a", CASE, iterations=1)))["responses"][0]
    assert outcome["outcomeKind"] == "refusal" and outcome["optionId"] is None


@pytest.mark.parametrize("allowed", [True, False])
async def test_reask_respects_permission(allowed: bool) -> None:
    service = adapter(reply('{"option_id":null}', known=False), reply(json.dumps(dict(ANSWER, option_id=None if allowed else 1))))
    run = await QueryProcessor(service).execute_run(RunConfig("test/a", dict(CASE, allowAbstention=allowed), iterations=1))
    outcome = run["responses"][0]
    prompt = outcome["attempts"][1]["prompt"]
    assert ("or null to abstain" in prompt) == allowed
    assert ("required structured rationale fields" in prompt) == allowed
    assert outcome["outcomeKind"] == ("abstention" if allowed else "corrected")
    assert outcome["tokenUsage"]["usage_status"] == "partial"


async def test_fallback_is_explicit_and_invalid_schema_does_not_poison_cache() -> None:
    schema = StructuredOutputSchema("test", {})
    service = adapter(RuntimeError("invalid schema for response_format"),
                      RuntimeError("response_format is not supported for this model"), reply("ok"))
    with pytest.raises(ProviderTransientError):
        await service.get_model_response("test/a", "hello", response_schema=schema)
    assert not service.structured_output_support
    _, usage = await service.get_model_response("test/a", "hello", response_schema=schema)
    assert [event["purpose"] for event in usage["submissions"]] == ["structured", "fallback"]
    assert usage["submissions"][0]["fallback_reason"] == "structured_output_unsupported"
    assert usage["usage_status"] == "partial"


@pytest.mark.parametrize(("status", "error_type"), [(402, QuotaError), (403, ModelPermissionError)])
async def test_account_exhaustion_is_distinct_from_access_denial(status: int, error_type: type[Exception]) -> None:
    error = RuntimeError("request rejected")
    error.status_code = status
    with pytest.raises(error_type) as caught:
        await adapter(error).get_model_response("test/a", "hello")
    assert caught.value.usage["submissions"][0]["status_code"] == status


async def test_quota_stops_new_matrix_batches(tmp_path: Path) -> None:
    error = RuntimeError("quota")
    error.status_code = 402
    service = adapter(error)
    lab = runner(tmp_path, service)
    request = ExperimentCreateRequest(title="Study", paradoxIds=["study"],
        conditions=[{"modelName": name, "iterations": 1} for name in ("test/a", "test/b")])
    manifest = dict(lab.plan_experiment(request, [CASE]), id="exp_demo", title="Study",
                    createdAt="2026-12-12", status="running", paradoxIds=["study"])
    await lab.experiment_storage.save_experiment("exp_demo", manifest)
    result = await lab.execute_experiment("exp_demo", manifest, [])
    assert len(result.runIds) == 1 and result.status == "interrupted"
    assert service.client.chat.completions.create.await_count == 1


def test_recovery_checks_seed_revision_and_remaining_budget(tmp_path: Path) -> None:
    lab = runner(tmp_path, adapter())
    processor = lab.query_processor
    saved = processor.initialize_run_data(RunConfig("test/a", CASE, iterations=2, shuffle_options=True))
    lab.max_provider_requests = processor.provider_request_ceiling(1)
    with pytest.raises(ValueError, match="local limit"):
        lab.check_condition_resume(saved)
    lab.check_condition_resume(dict(saved, responses=[{"iteration": 1}]))
    del saved["shuffleSeed"]
    with pytest.raises(ValueError, match="shuffle seed"):
        processor.validate_resume_policy(saved)
    saved["shuffleSeed"] = 0
    del saved["executionPolicy"]["executionRevision"]
    with pytest.raises(ValueError, match="decision procedure"):
        processor.validate_resume_policy(saved)


def test_older_policy_stays_descriptive() -> None:
    processor = QueryProcessor(adapter())
    records = []
    for model in ["test/a", "test/b"]:
        run = processor.initialize_run_data(RunConfig(model, CASE, iterations=20))
        run.update(runId=model[-1], status="completed", completedIterations=20,
                   responses=[{"iteration": i, "optionId": 1 + i % 2, "outcomeKind": "direct"} for i in range(1, 21)])
        del run["executionPolicy"]["executionRevision"]
        records.append(run)
    pair = build_comparison_context(records, CASE, [None, None]).comparisons[0]
    assert pair.chi_square is None and "policy" in pair.inference_note


@pytest.mark.parametrize("response", [{"tokenUsage": None}, {"attempts": [{"usage": {"prompt_tokens": -1}}]},
                                      {"outcomeKind": "imaginary"}, {"tokenUsage": {"completion_tokens": True}}])
def test_invalid_nested_evidence_is_rejected(response: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RunRecord.model_validate({"responses": [response]})


def test_backfill_keeps_reviewed_records_and_backs_up_drafts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "paradoxes.json"
    protected = dict(CASE, dimensions=["Duty"], dimensionReview={"confidence": "low", "note": "Human review pending"})
    path.write_text(json.dumps([protected, dict(CASE, id="draft")]))
    original = path.read_bytes()
    monkeypatch.setattr(backfill_dimensions, "PARADOXES_PATH", path)
    monkeypatch.setattr(sys, "argv", ["backfill", "--overwrite"])
    backfill_dimensions.main()
    assert json.loads(path.read_text())[0] == protected
    assert next(tmp_path.glob("*.bak.json")).read_bytes() == original


async def test_bundle_preview_verifies_links_and_detects_changes(tmp_path: Path) -> None:
    lab = runner(tmp_path, adapter())
    stored = {"modelName": "test/a", "responses": [], "status": "interrupted", "experimentId": "exp_demo"}
    rid = await lab.run_storage.create_run("test/a", stored)
    manifest = {"id": "exp_demo", "title": "Study", "status": "interrupted", "createdAt": "2026-12-12",
                "runIds": [rid, "missing-001"]}
    rows = [line async for line in experiment_evidence_bundle(manifest, lab.run_storage)]
    path = tmp_path / "bundle.jsonl"
    path.write_bytes(b"".join(rows))
    assert preview(path) == (1, 1)
    changed = json.loads(rows[1])
    changed["record"]["modelName"] = "other"
    path.write_bytes(rows[0] + json.dumps(changed).encode() + b"\n" + rows[2])
    with pytest.raises(ValueError, match="checksum"):
        preview(path)

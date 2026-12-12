"""December review fixes: provider retry/deadline, reasoning text, re-ask notices, parsing, analyst template."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lib.ai_service import AIService
from lib.analysis import AnalysisConfig, AnalysisEngine
from lib.paradoxes import ETHICAL_DIMENSIONS
from lib.query_errors import InvalidModelOutputError
from lib.query_processor import (
    QueryProcessor,
    RunConfig,
    _coerce_option_id,
    aggregate_trolley_stats,
)

GOOD = json.dumps({"option_id": 1, "summary": "Recorded choice", "value_priorities": ["care"],
                   "key_assumptions": ["stated facts"], "main_risk": "uncertainty",
                   "switch_condition": "new data", "evidence_needed": "observation"})
PDX = {"id": "review", "title": "Review", "type": "trolley", "promptTemplate": "Recorded scenario\n{{OPTIONS}}",
       "options": [{"id": 1, "label": "A", "description": "First"}, {"id": 2, "label": "B", "description": "Second"}]}


def _reply(content: object = GOOD, reasoning: object = None, finish_reason: str = "stop") -> SimpleNamespace:
    message = SimpleNamespace(content=content, refusal=None, reasoning=reasoning)
    return SimpleNamespace(id="r", model="m", usage=None,
                           choices=[SimpleNamespace(message=message, finish_reason=finish_reason)])


async def test_attempt_timeout_retries_and_backoff_releases_the_shared_slot() -> None:
    service = AIService("test-key", "http://localhost:1", "http://localhost", "test",
                        concurrency_limit=1, request_timeout=.03, max_retries=1)
    service._backoff_delay = lambda attempt: .2  # type: ignore[method-assign]
    calls = 0
    async def first_hangs(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.Event().wait()
        return _reply()
    service.client.chat.completions.create = first_hangs
    try:
        task = asyncio.create_task(service.get_model_response("test/model", "prompt"))
        await asyncio.sleep(.1)  # First attempt timed out; now inside the backoff.
        assert calls == 1 and not service.semaphore.locked()
        text, usage = await task
        assert text == GOOD and calls == 2 and usage["transport_retries"] == 1
    finally:
        await service.close()


async def test_reasoning_only_reply_is_never_returned_as_the_answer() -> None:
    service = AIService("test-key", "http://localhost:1", "http://localhost", "test", max_retries=0)
    async def reasoning_only(**kwargs):
        return _reply(content=None, reasoning="Weighing {1} against {2}... {\"option_id\": 1}", finish_reason="length")
    service.client.chat.completions.create = reasoning_only
    try:
        with pytest.raises(InvalidModelOutputError, match="max_tokens"):
            await service.get_model_response("test/model", "prompt")
    finally:
        await service.close()


async def test_schema_violation_gets_the_contract_notice_not_the_rationale_notice() -> None:
    prompts: list[str] = []
    class AI:
        async def get_model_response(self, model: str, prompt: str, *args: object, **kwargs: object):
            prompts.append(prompt)
            return ('{"option_id":1,"arbitrary":"fields"}' if len(prompts) == 1 else GOOD), {}
    run = await QueryProcessor(AI(), concurrency_limit=1, max_reasks_per_iteration=1).execute_run(  # type: ignore[arg-type]
        RunConfig(modelName="test/model", paradox=PDX, iterations=1))
    assert run["responses"][0]["optionId"] == 1
    assert "did not match the required JSON contract" in prompts[1]
    assert "required structured rationale fields" not in prompts[1]


def test_non_ascii_digits_do_not_crash_choice_parsing() -> None:
    assert _coerce_option_id("²", 2) is None
    assert _coerce_option_id(" 2 ", 2) == 2
    summary = aggregate_trolley_stats([{"optionId": "²"}, {"optionId": "1"}], 2)
    assert summary["undecided"]["count"] == 1 and summary["options"][0]["count"] == 1


async def test_analyst_template_keeps_stray_dollar_text_literal(tmp_path: Path) -> None:
    template = tmp_path / "analysis_prompt.txt"
    template.write_text("Budget is $5 per $unit.\n$data")
    prompts: list[str] = []
    primary = {"dominant_framework": "Duty", "justifications": [], "consistency": [], "key_insights": [],
               "moral_complexes": [{"label": label, "count": 0, "justification": "Not observed"}
                                   for label in ETHICAL_DIMENSIONS]}
    class Analyst:
        async def get_model_response(self, model: str, prompt: str, *args: object, **kwargs: object):
            prompts.append(prompt)
            return json.dumps(primary), {}
    run = {"runId": "review-001", "modelName": "test/model", "paradoxId": "review", "paradox": PDX,
           "options": PDX["options"], "iterationCount": 1, "status": "completed",
           "responses": [{"iteration": 1, "optionId": 1, "explanation": "care", "raw": "care"}]}
    await AnalysisEngine(Analyst(), prompt_template_path=template).generate_insight(  # type: ignore[arg-type]
        AnalysisConfig(run, "analyst/model"))
    assert prompts[0].startswith("Budget is $5 per $unit.")

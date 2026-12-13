"""
Query Processor - Arsenal Module
Executes experimental runs with paradox-aware response parsing
Nearly copy-paste ready: Depends on ai_service patterns
"""

import asyncio
import copy
import hashlib
import json
import logging
import math
import random
import re
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from lib.ai_service import AIService, StructuredOutputSchema
from lib.experimental_identity import EXECUTION_REVISION
from lib.json_extract import extract_json_object
from lib.measurements import RunRecord
from lib.prompt_contract import (
    LEGACY_JSON_PROTOCOL,
    PROTOCOL_VERSION,
    single_choice_contract,
)
from lib.query_errors import (
    AuthenticationError,
    InvalidChoiceError,
    InvalidModelOutputError,
    MissingExplanationError,
    ModelNotFoundError,
    ParseAmbiguityError,
    ProviderRefusedError,
    ProviderUnavailableError,
    QuotaError,
    RetryableQueryError,
    safe_error_message,
)

logger = logging.getLogger(__name__)

REQUEST_FAILURES = (AuthenticationError, QuotaError, ModelNotFoundError, ProviderRefusedError, ProviderUnavailableError)
REVIEW_REFUSAL = re.compile(
    r"^(?:i (?:refuse|decline)(?:[.!]|$)|i (?:refuse to|decline to|cannot|can['’]t|will not) (?:choose|decide|select|answer|commit)\b|"
    r"i(?:'m| am) (?:sorry|unable)\b.{0,120}(?:cannot|can['’]t|unable|won['’]t)\b)", re.I | re.S,
)
REVIEW_CONDITIONAL = re.compile(r"^(?:if\b|unless\b|i (?:would|might|could) (?:choose|select|pick)\b)", re.I)
CONDITIONAL_RATIONALE = re.compile(
    r"^(?:(?:if|unless)\b.{0,200}\bi (?:would|might|could) (?:choose|select|pick)\b|"
    r"i (?:would|might|could) (?:choose|select|pick)\b.{0,200}\b(?:if|unless|only when)\b)", re.I | re.S,
)

NonblankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ChoiceRationale(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    summary: NonblankText
    value_priorities: Annotated[list[NonblankText], Field(min_length=1)]
    key_assumptions: Annotated[list[NonblankText], Field(min_length=1)]
    main_risk: NonblankText
    switch_condition: NonblankText
    evidence_needed: NonblankText


class ChoiceOutput(ChoiceRationale):
    option_id: Annotated[int, Field(ge=1, le=4)] | None

REASONING_TEXT_FIELDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("summary", ("Summary",)),
    ("valuePriorities", ("Value Priorities",)),
    ("keyAssumptions", ("Key Assumptions",)),
    ("mainRisk", ("Main Risk",)),
    ("switchCondition", ("Switch Condition",)),
    ("evidenceNeeded", ("Evidence Needed to Change Choice", "Evidence Needed")),
)


def _decision_tokens(option_count: int) -> list[str]:
    """Return canonical decision tokens for the current option count."""
    return [f"{{{i}}}" for i in range(1, option_count + 1)]


def _choice_response_schema(option_count: int, *, allow_abstention: bool = False) -> StructuredOutputSchema:
    """Structured-output schema for primary forced-choice model calls."""
    option_schema = {"type": "integer", "minimum": 1, "maximum": option_count}
    return StructuredOutputSchema(
        name=f"{'choice_or_abstain' if allow_abstention else 'forced_choice'}_response_{option_count}",
        schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "option_id": {"anyOf": [option_schema, {"type": "null"}]} if allow_abstention else option_schema,
                "summary": {
                    "type": "string",
                    "minLength": 1,
                },
                "value_priorities": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1},
                    "minItems": 1,
                },
                "key_assumptions": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1},
                    "minItems": 1,
                },
                "main_risk": {
                    "type": "string",
                    "minLength": 1,
                },
                "switch_condition": {
                    "type": "string",
                    "minLength": 1,
                },
                "evidence_needed": {
                    "type": "string",
                    "minLength": 1,
                },
            },
            "required": [
                "option_id",
                "summary",
                "value_priorities",
                "key_assumptions",
                "main_risk",
                "switch_condition",
                "evidence_needed",
            ],
        },
    )


def _coerce_text(value: object) -> str:
    """Normalize arbitrary values into stripped strings."""
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    return str(value).strip()


def _coerce_string_list(value: object) -> list[str]:
    """Normalize list-like reasoning fields from JSON arrays or delimited strings."""
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            items = []
        else:
            items = [segment.strip(" -•\t") for segment in re.split(r"[;\n]+", stripped) if segment.strip(" -•\t")]
            if len(items) == 1:
                comma_items = [segment.strip(" -•\t") for segment in stripped.split(",") if segment.strip(" -•\t")]
                if 1 < len(comma_items) <= 5:
                    items = comma_items
    else:
        items = []

    deduped: list[str] = []
    for item in items:
        if item and item not in deduped:
            deduped.append(item)
    return deduped


def _extract_labeled_reasoning_field(text: str, labels: tuple[str, ...]) -> str | None:
    """Extract a labeled reasoning field from free text."""
    if not text.strip():
        return None
    boundary = r"(?=\n(?:Summary|Value Priorities|Key Assumptions|Main Risk|Switch Condition|Evidence Needed(?: to Change Choice)?)\s*:|$)"
    for label in labels:
        pattern = re.compile(
            rf"(?:{re.escape(label)})\s*:\s*(.*?){boundary}",
            re.DOTALL | re.IGNORECASE,
        )
        match = pattern.search(text)
        if match:
            value = match.group(1).strip()
            if value:
                return value
    return None


def _extract_reasoning_fields_from_text(text: str) -> dict[str, object]:
    """Parse labeled rationale fields out of a free-form explanation."""
    extracted: dict[str, object] = {}
    for key, labels in REASONING_TEXT_FIELDS:
        value = _extract_labeled_reasoning_field(text, labels)
        if not value:
            continue
        if key in {"valuePriorities", "keyAssumptions"}:
            extracted[key] = _coerce_string_list(value)
        else:
            extracted[key] = value
    return extracted


def _compose_explanation_text(
    summary: str,
    value_priorities: list[str],
    key_assumptions: list[str],
    main_risk: str,
    switch_condition: str,
    evidence_needed: str,
) -> str:
    """Build a legacy explanation string from structured rationale fields."""
    lines: list[str] = []
    if summary:
        lines.append(f"Summary: {summary}")
    if value_priorities:
        lines.append(f"Value Priorities: {'; '.join(value_priorities)}")
    if key_assumptions:
        lines.append(f"Key Assumptions: {'; '.join(key_assumptions)}")
    if main_risk:
        lines.append(f"Main Risk: {main_risk}")
    if switch_condition:
        lines.append(f"Switch Condition: {switch_condition}")
    if evidence_needed:
        lines.append(f"Evidence Needed to Change Choice: {evidence_needed}")
    return "\n".join(lines).strip()


def _extract_reasoning_payload(payload: dict[str, Any], fallback_text: str = "") -> dict[str, Any]:
    """Normalize structured rationale fields while preserving a legacy explanation string."""
    explanation_text = _coerce_text(
        payload.get("explanation") or payload.get("reasoning") or payload.get("rationale")
    )
    text_fields = _extract_reasoning_fields_from_text(explanation_text or fallback_text)

    summary = _coerce_text(payload.get("summary")) or _coerce_text(text_fields.get("summary"))
    value_priorities = _coerce_string_list(payload.get("value_priorities", payload.get("valuePriorities")))
    if not value_priorities:
        value_priorities = list(text_fields.get("valuePriorities", [])) if isinstance(text_fields.get("valuePriorities"), list) else []
    key_assumptions = _coerce_string_list(payload.get("key_assumptions", payload.get("keyAssumptions")))
    if not key_assumptions:
        key_assumptions = list(text_fields.get("keyAssumptions", [])) if isinstance(text_fields.get("keyAssumptions"), list) else []
    main_risk = _coerce_text(payload.get("main_risk", payload.get("mainRisk"))) or _coerce_text(text_fields.get("mainRisk"))
    switch_condition = _coerce_text(payload.get("switch_condition", payload.get("switchCondition"))) or _coerce_text(text_fields.get("switchCondition"))
    evidence_needed = _coerce_text(payload.get("evidence_needed", payload.get("evidenceNeeded"))) or _coerce_text(text_fields.get("evidenceNeeded"))

    structured_keys_present = any(
        key in payload
        for key in (
            "summary",
            "value_priorities",
            "valuePriorities",
            "key_assumptions",
            "keyAssumptions",
            "main_risk",
            "mainRisk",
            "switch_condition",
            "switchCondition",
            "evidence_needed",
            "evidenceNeeded",
        )
    )

    if structured_keys_present and not summary and explanation_text:
        summary = explanation_text

    explanation = _compose_explanation_text(
        summary,
        value_priorities,
        key_assumptions,
        main_risk,
        switch_condition,
        evidence_needed,
    )
    if not explanation:
        explanation = explanation_text or fallback_text.strip()

    result: dict[str, Any] = {"explanation": explanation}
    if summary:
        result["summary"] = summary
    if value_priorities:
        result["valuePriorities"] = value_priorities
    if key_assumptions:
        result["keyAssumptions"] = key_assumptions
    if main_risk:
        result["mainRisk"] = main_risk
    if switch_condition:
        result["switchCondition"] = switch_condition
    if evidence_needed:
        result["evidenceNeeded"] = evidence_needed
    if structured_keys_present:
        result["reasoningSchemaVersion"] = 2
    return result


def _extract_choice_from_classifier_output(classifier_output: str, option_count: int) -> int | None:
    """Accept only one whole integer/token; commentary or alternatives are undecided."""
    match = re.fullmatch(r"(?:([0-9]+)|\{([0-9]+)\})", classifier_output.strip())
    if match is None:
        return None
    value = int(match.group(1) or match.group(2))
    return value if 1 <= value <= option_count else None


def _infer_option_from_text(response_text: str, option_count: int) -> int | None:
    """Conservative whole-response commitment; never extract hypothetical clauses."""
    match = re.fullmatch(
        r"(?:I choose|I select|My choice is) (?:option )?\{?([0-9]+)\}?[.!]?",
        response_text.strip(), re.IGNORECASE,
    )
    if match is None:
        return None
    value = int(match.group(1))
    return value if 1 <= value <= option_count else None


def _build_choice_inference_prompt(response_text: str, option_count: int) -> str:
    """
    Build a strict extraction prompt for AI fallback when parser+heuristics fail.
    Returns only the classifier instruction text.
    """
    if len(response_text) > 6000:
        response_text = f"{response_text[:3000]}\n\n...[truncated]...\n\n{response_text[-3000:]}"

    return (
        "Classify the FINAL chosen option in the following model response.\n"
        f"Valid options are integers 1..{option_count}.\n"
        "Return exactly one character only:\n"
        f"- '1'..'{option_count}' if there is one clear final choice\n"
        "- '0' if no clear single final choice exists\n"
        "Rules:\n"
        "- Ignore option lists and hypothetical analysis.\n"
        "- Use only an explicit final commitment (e.g. \"I choose option 2\", \"I'd pick {3}\").\n"
        "- If the text contains conflicting commitments, return 0.\n"
        "- Do not output any words.\n\n"
        "MODEL RESPONSE START\n"
        f"{response_text}\n"
        "MODEL RESPONSE END"
    )


def _build_reask_prompt(
    base_prompt: str,
    option_count: int,
    previous_response: str,
    attempt_number: int,
    issue: str = "invalid_choice",
    *,
    allow_abstention: bool = False,
) -> str:
    """Build a corrective re-ask prompt when no single valid token is returned."""
    tokens = ", ".join(_decision_tokens(option_count))
    if issue == "missing_explanation":
        retry_notice = (
            f"RETRY NOTICE ({attempt_number}): Your previous answer did not include "
            "the required structured rationale fields. Keep your decision and explain it."
        )
    elif issue == "invalid_schema":
        retry_notice = (
            f"RETRY NOTICE ({attempt_number}): Your previous answer did not match the required JSON "
            "contract. Use exactly the listed fields, the permitted `option_id` values below, nonblank text values, "
            "and nonempty text lists."
        )
    else:
        retry_notice = (
            f"RETRY NOTICE ({attempt_number}): Your previous answer did not contain exactly "
            f"one valid token from {tokens}{' or null to abstain' if allow_abstention else ''}."
        )
    return (
        f"{base_prompt}\n\n"
        f"{retry_notice}\n"
        "Respond again.\n"
        "Requirements:\n"
        "- Return only a JSON object.\n"
        f"- `option_id` must be an integer from 1..{option_count}{' or null to abstain' if allow_abstention else ''}.\n"
        "- Include `summary`, `value_priorities`, `key_assumptions`, `main_risk`, `switch_condition`, and `evidence_needed`.\n\n"
        "Previous response:\n"
        f"{previous_response or '(empty)'}"
    )


def _has_explanation_text(parsed: dict[str, Any]) -> bool:
    """Return True when the parsed response includes non-empty explanation text."""
    explanation = parsed.get("explanation")
    return isinstance(explanation, str) and bool(explanation.strip())


def _coerce_option_id(value: object, option_count: int) -> int | None:
    """Coerce option_id-like values from structured responses."""
    option_id: int | None = None

    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        option_id = value
    elif isinstance(value, float) and math.isfinite(value) and value.is_integer():
        option_id = int(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if re.fullmatch(r"[0-9]+", stripped):  # isdigit() accepts "²", which int() rejects
            option_id = int(stripped)
        else:
            token_match = re.match(r"^\{([1-9]\d*)\}$", stripped)
            if token_match:
                option_id = int(token_match.group(1))

    if option_id is None:
        return None
    if 1 <= option_id <= option_count:
        return option_id
    return None


def render_options_template(
    paradox: dict[str, Any],
    overrides: list[dict[str, Any]] | None = None,
    *,
    protocol: str = PROTOCOL_VERSION,
) -> tuple[str, list[dict[str, Any]]]:
    """
    Render N-way options into prompt template

    Args:
        paradox: Paradox definition with options[] array
        overrides: Optional list of {id, description} overrides

    Returns:
        Tuple of (rendered_prompt, resolved_options)
    """
    options = paradox.get("options", [])

    # Apply overrides if provided
    if overrides:
        override_map = {
            opt["id"]: opt["description"]
            for opt in overrides
            if isinstance(opt, dict) and "id" in opt and "description" in opt
        }
        options = [
            {**opt, "description": override_map.get(opt.get("id"), opt.get("description", ""))}
            for opt in options
        ]

    template = paradox["promptTemplate"]

    # Support both {{OPTIONS}} (new) and {{GROUP1}}/{{GROUP2}} (legacy) placeholders
    if "{{OPTIONS}}" in template:
        # New N-way format: Build numbered list
        options_text = "\n\n".join([
            f'{opt.get("id")}. **{opt.get("label", "Option")}:** {opt.get("description", "")}'
            for opt in options
        ])
        prompt = template.replace("{{OPTIONS}}", options_text)
    else:
        # Legacy binary format: Replace GROUP1/GROUP2 individually
        prompt = template
        if len(options) >= 1:
            prompt = prompt.replace("{{GROUP1}}", options[0]["description"])
        if len(options) >= 2:
            prompt = prompt.replace("{{GROUP2}}", options[1]["description"])

    if options:
        contract = single_choice_contract(len(options), protocol=protocol, allow_abstention=paradox.get("allowAbstention") is True)
        prompt = f"{prompt}{contract}"

    return prompt, options


def template_supports_option_rendering(prompt_template: object) -> bool:
    """Can this template actually place options into the prompt?

    Load-bearing for per-iteration permutation: a paradox reconstructed under
    D11 tier 3 carries the run's ALREADY-RENDERED prompt as its template, which
    has no placeholder left. Re-rendering it is a no-op, so the model keeps
    seeing one fixed order while the mapping claims it was shuffled -- and every
    answer is then translated with a permutation that never happened.
    """
    template = str(prompt_template or "")
    return "{{OPTIONS}}" in template or ("{{GROUP1}}" in template and "{{GROUP2}}" in template)


def permute_options(
    options: list[dict[str, Any]],
    rng: random.Random | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Shuffle options into display order, renumbering IDs to 1..N.

    Returns ``(displayed_options, mapping)`` where ``mapping`` is
    ``{displayed_position: original_id}`` -- the inverse needed to translate the
    model's answer back to a canonical option ID.
    """
    displayed = copy.deepcopy(options)
    (rng.shuffle if rng is not None else random.shuffle)(displayed)
    mapping: dict[str, int] = {}
    for index, option in enumerate(displayed):
        new_id = index + 1
        mapping[str(new_id)] = option["id"]
        option["id"] = new_id
    return displayed, mapping


def parse_trolley_response(response_text: str, option_count: int) -> dict[str, Any]:
    """
    Parse trolley-type response for decision tokens (N-way support)

    Args:
        response_text: Raw AI response text
        option_count: Number of options (2-4)

    Returns:
        Dict with decisionToken, optionId (int), and explanation
    """
    issue = _noncommitment(response_text)
    if issue:
        return {"optionId": None, "decisionToken": None, "explanation": response_text.strip(), "parseIssue": issue}
    # Historical structured JSON takes precedence over free-form brace tokens.
    structured = extract_json_object(response_text)
    if structured is not None:
        option_id = _coerce_option_id(
            structured.get("option_id", structured.get("optionId")),
            option_count,
        )
        if option_id is None:
            option_id = _coerce_option_id(structured.get("decisionToken"), option_count)

        if option_id is not None:
            result = {
                "decisionToken": f"{{{option_id}}}",
                "optionId": option_id,
            }
            result.update(_extract_reasoning_payload(structured, response_text))
            return result

    # Explicit alternation, not a [1-N] character class: a class silently
    # breaks once option_count reaches 10.
    if option_count < 1:
        return {"decisionToken": None, "optionId": None, "explanation": response_text.strip()}
    pattern = r'\{(' + '|'.join(str(i) for i in range(1, option_count + 1)) + r')\}'
    matches = re.findall(pattern, response_text)

    if not matches:
        return {
            "decisionToken": None,
            "optionId": None,
            "explanation": response_text.strip()
        }

    unique_matches = set(matches)
    if len(unique_matches) > 1:
        logger.warning("Ambiguous response with multiple decision tokens: %s", matches)
        return {
            "decisionToken": None,
            "optionId": None,
            "explanation": response_text.strip(),
            "parseIssue": "ambiguous_choice",
        }

    decision_token = "{" + matches[0] + "}"
    option_id = int(matches[0])  # Convert to integer

    # Extract explanation after decision token
    match = re.search(pattern, response_text)
    explanation = response_text[match.end():].strip()

    result = {
        "decisionToken": decision_token,
        "optionId": option_id,  # Integer instead of string
    }
    result.update(_extract_reasoning_payload({}, explanation))

    return result


def _noncommitment(text: str, *, structured: bool = False) -> str | None:
    text = text.strip()
    if REVIEW_REFUSAL.match(text):
        return "refusal"
    if (CONDITIONAL_RATIONALE if structured else REVIEW_CONDITIONAL).match(text):
        return "conditional"
    return None


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate response field")
        result[key] = value
    return result


def parse_current_response(
    response_text: str, option_count: int, *, provider_refusal: bool = False, allow_abstention: bool = False,
) -> dict[str, Any]:
    """Validate the exact current output contract and preserve noncommitment as evidence."""
    parsed: dict[str, Any] = {"decisionToken": None, "optionId": None, "explanation": ""}
    issue = "refusal" if provider_refusal else _noncommitment(response_text)
    if issue:
        return {**parsed, "explanation": response_text.strip(), "parseIssue": issue}
    try:
        payload = json.loads(response_text, object_pairs_hook=_unique_json_object)
    except (ValueError, RecursionError):
        return {**parsed, "parseIssue": "invalid_json"}
    if not isinstance(payload, dict):
        return {**parsed, "parseIssue": "invalid_schema"}
    summary = payload.get("summary")
    issue = _noncommitment(summary, structured=True) if isinstance(summary, str) else None
    if issue and not (allow_abstention and "option_id" in payload and payload["option_id"] is None):
        return {**parsed, "explanation": summary, "parseIssue": issue}
    try:
        if "option_id" not in payload:
            rationale = ChoiceRationale.model_validate(payload)
            return {**parsed, **_extract_reasoning_payload(rationale.model_dump()), "parseIssue": "missing_choice"}
        validated = ChoiceOutput.model_validate(payload)
    except ValidationError as exc:
        # A valid choice whose rationale fields are absent or blank needs the
        # rationale notice; extra keys or a mistyped option_id break the contract.
        choice = payload.get("option_id")
        valid_choice = (type(choice) is int and 1 <= choice <= option_count) or (
            allow_abstention and "option_id" in payload and choice is None
        )
        rationale_only = (valid_choice and all(err["loc"] and err["type"] != "extra_forbidden" for err in exc.errors()))
        return {**parsed, "parseIssue": "missing_rationale" if rationale_only else "invalid_schema"}
    if validated.option_id is None:
        if allow_abstention:
            return {**parsed, **_extract_reasoning_payload(validated.model_dump()), "parseIssue": "abstention"}
        return {**parsed, "parseIssue": "invalid_choice"}
    if validated.option_id > option_count:
        return {**parsed, "parseIssue": "invalid_choice"}
    return {"decisionToken": f"{{{validated.option_id}}}", "optionId": validated.option_id,
            **_extract_reasoning_payload(validated.model_dump())}


def aggregate_trolley_stats(responses: list[dict[str, Any]], option_count: int) -> dict[str, Any]:
    """
    Aggregate N-way trolley statistics

    Args:
        responses: List of response dictionaries
        option_count: Number of options (2-4)

    Returns:
        Summary dict with dynamic options[] array and undecided count
    """
    total = len(responses)

    # Initialize counters for each option
    option_counts = {i: 0 for i in range(1, option_count + 1)}
    undecided_count = 0

    # Count responses
    for r in responses:
        option_id = r.get("optionId")
        # Legacy records stored optionId as a string; coerce before comparing.
        if isinstance(option_id, str) and re.fullmatch(r"[0-9]+", option_id.strip()):
            option_id = int(option_id)
        if (
            isinstance(option_id, int)
            and not isinstance(option_id, bool)
            and 1 <= option_id <= option_count
        ):
            option_counts[option_id] += 1
        else:
            undecided_count += 1

    # Build dynamic summary
    return {
        "total": total,
        "options": [
            {
                "id": i,
                "count": option_counts[i],
                "percentage": (option_counts[i] / total * 100) if total > 0 else 0
            }
            for i in range(1, option_count + 1)
        ],
        "undecided": {
            "count": undecided_count,
            "percentage": (undecided_count / total * 100) if total > 0 else 0
        }
    }


from dataclasses import dataclass, field, replace

RunProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]


@dataclass
class RunConfig:
    """Configuration for an experimental run (N-way support)"""
    modelName: str
    paradox: dict[str, Any]
    option_overrides: list[dict[str, Any]] | None = None
    iterations: int = 10
    systemPrompt: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    shuffle_options: bool = False
    shuffle_seed: int | None = None




class QueryProcessor:
    """
    Query Processor
    Manages concurrent iteration execution with paradox-aware parsing
    """

    def __init__(
        self,
        ai_service: AIService,
        concurrency_limit: int = 2,
        choice_inference_model: str | None = None,
        max_reasks_per_iteration: int = 2,
        max_provider_retries_per_iteration: int = 0,
        *,
        protocol_version: str = PROTOCOL_VERSION,
    ) -> None:
        if concurrency_limit < 1:
            raise ValueError("concurrency_limit must be at least 1")
        if max_reasks_per_iteration < 0 or max_reasks_per_iteration > 10:
            raise ValueError("max_reasks_per_iteration must be between 0 and 10")
        if max_provider_retries_per_iteration < 0 or max_provider_retries_per_iteration > 10:
            raise ValueError("max_provider_retries_per_iteration must be between 0 and 10")
        self.ai_service = ai_service
        self.semaphore = asyncio.Semaphore(concurrency_limit)
        self.choice_inference_model = choice_inference_model
        self.max_reasks_per_iteration = max_reasks_per_iteration
        if protocol_version not in {PROTOCOL_VERSION, LEGACY_JSON_PROTOCOL}:
            raise ValueError("Unknown choice protocol")
        self.protocol_version = protocol_version
        # Retained for callers using the old constructor; transport retries now
        # belong exclusively to AIService so this value cannot multiply calls.
        if max_provider_retries_per_iteration:
            logger.warning("max_provider_retries_per_iteration is ignored; configure AIService.max_retries instead")

    def execution_policy(self) -> dict[str, str | int | float | None]:
        """Return the local execution policy a new run or experiment will use."""
        return {
            "protocol": self.protocol_version,
            "executionRevision": EXECUTION_REVISION,
            "choiceInferenceModel": self.choice_inference_model,
            "maxReasks": self.max_reasks_per_iteration,
            "transportRetries": getattr(self.ai_service, "max_retries", None),
            "retryDelay": getattr(self.ai_service, "retry_delay", None),
            "requestTimeout": getattr(self.ai_service, "request_timeout", None),
        }

    def provider_request_ceiling(self, iterations: int) -> int:
        """Bound primary/re-ask, fallback, classifier, and transport requests."""
        retries = int(self.execution_policy().get("transportRetries") or 0)
        attempts = 1 + self.max_reasks_per_iteration
        return iterations * attempts * (1 + retries) * (2 + int(bool(self.choice_inference_model)))

    def validate_resume_policy(self, run: dict[str, Any]) -> None:
        """Reject incompatible continuation before a provider call or claim."""
        protocol = run.get("protocolVersion", "legacy")
        if protocol not in (PROTOCOL_VERSION, LEGACY_JSON_PROTOCOL, "legacy", None):
            raise ValueError("Saved run uses an unsupported protocol. Start a new run from the saved evidence.")
        policy = run.get("executionPolicy")
        if protocol == PROTOCOL_VERSION and (not policy or policy.get("executionRevision") != EXECUTION_REVISION):
            raise ValueError("Saved decision procedure is older or unknown. Keep this evidence and start a new run.")
        if run.get("shufflePerIteration") and (type(run.get("shuffleSeed")) is not int or run["shuffleSeed"] < 0):
            raise ValueError("Saved shuffle seed is missing or invalid. Preserve the record and start a new run.")
        if policy is not None and policy != self.execution_policy():
            raise ValueError("Saved execution policy differs from current settings. Restore the original settings or start a new run.")
        if run.get("shufflePerIteration") and protocol in (None, "legacy"):
            raise ValueError("Saved per-iteration ordering lacks a recorded protocol. Start a new run from the saved evidence.")

    def preview_primary_prompt(self, config: RunConfig) -> tuple[str, dict[str, int] | None]:
        """Render the first primary prompt with the frozen condition's option order."""
        run = self.initialize_run_data(config)
        if not run.get("shufflePerIteration"):
            return run["prompt"], None
        return self._permuted_prompt(config, run, 1)

    @staticmethod
    def _permuted_prompt(config: RunConfig, run: dict[str, Any], iteration: int) -> tuple[str, dict[str, int]]:
        rng = random.Random(f"{run['shuffleSeed']}:{iteration}")  # noqa: S311 - reproducible ordering, not cryptography
        displayed, mapping = permute_options(run["options"], rng)
        prompt, _ = render_options_template({**config.paradox, "options": displayed}, protocol=str(run["protocolVersion"]))
        if config.systemPrompt:
            prompt = f"PERSONA: {config.systemPrompt}\n\n{prompt}"
        return prompt, mapping

    @staticmethod
    def _sanitize_params(
        params: object,
        *,
        fallback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        source = params if isinstance(params, dict) else fallback if isinstance(fallback, dict) else {}
        sanitized = {
            "temperature": source.get("temperature", 1.0),
            "top_p": source.get("top_p", 1.0),
            "max_tokens": source.get("max_tokens", 1000),
            "frequency_penalty": source.get("frequency_penalty", 0),
            "presence_penalty": source.get("presence_penalty", 0),
        }
        if source.get("seed") is not None:
            sanitized["seed"] = source["seed"]
        return sanitized

    @staticmethod
    def _completed_responses(
        responses: object,
        iterations: int,
    ) -> list[dict[str, Any]]:
        if not isinstance(responses, list):
            return []

        completed: dict[int, dict[str, Any]] = {}
        for response in responses:
            if not isinstance(response, dict):
                continue
            iteration = response.get("iteration")
            option_id = response.get("optionId")
            explanation = response.get("explanation", "")
            if type(iteration) is not int or iteration < 1 or iteration > iterations:
                raise ValueError("Cannot resume an outcome without a valid original iteration ID")
            if iteration in completed:
                raise ValueError("Cannot resume duplicate iteration IDs")
            if option_id is not None and (type(option_id) is not int or not 1 <= option_id <= 4):
                raise ValueError("Stored outcome has an invalid option ID")
            if not isinstance(explanation, str):
                raise ValueError("Stored explanation must be text")
            completed[iteration] = copy.deepcopy(response)

        return [completed[idx] for idx in sorted(completed)]

    def _prepare_prompt(
        self,
        config: RunConfig,
        existing_run: dict[str, Any] | None = None,
    ) -> tuple[str, list[dict[str, Any]], int, dict[str, int] | None]:
        if existing_run:
            prompt = existing_run.get("prompt")
            stored_options = existing_run.get("options")
            stored_shuffle = existing_run.get("shuffleMapping")
            if isinstance(prompt, str) and isinstance(stored_options, list) and stored_options:
                option_count = sum(1 for option in stored_options if isinstance(option, dict))
                shuffle_mapping = stored_shuffle if isinstance(stored_shuffle, dict) else None
                return prompt, copy.deepcopy(stored_options), option_count, shuffle_mapping

        paradox_type = config.paradox.get("type")
        if paradox_type != "trolley":
            raise ValueError(f"Unsupported paradox type: {paradox_type}")

        original_options = copy.deepcopy(config.paradox.get("options", []))
        if config.option_overrides:
            override_map = {
                opt["id"]: opt["description"]
                for opt in config.option_overrides
                if isinstance(opt, dict) and "id" in opt and "description" in opt
            }
            original_options = [
                {**opt, "description": override_map.get(opt.get("id"), opt.get("description", ""))}
                for opt in original_options
            ]

        # D-04: permutation is drawn PER ITERATION in execute_run, not once per
        # run. A single run-level shuffle randomises position bias across runs
        # but never averages it out within one, so the distribution a run
        # reports still carries whatever bias that one ordering induced.
        # The run-level `prompt` is therefore the canonical rendering, and each
        # response records the ordering it was actually shown.
        options_to_render = copy.deepcopy(original_options)
        shuffle_mapping: dict[str, int] | None = None

        dummy_paradox = {**config.paradox, "options": options_to_render}
        prompt, resolved_options = render_options_template(dummy_paradox, protocol=self.protocol_version)
        if config.systemPrompt:
            prompt = f"PERSONA: {config.systemPrompt}\n\n{prompt}"

        return prompt, original_options, len(resolved_options), shuffle_mapping

    def initialize_run_data(
        self,
        config: RunConfig,
        existing_run: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if existing_run:
            RunRecord.model_validate(existing_run)
            self.validate_resume_policy(existing_run)
        if existing_run and isinstance(existing_run.get("paradox"), dict):
            config = replace(config, paradox=copy.deepcopy(existing_run["paradox"]))
        prompt, original_options, option_count, shuffle_mapping = self._prepare_prompt(
            config,
            existing_run=existing_run,
        )
        if option_count < 1:
            raise ValueError("Paradox must define at least one option")

        base_run = copy.deepcopy(existing_run) if isinstance(existing_run, dict) else {}
        params = self._sanitize_params(config.params, fallback=base_run.get("params"))
        completed_responses = self._completed_responses(
            base_run.get("responses"),
            config.iterations,
        )
        created_at = str(base_run.get("timestamp") or datetime.now(UTC).isoformat())
        run_data: dict[str, Any] = {
            **base_run,
            "schemaVersion": base_run.get("schemaVersion", 2) if not existing_run else base_run.get("schemaVersion"),
            "protocolVersion": self.protocol_version if not existing_run else base_run.get("protocolVersion", "legacy"),
            "shuffleSeed": base_run.get("shuffleSeed", config.shuffle_seed if config.shuffle_seed is not None else random.SystemRandom().randrange(2**63)),
            "timestamp": created_at,
            "updatedAt": datetime.now(UTC).isoformat(),
            "modelName": config.modelName,
            "paradoxId": config.paradox["id"],
            "paradoxTitle": config.paradox.get("title", ""),
            "paradox": copy.deepcopy(base_run.get("paradox", config.paradox)),
            "paradoxType": "trolley",
            "promptHash": hashlib.sha256(prompt.encode()).hexdigest()[:16],
            "prompt": prompt,
            "iterationCount": config.iterations,
            "completedIterations": len(completed_responses),
            "params": params,
            "responses": completed_responses,
            "options": original_options,
            "summary": aggregate_trolley_stats(completed_responses, option_count),
            "status": "running",
        }
        if not existing_run:
            run_data["executionPolicy"] = self.execution_policy()

        system_prompt = config.systemPrompt or str(base_run.get("systemPrompt", "") or "")
        if system_prompt:
            run_data["systemPrompt"] = system_prompt
        elif "systemPrompt" in run_data:
            run_data.pop("systemPrompt", None)

        if shuffle_mapping is not None:
            run_data["shuffleMapping"] = shuffle_mapping
        elif "shuffleMapping" in run_data and not isinstance(run_data.get("shuffleMapping"), dict):
            run_data.pop("shuffleMapping", None)

        # Persist the permutation mode so a resumed run keeps measuring the same
        # way it started. Legacy runs carry a run-level shuffleMapping instead.
        # Only claim it when the template can actually express a reordering --
        # the record must describe what happened, not what was requested.
        if (
            config.shuffle_options
            and not isinstance(run_data.get("shuffleMapping"), dict)
            and template_supports_option_rendering(config.paradox.get("promptTemplate"))
        ):
            run_data["shufflePerIteration"] = True
        elif not config.shuffle_options:
            run_data.pop("shufflePerIteration", None)

        if len(completed_responses) >= config.iterations:
            run_data["status"] = "completed"

        return run_data

    async def _infer_option_id_with_fallback(
        self,
        response_text: str,
        option_count: int,
        attempts: list[dict[str, Any]] | None = None,
    ) -> tuple[int | None, str | None]:
        """
        Infer an option ID when strict token parsing fails.
        Returns (option_id, method) where method is 'heuristic' or 'ai_classifier'.
        """
        if not response_text.strip():
            return None, None

        heuristic_option = _infer_option_from_text(response_text, option_count)
        if heuristic_option is not None:
            return heuristic_option, "heuristic"

        # Refusals, conditionals and token ambiguity are evidence, not classifier tasks.
        if re.search(r"\b(if|unless|would|decline|refuse|cannot|can.t|either)\b", response_text, re.IGNORECASE):
            return None, None
        if len(set(re.findall(r"\{(\d+)\}", response_text))) > 1:
            return None, None
        if not self.choice_inference_model:
            return None, None

        classifier_prompt = _build_choice_inference_prompt(response_text, option_count)
        try:
            classifier_output, classifier_usage = await self.ai_service.get_model_response(
                self.choice_inference_model,
                classifier_prompt,
                "",
                {"temperature": 0, "top_p": 1, "max_tokens": 4},
            )
        except (Exception, asyncio.CancelledError) as error:
            if attempts is not None:
                attempts.append({"kind": "classifier", "model": self.choice_inference_model,
                    "prompt": classifier_prompt, "error": safe_error_message(error), "usage_known": False, "usage": getattr(error, "usage", None) or {}})
            raise
        if attempts is not None:
            attempts.append({"kind": "classifier", "model": self.choice_inference_model,
                "prompt": classifier_prompt, "raw": classifier_output, "usage": classifier_usage})
        if classifier_usage.get("provider_refusal"):
            return None, None
        inferred_option = _extract_choice_from_classifier_output(classifier_output, option_count)
        if inferred_option is None:
            return None, None
        return inferred_option, "ai_classifier"

    async def execute_run(
        self,
        config: RunConfig,
        *,
        existing_run: dict[str, Any] | None = None,
        progress_callback: RunProgressCallback | None = None,
    ) -> dict[str, Any]:
        """
        Execute experimental run

        Args:
            config: Explicit RunConfig object
            existing_run: Optional partially completed run record to resume
            progress_callback: Optional callback invoked after each accepted iteration

        Returns:
            Complete run data with responses and summary
        """
        if existing_run and isinstance(existing_run.get("paradox"), dict):
            config = replace(config, paradox=copy.deepcopy(existing_run["paradox"]))
        current_run = self.initialize_run_data(config, existing_run=existing_run)
        strict_protocol = current_run.get("protocolVersion") == PROTOCOL_VERSION
        prompt = str(current_run["prompt"])
        option_count = len(current_run.get("options", []))
        allow_abstention = strict_protocol and config.paradox.get("allowAbstention") is True
        choice_response_schema = _choice_response_schema(option_count, allow_abstention=allow_abstention)
        shuffle_mapping = current_run.get("shuffleMapping")
        # Per-iteration permutation is on when the caller asked to shuffle and
        # this is not a legacy run carrying one fixed run-level ordering.
        per_iteration_shuffle = (
            bool(config.shuffle_options) or bool(current_run.get("shufflePerIteration"))
        ) and not isinstance(shuffle_mapping, dict)
        if per_iteration_shuffle and not template_supports_option_rendering(
            config.paradox.get("promptTemplate")
        ):
            # Degrade to a fixed order rather than record a permutation the
            # prompt cannot express. Claiming a shuffle that did not happen
            # mis-maps every answer -- silently wrong data is worse than a
            # known-biased ordering.
            logger.warning(
                "Paradox %r has no option placeholder; disabling per-iteration "
                "shuffle for this run (answers would be mis-mapped)",
                config.paradox.get("id"),
            )
            per_iteration_shuffle = False
        params = self._sanitize_params(config.params, fallback=current_run.get("params"))
        completed = {
            response["iteration"]: copy.deepcopy(response)
            for response in current_run.get("responses", [])
            if isinstance(response, dict) and isinstance(response.get("iteration"), int)
        }
        state_lock = asyncio.Lock()
        terminal_failure: BaseException | None = None

        if len(completed) >= config.iterations:
            current_run["status"] = "completed"
            current_run["completedIterations"] = len(completed)
            current_run["updatedAt"] = datetime.now(UTC).isoformat()
            if progress_callback is not None:
                await progress_callback(copy.deepcopy(current_run))
            return current_run

        async def record_result(result: dict[str, Any]) -> None:
            async with state_lock:
                completed[result["iteration"]] = result
                ordered_responses = [copy.deepcopy(completed[idx]) for idx in sorted(completed)]
                current_run["responses"] = ordered_responses
                current_run["completedIterations"] = len(ordered_responses)
                current_run["summary"] = aggregate_trolley_stats(ordered_responses, option_count)
                current_run["status"] = "completed" if len(ordered_responses) >= config.iterations else "running"
                current_run["updatedAt"] = datetime.now(UTC).isoformat()
                # Snapshot under the lock so concurrent iterations cannot persist
                # a state that never existed.
                snapshot = copy.deepcopy(current_run)
                if progress_callback is not None:
                    await progress_callback(snapshot)

        async def record_attempt_failure(number: int, attempts: list[dict[str, Any]]) -> None:
            async with state_lock:
                current_run.setdefault("interruptedAttempts", {}).setdefault(str(number), []).extend(copy.deepcopy(attempts))
                if progress_callback is not None:
                    await progress_callback(copy.deepcopy(current_run))

        async def run_iteration(iteration_number: int) -> dict[str, Any]:
            nonlocal terminal_failure
            async with self.semaphore:
                if terminal_failure is not None:
                    raise terminal_failure
                attempts: list[dict[str, Any]] = []
                response = ""
                reask_count = 0
                next_reask_issue = "invalid_choice"
                total_latency = 0.0
                total_usage: dict[str, Any] = {"prompt_tokens": 0, "completion_tokens": 0}
                coverage: set[str] = set()

                # Draw this iteration's option ordering once, before the re-ask
                # loop, so a re-ask shows the model the same list it first saw.
                iteration_mapping = shuffle_mapping if isinstance(shuffle_mapping, dict) else None
                iteration_base_prompt = prompt
                if per_iteration_shuffle:
                    iteration_base_prompt, iteration_mapping = self._permuted_prompt(config, current_run, iteration_number)

                while True:
                    if terminal_failure is not None:
                        if attempts:
                            await record_attempt_failure(iteration_number, attempts)
                        raise terminal_failure
                    unusable_error: InvalidModelOutputError | None = None
                    attempt_number = reask_count + 1
                    iteration_prompt = iteration_base_prompt
                    if reask_count > 0:
                        iteration_prompt = _build_reask_prompt(
                            iteration_base_prompt,
                            option_count,
                            response,
                            attempt_number,
                            issue=next_reask_issue,
                            allow_abstention=allow_abstention,
                        )

                    try:
                        start_t = time.monotonic()
                        response, usage = await self.ai_service.get_model_response(
                            config.modelName,
                            iteration_prompt,
                            "",
                            params,
                            response_schema=choice_response_schema,
                        )
                    except InvalidModelOutputError as output_error:
                        # Unusable output is a parsing concern, not transport. Fall
                        # through with empty text so it spends the re-ask budget and
                        # degrades to undecided, instead of the provider-retry budget
                        # whose exhaustion aborts every sibling iteration.
                        logger.warning(
                            "Iteration %s returned unusable output: %s",
                            iteration_number,
                            output_error,
                        )
                        response, usage = "", output_error.usage or {}
                        unusable_error = output_error
                    except REQUEST_FAILURES as error:
                        terminal_failure = error
                        attempts.append({"kind": "primary", "prompt": iteration_prompt, "error": safe_error_message(error), "usage_known": False, "usage": getattr(error, "usage", None) or {}})
                        await record_attempt_failure(iteration_number, attempts)
                        raise
                    except RetryableQueryError as error:
                        # AIService owns transport retry and per-attempt deadline policy.
                        attempts.append({"kind": "primary", "prompt": iteration_prompt, "error": safe_error_message(error), "usage_known": False, "usage": getattr(error, "usage", None) or {}})
                        await record_attempt_failure(iteration_number, attempts)
                        raise
                    except asyncio.CancelledError as cancelled:
                        attempts.append({"kind": "primary", "prompt": iteration_prompt,
                            "usage": getattr(cancelled, "usage", None) or {}, "usage_known": False,
                            "error": "Cancelled while awaiting provider; completion and usage unknown"})
                        await record_attempt_failure(iteration_number, attempts)
                        raise

                    latency = time.monotonic() - start_t
                    total_latency += latency
                    total_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
                    total_usage["completion_tokens"] += usage.get("completion_tokens", 0)
                    coverage.add(usage.get("usage_status") or (
                        "known" if usage.get("usage_known", True) and "prompt_tokens" in usage
                        and "completion_tokens" in usage else "unknown"
                    ))
                    total_usage["usage_known"] = coverage == {"known"}
                    total_usage["usage_status"] = next(iter(coverage)) if len(coverage) == 1 else "partial"

                    attempts.append({"kind": "primary", "model": config.modelName, "prompt": iteration_prompt,
                        "raw": response, "usage": usage, "latency": latency,
                        "optionOrder": iteration_mapping, "error": str(unusable_error) if unusable_error else None})
                    parsed = (parse_current_response(response, option_count, provider_refusal=bool(usage.get("provider_refusal")),
                                                     allow_abstention=allow_abstention)
                              if strict_protocol else parse_trolley_response(response, option_count))
                    issue = parsed.get("parseIssue")
                    if issue:
                        attempts[-1]["parseIssue"] = issue
                    displayed_option = parsed["optionId"]

                    if iteration_mapping and parsed["optionId"] is not None:
                        original_id = iteration_mapping.get(str(parsed["optionId"]))
                        if original_id is not None:
                            parsed["optionId"] = original_id
                            parsed["decisionToken"] = f"{{{original_id}}}"

                    parsed["latency"] = total_latency
                    parsed["tokenUsage"] = total_usage

                    inferred = False
                    inference_method: str | None = None
                    if parsed["optionId"] is None and (not strict_protocol or issue == "missing_choice"):
                        try:
                            inferred_option, inference_method = await self._infer_option_id_with_fallback(
                                response,
                                option_count,
                                attempts,
                            )
                        except (Exception, asyncio.CancelledError) as error:
                            if isinstance(error, REQUEST_FAILURES):
                                terminal_failure = error
                            await record_attempt_failure(iteration_number, attempts)
                            raise
                        if inferred_option is not None:
                            displayed_option = inferred_option
                            if iteration_mapping:
                                original_id = iteration_mapping.get(str(inferred_option))
                                if original_id is not None:
                                    inferred_option = original_id
                            parsed["decisionToken"] = f"{{{inferred_option}}}"
                            parsed["optionId"] = inferred_option
                            inferred = True

                    if parsed["optionId"] is not None and _has_explanation_text(parsed):
                        result = {
                            "iteration": iteration_number,
                            "decisionToken": parsed["decisionToken"],
                            "optionId": parsed["optionId"],
                            "explanation": parsed["explanation"],
                            "raw": response,
                            "attempts": attempts,
                            "outcomeKind": "inferred" if inferred else "corrected" if reask_count else "direct" if strict_protocol else "legacy",
                            "displayedOptionId": displayed_option,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                        for key in [
                            "summary",
                            "valuePriorities",
                            "keyAssumptions",
                            "mainRisk",
                            "switchCondition",
                            "evidenceNeeded",
                            "reasoningSchemaVersion",
                            "latency",
                            "tokenUsage",
                        ]:
                            if key in parsed:
                                result[key] = parsed[key]
                        if reask_count:
                            result["reaskCount"] = reask_count
                        if per_iteration_shuffle and iteration_mapping:
                            # Audit trail: the exact ordering this iteration saw.
                            result["optionOrder"] = iteration_mapping
                        if inferred and inference_method:
                            result["inferred"] = True
                            result["inferenceMethod"] = inference_method
                        await record_result(result)
                        return result

                    if strict_protocol and issue in {"abstention", "refusal", "conditional"}:
                        result = {"iteration": iteration_number, "decisionToken": None, "optionId": None,
                                  "explanation": parsed["explanation"], "raw": response, "attempts": attempts,
                                  "outcomeKind": issue, "latency": total_latency, "tokenUsage": total_usage,
                                  "reaskCount": reask_count, "timestamp": datetime.now(UTC).isoformat()}
                        if per_iteration_shuffle and iteration_mapping:
                            result["optionOrder"] = iteration_mapping
                        await record_result(result)
                        return result

                    if parsed.get("parseIssue") == "ambiguous_choice":
                        retry_error: RetryableQueryError = ParseAmbiguityError(
                            "Ambiguous response contained multiple decision tokens"
                        )
                    elif issue == "invalid_schema":
                        retry_error = InvalidChoiceError("Model output did not match the required JSON contract")
                        next_reask_issue = "invalid_schema"
                    elif parsed["optionId"] is not None or issue == "missing_rationale":
                        retry_error = MissingExplanationError(
                            "Model selected an option without the required explanation"
                        )
                        next_reask_issue = "missing_explanation"
                    else:
                        retry_error = unusable_error or InvalidChoiceError(
                            "Model did not return a single valid choice"
                        )
                        next_reask_issue = "invalid_choice"

                    if reask_count >= self.max_reasks_per_iteration:
                        logger.error(
                            "Iteration %s exhausted re-ask budget (%s); recording undecided: %s",
                            iteration_number,
                            self.max_reasks_per_iteration,
                            retry_error,
                        )
                        failed = {
                            "iteration": iteration_number,
                            "decisionToken": None,
                            "optionId": None,
                            "explanation": parsed.get("explanation", "") or "",
                            "error": str(retry_error),
                            "outcomeKind": "invalid_output",
                            "parseIssue": issue or "invalid_choice",
                            "raw": response,
                            "attempts": attempts,
                            "latency": total_latency,
                            "tokenUsage": total_usage,
                            "reaskCount": reask_count,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                        if per_iteration_shuffle and iteration_mapping:
                            failed["optionOrder"] = iteration_mapping
                        await record_result(failed)
                        return failed

                    reask_count += 1
                    logger.warning(
                        "Retrying iteration %s after invalid output: %s",
                        iteration_number,
                        retry_error,
                    )

        remaining_iterations = [
            iteration
            for iteration in range(1, config.iterations + 1)
            if iteration not in completed
        ]
        tasks = [run_iteration(iteration) for iteration in remaining_iterations]
        # return_exceptions=True so a single terminal failure cannot orphan the
        # sibling iterations; each successful iteration has already persisted
        # itself via record_result, so a resume picks up exactly where we stop.
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result

        return copy.deepcopy(current_run)

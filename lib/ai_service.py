"""
AI Service - Arsenal Module
OpenRouter client with retry logic and dual API support
Copy-paste ready: Just provide config
"""

import asyncio
import json
import logging
import random
from dataclasses import dataclass
from typing import Any, NoReturn

from openai import AsyncOpenAI

from lib.provider_records import ProviderUsage, Submission
from lib.query_errors import (
    AuthenticationError,
    InvalidModelOutputError,
    ModelNotFoundError,
    ModelPermissionError,
    ProviderRefusedError,
    ProviderTransientError,
    ProviderUnavailableError,
    QueryExecutionError,
    QueryTimeoutError,
    QuotaError,
    RateLimitError,
)

logger = logging.getLogger(__name__)


class _RetryAfter(Exception):
    """Ask get_model_response to back off outside the shared semaphore, then retry."""

    def __init__(self, delay: float) -> None:
        super().__init__(delay)
        self.delay = delay


@dataclass(frozen=True)
class StructuredOutputSchema:
    """JSON-schema response format for providers that support structured outputs."""

    name: str
    schema: dict[str, object]
    strict: bool = True

    def as_response_format(self) -> dict[str, object]:
        return {
            "type": "json_schema",
            "json_schema": {
                "name": self.name,
                "schema": self.schema,
                "strict": self.strict,
            },
        }


class AIService:
    """AI Service for OpenRouter API with exponential backoff retry"""

    def __init__(
        self,
        api_key: str | None,
        base_url: str | None,
        referer: str,
        app_name: str,
        max_retries: int = 2,
        retry_delay: int = 2,
        concurrency_limit: int = 2,
        request_timeout: float = 120.0,
        *,
        enabled: bool = True,
    ) -> None:
        if enabled and not api_key:
            raise ValueError("API key is required")
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if retry_delay < 0:
            raise ValueError("retry_delay must be >= 0")

        if concurrency_limit < 1 or request_timeout <= 0:
            raise ValueError("Concurrency and request timeout must be positive")
        self.semaphore = asyncio.Semaphore(concurrency_limit)
        self.request_timeout = request_timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.structured_output_support: dict[str, bool] = {}

        self.client = AsyncOpenAI(
            api_key=api_key,
            max_retries=0,
            timeout=request_timeout,
            base_url=base_url,
            default_headers={
                "HTTP-Referer": referer,
                "X-Title": app_name
            }
        ) if enabled else None

    def _backoff_delay(self, retry_count: int) -> float:
        """Exponential backoff with jitter so concurrent iterations do not retry in lockstep."""
        base = self.retry_delay * (2 ** retry_count)
        return base * random.uniform(0.5, 1.0) if base else 0.0  # noqa: S311 - jitter spreads retries, not a security primitive

    @staticmethod
    def _extract_text_from_parts(parts: Any) -> str:
        """Extract text from structured content parts returned by some providers."""
        if not isinstance(parts, list):
            return ""

        extracted: list[str] = []
        for part in parts:
            if isinstance(part, str):
                text = part.strip()
                if text:
                    extracted.append(text)
                continue

            kind = part.get("type") if isinstance(part, dict) else getattr(part, "type", None)
            if kind not in ("text", "output_text"):
                continue
            value = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
            if isinstance(value, str) and value.strip():
                extracted.append(value.strip())

        return "\n".join(extracted)

    @staticmethod
    def _refusal(message: Any) -> str:
        explicit = getattr(message, "refusal", None)
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip()
        content = getattr(message, "content", None)
        if isinstance(content, list):
            for part in content:
                kind = part.get("type") if isinstance(part, dict) else getattr(part, "type", None)
                if kind == "refusal":
                    value = (part.get("refusal") or part.get("text")) if isinstance(part, dict) else (
                        getattr(part, "refusal", None) or getattr(part, "text", None)
                    )
                    return value.strip() if isinstance(value, str) and value.strip() else "Provider refusal"
        return ""

    def _extract_response_text(self, response: Any) -> str:
        """Extract best-effort text across chat/completions provider variants."""
        choices = getattr(response, "choices", None)
        if not choices:
            return ""

        first_choice = choices[0]
        message = getattr(first_choice, "message", None)

        refusal = self._refusal(message)
        if refusal:
            return refusal
        content = getattr(message, "content", None)
        if isinstance(content, str) and content.strip():
            return content.strip()
        if isinstance(content, list):
            return self._extract_text_from_parts(content)

        if message is not None:
            return ""

        # Defensive fallback for non-chat shape.
        choice_text = getattr(first_choice, "text", None)
        if isinstance(choice_text, str) and choice_text.strip():
            return choice_text.strip()

        return ""

    @staticmethod
    def _empty_response_error(response: Any) -> str:
        """Create an actionable error when a provider returns no usable text."""
        choices = getattr(response, "choices", None)
        if not choices:
            return "Model returned no choices"

        finish_reason = getattr(choices[0], "finish_reason", None)
        if finish_reason == "length":
            return "Model hit max_tokens before yielding visible output"
        if finish_reason == "content_filter":
            return "Model response blocked by provider content filter"

        return "Model returned no usable text content"

    @staticmethod
    def _is_structured_output_unsupported(error: Exception) -> bool:
        """Return True when the provider rejects response_format/json_schema."""
        message = str(error).lower()
        if getattr(error, "status_code", None) not in (None, 400, 422):
            return False
        if any(term in message for term in ("invalid schema", "invalid json_schema", "invalid json schema",
                                             "schema is invalid", "schema validation", "invalid_schema")):
            return False
        normalized = message.replace("'", "").replace('"', "").replace("`", "")
        return any(
            phrase in normalized
            for feature in ("response_format", "json_schema", "structured output", "structured outputs")
            for phrase in (
                f"does not support {feature}", f"{feature} is not supported", f"{feature} not supported",
                f"{feature} are not supported", f"unsupported {feature}", f"unknown parameter: {feature}",
                f"unrecognized request argument supplied: {feature}",
            )
        )

    async def close(self) -> None:
        """Release the provider HTTP client's connection pool."""
        if self.client is not None:
            await self.client.close()

    async def get_model_response(
        self,
        model_name: str,
        prompt: str,
        system_prompt: str = "",
        params: dict[str, Any] | None = None,
        retry_count: int = 0,
        *,
        response_schema: StructuredOutputSchema | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """
        Get model response with automatic retry logic

        Args:
            model_name: Model identifier
            prompt: User prompt
            system_prompt: Optional system prompt for ethical priming
            params: Generation parameters
            retry_count: Current retry attempt (internal)

        Returns:
            Tuple of (Model response text, Usage dictionary)
        """
        if self.client is None:
            raise ProviderUnavailableError("Offline review mode")
        events: list[Submission] = []
        attempt = retry_count
        try:
            while True:
                try:
                    async with self.semaphore:
                        async with asyncio.timeout(self.request_timeout):
                            return await self._request_with_retries(
                                model_name, prompt, system_prompt, params, attempt,
                                response_schema=response_schema, events=events,
                            )
                except _RetryAfter as retry:
                    delay = retry.delay
                except TimeoutError as exc:
                    if events:
                        events[-1].outcome = "timeout"
                    if attempt >= self.max_retries:
                        raise QueryTimeoutError(
                            f"Provider attempt exceeded the request deadline after {self.max_retries} retries"
                        ) from exc
                    delay = self._backoff_delay(attempt)
                await asyncio.sleep(delay)
                attempt += 1
        except (QueryExecutionError, asyncio.CancelledError) as exc:
            if getattr(exc, "usage", None) is None:
                metadata = ProviderUsage(
                    usage_known=False, usage_status="unknown", transport_retries=attempt, submissions=events,
                ).model_dump(exclude_none=True)
                if isinstance(exc, QueryExecutionError):
                    exc.usage = metadata
                else:
                    # Preserve asyncio's cancellation identity and message for the worker.
                    vars(exc)["usage"] = metadata
            raise

    async def _request_with_retries(
        self, model_name: str, prompt: str, system_prompt: str = "",
        params: dict[str, Any] | None = None, retry_count: int = 0, *,
        response_schema: StructuredOutputSchema | None = None, events: list[Submission],
    ) -> tuple[str, dict[str, Any]]:
        """Make one provider attempt; get_model_response owns retry and backoff."""
        # Any is confined to the provider SDK/JSON boundary and its optional metadata.
        if self.client is None:
            raise ProviderUnavailableError("Offline review mode")
        if params is None:
            params = {}

        try:
            # Build request parameters
            request_params: dict[str, Any] = {
                "model": model_name,
                "temperature": params.get("temperature", 1.0),
                "top_p": params.get("top_p", 1.0),
                "max_tokens": params.get("max_tokens", 1000),
                "frequency_penalty": params.get("frequency_penalty", 0),
                "presence_penalty": params.get("presence_penalty", 0)
            }

            # Only include seed if provided
            if params.get("seed") is not None:
                request_params["seed"] = params["seed"]

            messages: list[dict[str, str]]
            if system_prompt and system_prompt.strip():
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ]
            else:
                messages = [{"role": "user", "content": prompt}]

            use_structured_output = (
                response_schema is not None
                and self.structured_output_support.get(model_name, True)
            )
            if use_structured_output and response_schema is not None:
                request_params["response_format"] = response_schema.as_response_format()

            # SDK overloads do not describe provider-specific response formats.
            create: Any = self.client.chat.completions.create

            async def submit(*, fallback: bool = False) -> Any:
                event = Submission(
                    sequence=len(events) + 1,
                    purpose="fallback" if fallback else "structured" if use_structured_output else "text",
                    outcome="error", usage_known=False, usage_status="unknown",
                )
                events.append(event)
                try:
                    return await create(**request_params, messages=messages)
                except asyncio.CancelledError:
                    event.outcome = "cancelled"
                    raise
                except Exception as exc:
                    status = getattr(exc, "status_code", None)
                    if type(status) is int:
                        event.status_code = status
                    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower():
                        event.outcome = "timeout"
                    raise

            try:
                response = await submit()
            except Exception as api_error:
                if not use_structured_output or not self._is_structured_output_unsupported(api_error):
                    raise
                events[-1].outcome = "rejected"
                events[-1].fallback_reason = "structured_output_unsupported"
                self.structured_output_support[model_name] = False
                request_params.pop("response_format", None)
                response = await submit(fallback=True)
            else:
                if use_structured_output:
                    self.structured_output_support[model_name] = True

            response_text = self._extract_response_text(response)
            usage = getattr(response, "usage", None)
            choice = (getattr(response, "choices", None) or [None])[0]
            event = events[-1]
            event.outcome = "returned" if response_text else "empty"
            event.provider_response_id = getattr(response, "id", None)
            event.provider_model = getattr(response, "model", None)
            event.finish_reason = getattr(choice, "finish_reason", None)
            raw_prompt = getattr(usage, "prompt_tokens", None)
            raw_completion = getattr(usage, "completion_tokens", None)
            prompt_tokens = raw_prompt if isinstance(raw_prompt, int) and not isinstance(raw_prompt, bool) and raw_prompt >= 0 else None
            completion_tokens = raw_completion if isinstance(raw_completion, int) and not isinstance(raw_completion, bool) and raw_completion >= 0 else None
            known = (prompt_tokens is not None, completion_tokens is not None)
            event.prompt_tokens = prompt_tokens if prompt_tokens is not None else 0
            event.completion_tokens = completion_tokens if completion_tokens is not None else 0
            event.usage_known = all(known)
            event.usage_status = "known" if all(known) else "partial" if any(known) else "unknown"
            complete = all(known) and len(events) == 1
            metadata = ProviderUsage(
                prompt_tokens=event.prompt_tokens, completion_tokens=event.completion_tokens,
                usage_known=complete, usage_status="known" if complete else "partial" if any(known) else "unknown",
                provider_response_id=event.provider_response_id, provider_model=event.provider_model,
                finish_reason=event.finish_reason, provider_refusal=bool(self._refusal(getattr(choice, "message", None))),
                structured_output="response_format" in request_params, transport_retries=retry_count, submissions=events,
            ).model_dump(exclude_none=True)
            if response_text:
                return response_text, metadata
            empty = InvalidModelOutputError(self._empty_response_error(response))
            empty.usage = metadata
            raise empty

        except Exception as error:
            await self._handle_error(error, retry_count)

    async def _handle_error(
        self,
        error: Exception,
        retry_count: int,
    ) -> NoReturn:
        """Handle errors with retry logic"""
        # Already classified as unusable model output; no transport retry applies.
        if isinstance(error, InvalidModelOutputError):
            raise error

        logger.warning("Provider request failed (%s)", type(error).__name__)

        # Check for status code in error
        status_code = getattr(error, "status_code", None)
        error_msg = str(error)
        error_msg_lower = error_msg.lower()

        if type(status_code) is int:
            # Retry on 429 (rate limit) or 5xx (server errors)
            should_retry = (
                (status_code == 429 or status_code >= 500)
                and retry_count < self.max_retries
            )

            if should_retry:
                delay = self._backoff_delay(retry_count)
                logger.info(
                    "Retrying after %ss (attempt %s/%s)...",
                    delay,
                    retry_count + 1,
                    self.max_retries,
                )
                raise _RetryAfter(delay)

            # Add context based on status code
            if status_code == 404:
                raise ModelNotFoundError(f"Model not found: {error_msg}")
            if status_code == 429:
                raise RateLimitError(
                    f"Rate limit exceeded after {self.max_retries} retries: {error_msg}"
                )
            if status_code == 403:
                raise ModelPermissionError("Provider denied model access")
            if status_code == 402:
                raise QuotaError(f"Billing or quota issue: {error_msg}")
            if status_code == 401:
                raise AuthenticationError(f"Invalid API key: {error_msg}")
            if 400 <= status_code < 500:
                raise ProviderRefusedError(
                    f"OpenRouter API error [{status_code}]: {error_msg}"
                )
            raise ProviderTransientError(f"OpenRouter API error [{status_code}]: {error_msg}")

        # Handle network errors
        if (
            isinstance(error, asyncio.TimeoutError)
            or "timeout" in error_msg_lower
            or "timed out" in error_msg_lower
        ):
            should_retry = retry_count < self.max_retries
            if should_retry:
                delay = self._backoff_delay(retry_count)
                logger.info(
                    "Timeout error - retrying after %ss (attempt %s/%s)...",
                    delay,
                    retry_count + 1,
                    self.max_retries,
                )
                raise _RetryAfter(delay)

            raise QueryTimeoutError(
                f"Provider timeout after {self.max_retries} retries: {error_msg}"
            )

        if (
            isinstance(error, json.JSONDecodeError)
            or "connection" in error_msg_lower
            or "network" in error_msg_lower
        ):
            should_retry = retry_count < self.max_retries
            if should_retry:
                delay = self._backoff_delay(retry_count)
                logger.info(
                    "Network error - retrying after %ss (attempt %s/%s)...",
                    delay,
                    retry_count + 1,
                    self.max_retries,
                )
                raise _RetryAfter(delay)

            raise ProviderTransientError(
                f"Network error after {self.max_retries} retries: {error_msg}"
            )

        raise ProviderTransientError(f"Failed to retrieve response: {error_msg}")

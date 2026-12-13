"""JSON contracts shared by the provider adapter and saved evidence readers."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TokenCounts(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    usage_known: bool | None = None
    usage_status: Literal["known", "partial", "unknown"] | None = None


class Submission(TokenCounts):
    sequence: int = Field(ge=1)
    purpose: Literal["structured", "text", "fallback"]
    outcome: Literal["returned", "empty", "rejected", "timeout", "cancelled", "error"]
    status_code: int | None = None
    provider_response_id: str | None = None
    provider_model: str | None = None
    finish_reason: str | None = None
    fallback_reason: str | None = None


class ProviderUsage(TokenCounts):
    provider_response_id: str | None = None
    provider_model: str | None = None
    finish_reason: str | None = None
    provider_refusal: bool = False
    structured_output: bool | None = None
    transport_retries: int = Field(default=0, ge=0)
    submissions: list[Submission] = Field(default_factory=list)


class RecordedAttempt(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    kind: str | None = None
    model: str | None = None
    prompt: str | None = None
    raw: str | None = None
    error: str | None = None
    usage: ProviderUsage = Field(default_factory=ProviderUsage)
    usage_known: bool | None = None
    latency: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ExecutionPolicy(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    protocol: str | None = None
    executionRevision: str | None = None
    choiceInferenceModel: str | None = None
    maxReasks: int | None = Field(default=None, ge=0)
    transportRetries: int | None = Field(default=None, ge=0)
    retryDelay: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    requestTimeout: float | None = Field(default=None, gt=0, allow_inf_nan=False)

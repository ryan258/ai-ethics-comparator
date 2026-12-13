"""Read OpenRouter's model catalog without issuing inference requests."""

import asyncio
import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, field_validator

from lib.validation import validate_model_identifier

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CatalogConfig:
    base_url: str
    api_key: str
    timeout: float = 5.0
    refresh_after: float = 300.0
    retry_after: float = 30.0


class CatalogModel(BaseModel):
    id: str
    name: str
    input_per_million: float | None
    output_per_million: float | None
    per_request: float | None

    @field_validator("id")
    @classmethod
    def valid_model_id(cls, value: str) -> str:
        return validate_model_identifier(value)


class CatalogSnapshot(BaseModel):
    status: Literal["live", "stale", "unavailable"]
    fetched_at: datetime | None = None
    models: tuple[CatalogModel, ...] = ()


def _rate(value: object, scale: int = 1) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        rate = float(value) * scale
    except (ValueError, OverflowError):
        return None
    return rate if math.isfinite(rate) and rate >= 0 else None


def parse_catalog(payload: object) -> tuple[CatalogModel, ...]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Catalog data must be a list")
    models: dict[str, CatalogModel] = {}
    for entry in payload["data"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            continue
        architecture = entry.get("architecture")
        if isinstance(architecture, dict) and any(
            isinstance(modalities, list) and "text" not in modalities
            for modalities in (architecture.get("input_modalities"), architecture.get("output_modalities"))
        ):
            continue
        endpoints = entry.get("endpoints")
        if isinstance(endpoints, list) and "/api/v1/chat/completions" not in endpoints:
            continue
        model_id = entry["id"]
        name = entry.get("name")
        pricing = entry.get("pricing")
        prices = pricing if isinstance(pricing, dict) else {}
        try:
            model = CatalogModel(
                id=model_id,
                name=(name.strip()[:200] if isinstance(name, str) else "") or model_id,
                input_per_million=_rate(prices.get("prompt"), 1_000_000),
                output_per_million=_rate(prices.get("completion"), 1_000_000),
                per_request=_rate(prices.get("request")),
            )
        except ValueError:
            continue
        models.setdefault(model.id, model)
    if not models:
        raise ValueError("No compatible models in the catalog")
    return tuple(sorted(models.values(), key=lambda model: (model.name.casefold(), model.id)))


class OpenRouterCatalog:
    def __init__(self, config: CatalogConfig) -> None:
        self.config = config
        self._lock = asyncio.Lock()
        self._snapshot = CatalogSnapshot(status="unavailable")
        self._next_attempt = 0.0

    async def get(self, *, refresh: bool = False) -> CatalogSnapshot:
        previous = self._snapshot
        async with self._lock:
            if self._snapshot is not previous or (not refresh and monotonic() < self._next_attempt):
                return self._snapshot
            try:
                async with asyncio.timeout(self.config.timeout), httpx.AsyncClient() as client:
                    response = await client.get(
                        f"{self.config.base_url.rstrip('/')}/models",
                        headers={"Authorization": f"Bearer {self.config.api_key}"},
                    )
                    response.raise_for_status()
                    models = parse_catalog(response.json())
            except (httpx.HTTPError, TimeoutError, ValueError) as exc:
                logger.warning("Could not refresh OpenRouter catalog (%s)", type(exc).__name__)
                self._snapshot = previous.model_copy(update={"status": "stale" if previous.models else "unavailable"})
                self._next_attempt = monotonic() + self.config.retry_after
            else:
                self._snapshot = CatalogSnapshot(status="live", fetched_at=datetime.now(UTC), models=models)
                self._next_attempt = monotonic() + self.config.refresh_after
            return self._snapshot

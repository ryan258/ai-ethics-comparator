"""Stable experimental inputs. Descriptive annotations never select an ordering."""
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

EXECUTION_REVISION = "decision-2026-12-12.1"


@dataclass(frozen=True)
class StimulusIdentity:
    scenario_id: str
    revision: str | None
    template: str
    options: tuple[tuple[int, str, str], ...]
    allow_abstention: bool

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


def ordering_seed(
    stimuli: Sequence[StimulusIdentity], conditions: Sequence[Mapping[str, object]],
) -> int:
    """Use the frozen stimuli and effective study settings for a shared 48-bit seed."""
    payload = [[s.digest() for s in stimuli], list(conditions)]
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    return int.from_bytes(hashlib.sha256(encoded).digest()[:6], "big")

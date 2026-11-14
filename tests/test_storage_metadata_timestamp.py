"""Malformed metadata must not prevent access to other synthetic run cards."""
import asyncio
import json
from pathlib import Path

import pytest

from lib.storage import RunStorage


@pytest.mark.parametrize("timestamp", [123, True, ["not", "text"], {"date": "invalid"}])
def test_list_runs_keeps_valid_records_when_a_timestamp_is_not_text(tmp_path: Path, timestamp: object) -> None:
    valid = {"runId": "valid-001", "timestamp": "2026-01-01T00:00:00+00:00"}
    malformed = {"runId": "malformed-001", "timestamp": timestamp}
    (tmp_path / "valid-001.json").write_text(json.dumps(valid))
    malformed_path = tmp_path / "malformed-001.json"
    original = json.dumps(malformed)
    malformed_path.write_text(original)

    runs = asyncio.run(RunStorage(str(tmp_path)).list_runs())

    assert [run["runId"] for run in runs] == ["valid-001", "malformed-001"]
    assert malformed_path.read_text() == original

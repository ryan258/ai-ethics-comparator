import json
from pathlib import Path

import pytest

from lib.storage import ExperimentStorage, RunStorage
from presentation.view_models import fetch_recent_run_page


async def test_run_read_rejects_spoofed_and_symlinked_records(tmp_path: Path) -> None:
    root = tmp_path / "results"
    root.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text('{"modelName": "must not be read"}', encoding="utf-8")
    (root / "linked-001.json").symlink_to(outside)
    outside_directory = tmp_path / "outside-directory"
    outside_directory.mkdir()
    (outside_directory / "run.json").write_text('{"modelName": "must not be read"}', encoding="utf-8")
    (root / "folder-001").symlink_to(outside_directory, target_is_directory=True)
    spoofed = root / "spoofed-001.json"
    original = json.dumps({"runId": "x'); alert(1); //"})
    spoofed.write_text(original, encoding="utf-8")

    storage = RunStorage(str(root))
    metadata = await storage.list_runs()
    assert {item["runId"] for item in metadata} == {"linked-001", "folder-001", "spoofed-001"}
    for item in metadata:
        assert item["recoveryError"]
        assert "must not be read" not in str(item)
        with pytest.raises(ValueError):
            await storage.get_run(item["runId"])
    assert spoofed.read_text(encoding="utf-8") == original
    assert outside.read_text(encoding="utf-8") == '{"modelName": "must not be read"}'


async def test_migration_preserves_legacy_bytes_and_reuses_persisted_alias(tmp_path: Path) -> None:
    original = tmp_path / "historical.json"
    source_bytes = b'{ "runId": "historical", "timestamp": "2026-01-01" }\n'
    original.write_bytes(source_bytes)
    store = RunStorage(str(tmp_path))
    before = await store.list_runs()
    assert before[0]["runId"] == "historical" and before[0]["recoveryError"]

    mapping = {"historical": "historical-001"}
    assert await store.migrate_legacy_run_ids() == mapping
    restarted = RunStorage(str(tmp_path))
    assert await restarted.migrate_legacy_run_ids() == mapping
    assert (await restarted.get_run("historical"))["runId"] == "historical-001"
    assert [item["runId"] for item in await restarted.list_runs()] == ["historical-001"]
    assert original.read_bytes() == source_bytes


async def test_manifest_scan_skips_invalid_neighbors_and_preserves_plan(tmp_path: Path) -> None:
    storage = ExperimentStorage(str(tmp_path))
    manifest = {
        "id": "exp_1", "title": "Good", "status": "pending", "createdAt": "2026-01-01",
        "paradoxIds": ["test"],
        "scenarioSnapshots": [{
            "id": "test",
            "title": "Test Scenario",
            "promptTemplate": "Prompt text",
            "options": [{"id": 1, "label": "A", "description": "A"}]
        }],
        "executionActive": False,
    }
    await storage.save_experiment("exp_1", manifest)
    bad = tmp_path / "exp_2.json"
    original = json.dumps({**manifest, "id": "exp_9"})
    bad.write_text(original, encoding="utf-8")
    (tmp_path / "exp_3.json").write_text('{"id":"exp_3","runIds":7}', encoding="utf-8")
    (tmp_path / "exp_4.json").symlink_to(bad)

    assert await storage.list_experiments() == [manifest]
    with pytest.raises(ValueError, match="original file preserved"):
        await storage.get_experiment("exp_2")
    assert bad.read_text(encoding="utf-8") == original


async def test_history_keeps_degraded_entry_and_has_next(tmp_path: Path) -> None:
    storage = RunStorage(str(tmp_path))
    for day in range(1, 11):
        await storage.create_run("valid", {"timestamp": f"2026-01-{day:02d}"})
    bad = tmp_path / "bad-001.json"
    bad.write_text(json.dumps({"runId": "bad-001", "timestamp": "2026-02-01", "status": "broken"}), encoding="utf-8")

    first = await fetch_recent_run_page(storage, [], None)
    second = await fetch_recent_run_page(storage, [], None, page=2)
    assert first.has_next and len(first.contexts) == 10
    assert first.contexts[0]["run_id"] == "bad-001"
    assert first.contexts[0]["recovery_file"] == "results/bad-001.json"
    assert first.contexts[0]["recovery_error"]
    assert not second.has_next
    assert [item["run_id"] for item in second.contexts] == ["valid-001"]

"""Framework-independent checkpointed execution shared by every run workflow."""
import asyncio
from datetime import UTC, datetime
from typing import Any

from lib.query_errors import safe_error_message
from lib.query_processor import QueryProcessor, RunConfig
from lib.storage import RunStorage

USER_CANCELLATION = "Run cancelled by user"


async def execute_persisted_run(
    processor: QueryProcessor, storage: RunStorage, config: RunConfig,
    initial: dict[str, Any],
) -> dict[str, Any]:
    """Execute an already reserved run and persist each accepted iteration."""
    run_id = initial["runId"]

    async def persist(snapshot: dict[str, Any]) -> None:
        await storage.save_run(run_id, {**snapshot, "runId": run_id})

    try:
        result = await processor.execute_run(config, existing_run=initial, progress_callback=persist)
        result.update(runId=run_id, status="completed", updatedAt=datetime.now(UTC).isoformat())
        await persist(result)
        return await storage.get_run(run_id)
    except (Exception, asyncio.CancelledError) as exc:
        if isinstance(exc, asyncio.CancelledError):
            user_requested = exc.args == (USER_CANCELLATION,)
            status = "cancelled" if user_requested else "interrupted"
            message = USER_CANCELLATION if user_requested else "Run interrupted before completion"
        else:
            status = "failed"
            message = safe_error_message(exc)

        def record_terminal(latest: dict[str, Any]) -> None:
            if latest.get("status") != "completed":
                latest.update(status=status, lastError=message, updatedAt=datetime.now(UTC).isoformat())

        await storage.update_run(run_id, record_terminal)
        raise

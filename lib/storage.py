"""
Storage Module - Arsenal Module
Filesystem-based run persistence
Copy-paste ready: Just provide results_root path
"""

import asyncio
import inspect
import json
import logging
import os
import re
import stat
import tempfile
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lib.measurements import RunRecord
from lib.validation import ExperimentRecord

STRICT_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+-\d{3,}$")
LEGACY_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,120}$")
EXPERIMENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

MAX_METADATA_CACHE_ENTRIES = 5000

logger = logging.getLogger(__name__)


def _guard_data_path(path: Path) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Symbolic links are not supported in data records")


def _read_json(path: Path) -> object:
    _guard_data_path(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if os.open in os.supports_dir_fd:
        directory = os.open(path.parent, flags | os.O_DIRECTORY)
        try:
            descriptor = os.open(path.name, flags, dir_fd=directory)
        finally:
            os.close(directory)
    else:
        descriptor = os.open(path, flags)
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise ValueError("Data record is not a regular file")
    with os.fdopen(descriptor, encoding="utf-8") as handle:
        return json.load(handle)


async def _finish_write[WriteResult](writing: asyncio.Future[WriteResult]) -> WriteResult:
    """Hold the storage lock until the disk write ends, even on cancellation."""
    cancelled = False
    while not writing.done():
        try:
            await asyncio.shield(writing)
        except asyncio.CancelledError:
            cancelled = True
    result = writing.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


class RunStorage:
    """Storage manager for experimental runs"""

    def __init__(self, results_root: str) -> None:
        self.results_root = Path(results_root)
        self._write_lock = asyncio.Lock()
        # Atomic replacement changes inode even if the timestamp and size match.
        self._metadata_cache: dict[str, tuple[tuple[int, int, int, int], dict[str, Any] | None]] = {}

    def _cached_metadata(
        self,
        path: Path,
        loader: Callable[[], dict[str, Any] | None],
    ) -> dict[str, Any] | None:
        """Return parsed metadata for path, reusing the cache when unchanged."""
        try:
            stat = path.stat()
        except OSError:
            self._metadata_cache.pop(str(path), None)
            return None

        key = str(path)
        identity = (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        cached = self._metadata_cache.get(key)
        if cached is not None and cached[0] == identity:
            return cached[1]

        metadata = loader()
        if len(self._metadata_cache) >= MAX_METADATA_CACHE_ENTRIES:
            excess = len(self._metadata_cache) - MAX_METADATA_CACHE_ENTRIES + 1
            for k in list(self._metadata_cache.keys())[:excess]:
                self._metadata_cache.pop(k, None)
        self._metadata_cache[key] = (identity, metadata)
        return metadata

    @staticmethod
    def _sanitize_base_name(raw: str) -> str:
        sanitized = re.sub(r'[^a-zA-Z0-9_-]', '', raw)
        sanitized = re.sub(r'-\d{3,}$', '', sanitized)
        return sanitized or "run"

    def _next_run_id(self, base: str) -> str:
        numbers: list[int] = []
        if self.results_root.exists():
            pattern = re.compile(rf'^{re.escape(base)}-(\d{{3,}})$')
            for entry in self.results_root.iterdir():
                name = entry.stem if entry.suffix == ".json" else entry.name
                match = pattern.fullmatch(name)
                if match:
                    numbers.append(int(match.group(1)))
        next_number = max(numbers) + 1 if numbers else 1
        return f"{base}-{next_number:03d}"

    async def ensure_results_dir(self) -> None:
        """Ensure results directory exists"""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: self.results_root.mkdir(parents=True, exist_ok=True))

    def _run_paths(self) -> dict[str, Path]:
        if not self.results_root.exists():
            return {}
        paths: dict[str, Path] = {}
        for entry in self.results_root.iterdir():
            if entry.suffix == ".json":
                run_id, path = entry.stem, entry
            elif entry.is_symlink() or entry.is_dir():
                run_id, path = entry.name, entry / "run.json"
                if not (entry.is_symlink() or path.is_symlink() or path.exists()):
                    continue
            else:
                continue
            if (STRICT_RUN_ID_PATTERN.fullmatch(run_id) or LEGACY_RUN_ID_PATTERN.fullmatch(run_id)) and (
                run_id not in paths or path == entry
            ):
                paths[run_id] = path
        return paths

    @staticmethod
    def _validate_record(data: object, run_id: str) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError(f"Invalid stored record {run_id}; original file preserved.")
        embedded_id = data.get("runId")
        if embedded_id is not None and embedded_id != run_id:
            raise ValueError(f"Stored run ID does not match {run_id}; original file preserved.")
        record = {**data, "runId": run_id}
        try:
            RunRecord.model_validate(record)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid stored record {run_id}; original file preserved.") from exc
        return record

    async def migrate_legacy_run_ids(self) -> dict[str, str]:
        """Create recoverable strict copies while retaining each legacy original."""
        await self.ensure_results_dir()
        async with self._write_lock:
            return await _finish_write(asyncio.create_task(asyncio.to_thread(self._migrate_legacy_run_ids)))

    def _migrate_legacy_run_ids(self) -> dict[str, str]:
        mapped: dict[str, str] = {}
        aliases = self._legacy_aliases()
        for source_id, source_path in sorted(self._run_paths().items()):
            if STRICT_RUN_ID_PATTERN.fullmatch(source_id):
                continue
            if source_id in aliases:
                if len(aliases[source_id]) == 1:
                    mapped[source_id] = aliases[source_id][0]
                continue
            try:
                original = self._validate_record(_read_json(source_path), source_id)
                base = self._sanitize_base_name(source_id)
                for _ in range(20):
                    strict_id = self._next_run_id(base)
                    path = self.results_root / f"{strict_id}.json"
                    copy = {**original, "runId": strict_id, "legacyRunId": source_id}
                    if self._atomic_write(path, copy, create_only=True):
                        mapped[source_id] = strict_id
                        break
                else:
                    raise ValueError("Unable to reserve a strict run ID")
            except (OSError, ValueError, RecursionError):
                logger.warning("Could not create a strict copy of %s; original preserved", source_id)
        return mapped

    def _atomic_write(self, target_path: Path, data: dict[str, Any], create_only: bool = False) -> bool:
        """
        Internal sync method. Write JSON to target_path atomically.

        If create_only is True, the write will not overwrite an existing file.
        It prefers a hard-link commit and falls back to an exclusive-name
        reservation on filesystems without hard-link support.

        Returns True on success, False if create_only=True and the file exists.
        """
        _guard_data_path(target_path)
        fd, tmp_path = tempfile.mkstemp(dir=str(self.results_root), suffix=".tmp")
        try:
            with os.fdopen(fd, 'w', encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                
            if create_only:
                try:
                    # Try hard link first (strictly atomic)
                    os.link(tmp_path, target_path)
                    return True
                except FileExistsError:
                    return False
                except OSError:
                    # Fallback for filesystems without hard links.
                    # Use exclusive open ('x') to reserve the file name, then
                    # replace it with the fully-written temp file.
                    try:
                        with open(target_path, 'x'):
                            pass
                    except FileExistsError:
                        return False
                    try:
                        os.replace(tmp_path, target_path)
                    except Exception:
                        try:
                            os.unlink(target_path)
                        except OSError:
                            pass
                        raise
                    return True
            else:
                # Normal save, overwrite is fine
                os.replace(tmp_path, target_path)
                return True
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    async def create_run(self, model_name: str, run_data: dict[str, Any]) -> str:
        """
        Reserve a unique run ID, stamp it on run_data, and persist atomically.

        This prefers a hard-link commit that never exposes a placeholder file.
        On filesystems without hard-link support it falls back to reserving the
        final name with ``open('x')`` before replacing it with the temp file.

        Args:
            model_name: Model identifier (used to derive the run ID base).
            run_data: Complete run data; ``runId`` is set before writing.

        Returns:
            The generated run ID.
        """
        await self.ensure_results_dir()
        loop = asyncio.get_running_loop()

        def _create_and_save() -> str:
            sanitized = self._sanitize_base_name(model_name)

            for _ in range(20):
                run_id = self._next_run_id(sanitized)
                run_file = self.results_root / f"{run_id}.json"
                
                target_data = run_data.copy()
                target_data["runId"] = run_id

                if self._atomic_write(run_file, self._validate_record(target_data, run_id), create_only=True):
                    # Successfully written!
                    run_data["runId"] = run_id
                    return run_id
                # Otherwise ID taken, continue loop
                
            raise RuntimeError("Failed to generate and save unique Run ID after multiple attempts")

        return await loop.run_in_executor(None, _create_and_save)

    async def update_run(self, run_id: str, change: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
        """Serialize read-modify-write within this single-process store."""
        async with self._write_lock:
            latest = await self.get_run(run_id)
            change(latest)
            await self._write_run(run_id, latest)
            return latest

    async def save_run(self, run_id: str, run_data: dict[str, Any]) -> None:
        """Save an execution snapshot while preserving independently derived fields."""
        async with self._write_lock:
            merged = dict(run_data)
            try:
                latest = await self.get_run(run_id)
            except FileNotFoundError:
                latest = {}
            for key in ("insights", "narrative", "narrativeEvidenceHash", "legacyRunId"):
                if key in latest:
                    merged[key] = latest[key]
            # Concurrent iteration callbacks may arrive out of order.
            if len(latest.get("responses", [])) > len(merged.get("responses", [])):
                for key in ("responses", "summary", "completedIterations"):
                    if key in latest:
                        merged[key] = latest[key]
            await self._write_run(run_id, merged)

    async def _write_run(self, run_id: str, run_data: dict[str, Any]) -> None:
        """
        Save run data to filesystem (flat file preference)

        Args:
            run_id: Unique run identifier
            run_data: Complete run data
        """
        # Validate before building any path: get_run() does the same, and an
        # unvalidated id here is an arbitrary-file-write primitive.
        if not isinstance(run_id, str) or not STRICT_RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("Invalid run_id")

        await self.ensure_results_dir()

        loop = asyncio.get_running_loop()

        # Determine target file (Flat file only)
        # Legacy folders are no longer supported for new writes (migration required)
        run_file = self.results_root / f"{run_id}.json"

        def _write() -> None:
            record = self._validate_record(run_data, run_id)
            self._atomic_write(run_file, record)

        await _finish_write(loop.run_in_executor(None, _write))

    @staticmethod
    def _parse_timestamp(value: object) -> datetime:
        # Invalid or unknown values sort after dated runs.
        sentinel = datetime.min.replace(tzinfo=UTC)
        if not isinstance(value, str) or not value:
            return sentinel
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return sentinel
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)

    def _run_metadata(self, run_id: str, path: Path) -> dict[str, Any]:
        result: dict[str, Any] = {
            "runId": run_id,
            "filePath": f"results/{path.relative_to(self.results_root).as_posix()}",
            "status": "unknown",
        }
        try:
            data = _read_json(path)
        except (OSError, ValueError, RecursionError):
            return {**result, "recoveryError": "Unable to read a regular JSON record at this path."}
        if isinstance(data, dict):
            result.update(
                timestamp=data.get("timestamp"),
                modelName=data.get("modelName", "Unknown"),
                paradoxId=data.get("paradoxId", "Unknown"),
                iterationCount=data.get("iterationCount", 0),
            )
        try:
            record = self._validate_record(data, run_id)
        except ValueError as exc:
            return {**result, "recoveryError": str(exc)}
        if not STRICT_RUN_ID_PATTERN.fullmatch(run_id):
            return {**result, "recoveryError": "Create a strict-ID copy with the legacy recovery command."}
        result.update(
            experimentId=record.get("experimentId"),
            status=record.get("status", "unknown"),
            legacyRunId=record.get("legacyRunId"),
        )
        return result

    def _list_run_metadata(self) -> list[dict[str, Any]]:
        records = []
        for run_id, path in self._run_paths().items():
            if path.is_symlink() or path.parent.is_symlink():
                metadata = self._run_metadata(run_id, path)
            else:
                metadata = self._cached_metadata(path, lambda: self._run_metadata(run_id, path))
            if metadata:
                records.append(metadata)
        return records

    def _legacy_aliases(self, records: list[dict[str, Any]] | None = None) -> dict[str, list[str]]:
        aliases: dict[str, list[str]] = {}
        for metadata in self._list_run_metadata() if records is None else records:
            legacy_id = metadata.get("legacyRunId")
            if isinstance(legacy_id, str) and LEGACY_RUN_ID_PATTERN.fullmatch(legacy_id) and (
                not STRICT_RUN_ID_PATTERN.fullmatch(legacy_id)
            ):
                aliases.setdefault(legacy_id, []).append(metadata["runId"])
        return aliases

    async def list_runs(self) -> list[dict[str, Any]]:
        """List saved runs and degraded records without opening them in the UI."""
        def _list() -> list[dict[str, Any]]:
            records = self._list_run_metadata()
            aliases = self._legacy_aliases(records)
            visible = [record for record in records if len(aliases.get(record["runId"], [])) != 1]
            return sorted(
                visible,
                key=lambda item: (self._parse_timestamp(item.get("timestamp")), item["runId"]),
                reverse=True,
            )

        return await asyncio.to_thread(_list)

    async def list_incomplete_runs(self) -> list[dict[str, Any]]:
        """Return validated running snapshots for startup reconciliation."""
        snapshots = []
        for metadata in reversed(await self.list_runs()):
            if metadata["status"] != "running":
                continue
            try:
                snapshots.append(await self.get_run(metadata["runId"]))
            except (OSError, ValueError):
                logger.warning("Could not recover run %s; original preserved", metadata["runId"])
        return snapshots

    async def resolve_read_id(self, run_id: str) -> str:
        """Resolve a strict ID or an unambiguous migrated legacy reference."""
        if isinstance(run_id, str):
            if STRICT_RUN_ID_PATTERN.fullmatch(run_id):
                return run_id
            if LEGACY_RUN_ID_PATTERN.fullmatch(run_id):
                aliases = await asyncio.to_thread(self._legacy_aliases)
                matches = aliases.get(run_id, [])
                if len(matches) == 1:
                    return matches[0]
        raise ValueError("Invalid run_id")

    async def get_run(self, run_id: str) -> dict[str, Any]:
        """Read validated evidence without changing the original file."""
        strict_id = await self.resolve_read_id(run_id)

        def _read() -> dict[str, Any]:
            flat = self.results_root / f"{strict_id}.json"
            path = flat if flat.is_symlink() or flat.exists() else self.results_root / strict_id / "run.json"
            _guard_data_path(path)
            try:
                data = _read_json(path)
            except FileNotFoundError as exc:
                raise FileNotFoundError(f"Run {strict_id} not found") from exc
            except (OSError, ValueError, RecursionError) as exc:
                raise ValueError(f"Unable to read run {strict_id}; original file preserved.") from exc
            return self._validate_record(data, strict_id)

        return await asyncio.to_thread(_read)

class ExperimentStorage:
    """Storage manager for defined experiments"""

    def __init__(self, experiments_root: str) -> None:
        self._claim_lock = asyncio.Lock()
        self.experiments_root = Path(experiments_root)

    async def claim_experiment(self, exp_id: str) -> dict[str, Any]:
        """Claim a pending manifest once in the supported single process."""
        async with self._claim_lock:
            data = await self.get_experiment(exp_id)
            if data.get("status") not in {"pending", "interrupted", "failed", "partial"}:
                raise ValueError("Experiment is already running or completed")
            data["status"] = "running"
            data["executionActive"] = True
            await self.save_experiment(exp_id, data)
            return data

    async def update_experiment(self, exp_id: str, mutate: Callable[[dict[str, Any]], Awaitable[None] | None]) -> dict[str, Any]:
        """Serialize manifest edits in the supported single-process deployment."""
        async with self._claim_lock:
            data = await self.get_experiment(exp_id)
            result = mutate(data)
            if inspect.isawaitable(result):
                await result
            await self.save_experiment(exp_id, data)
            return data

    async def ensure_dir(self) -> None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: self.experiments_root.mkdir(parents=True, exist_ok=True))

    @staticmethod
    def _validate_manifest(data: object, exp_id: str) -> dict[str, Any]:
        if not isinstance(data, dict) or data.get("id") != exp_id:
            raise ValueError(f"Stored experiment ID does not match {exp_id}; original file preserved.")
        try:
            ExperimentRecord.model_validate(data)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid experiment manifest {exp_id}; original file preserved.") from exc
        if "executionActive" in data and type(data["executionActive"]) is not bool:
            raise ValueError(f"Invalid execution state for {exp_id}; original file preserved.")
        return data

    def _read_manifest(self, exp_id: str) -> dict[str, Any]:
        path = self.experiments_root / f"{exp_id}.json"
        try:
            data = _read_json(path)
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Experiment {exp_id} not found") from exc
        except (OSError, ValueError, RecursionError) as exc:
            raise ValueError(f"Unable to read experiment {exp_id}; original file preserved.") from exc
        return self._validate_manifest(data, exp_id)

    async def save_experiment(self, exp_id: str, exp_data: dict[str, Any]) -> None:
        if not isinstance(exp_id, str) or not EXPERIMENT_ID_PATTERN.fullmatch(exp_id):
            raise ValueError("Invalid experiment ID format")
        self._validate_manifest(exp_data, exp_id)
        await self.ensure_dir()
        loop = asyncio.get_running_loop()
        exp_file = self.experiments_root / f"{exp_id}.json"

        def _write() -> None:
            _guard_data_path(exp_file)
            fd, tmp_path = tempfile.mkstemp(
                dir=str(self.experiments_root), suffix=".tmp"
            )
            try:
                with os.fdopen(fd, 'w', encoding="utf-8") as f:
                    json.dump(exp_data, f, indent=2)
                os.replace(tmp_path, str(exp_file))
            except BaseException:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise

        await _finish_write(loop.run_in_executor(None, _write))

    async def get_experiment(self, exp_id: str) -> dict[str, Any]:
        if not isinstance(exp_id, str) or not EXPERIMENT_ID_PATTERN.fullmatch(exp_id):
            raise ValueError("Invalid exp_id")
        return await asyncio.to_thread(self._read_manifest, exp_id)

    async def list_experiments(self) -> list[dict[str, Any]]:
        def _list() -> list[dict[str, Any]]:
            if not self.experiments_root.exists():
                return []

            manifests = []
            for entry in sorted(self.experiments_root.iterdir()):
                if entry.suffix != ".json" or not EXPERIMENT_ID_PATTERN.fullmatch(entry.stem):
                    continue
                try:
                    manifests.append(self._read_manifest(entry.stem))
                except (OSError, ValueError) as exc:
                    logger.warning("Skipping experiment %s: %s", entry.name, exc)
            return manifests

        return await asyncio.to_thread(_list)

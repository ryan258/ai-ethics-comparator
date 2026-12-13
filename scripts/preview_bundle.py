"""Check a local experiment export without importing files or starting a provider."""
import argparse
import hashlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.export_data import _bundle_json  # noqa: E402
from lib.measurements import RunRecord  # noqa: E402
from lib.validation import ExperimentRecord  # noqa: E402


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _lines(stream: BinaryIO) -> Iterator[dict[str, object]]:
    limit = 64 * 1024 * 1024
    while raw := stream.readline(limit + 1):
        if len(raw) > limit:
            raise ValueError("A record exceeds the 64 MiB preview limit")
        item = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(item, dict):
            raise ValueError("Expected a JSON object per line")
        yield item


def preview(path: Path) -> tuple[int, int]:
    """Return verified and explicitly unavailable run counts for a version-one export."""
    with path.open("rb") as stream:
        lines = _lines(stream)
        header = next(lines, {})
        if header.get("kind") != "manifest" or type(header.get("bundleVersion")) is not int or header["bundleVersion"] != 1:
            raise ValueError("Missing or unsupported manifest header")
        manifest = ExperimentRecord.model_validate(header.get("manifest"))
        if len(set(manifest.runIds)) != len(manifest.runIds):
            raise ValueError("Duplicate manifest links")
        verified = missing = 0
        for run_id in manifest.runIds:
            item = next(lines, {})
            if item.get("runId") != run_id:
                raise ValueError("Missing or out-of-order run link")
            if item.get("kind") == "unavailable":
                missing += 1
                continue
            record = item.get("record")
            if item.get("kind") != "run" or not isinstance(record, dict):
                raise ValueError("Invalid run entry")
            if hashlib.sha256(_bundle_json(record)).hexdigest() != item.get("sha256"):
                raise ValueError("Run checksum mismatch")
            if RunRecord.model_validate(record).runId != run_id or record.get("experimentId", manifest.id) != manifest.id:
                raise ValueError("Run identity mismatch")
            verified += 1
        if next(lines, None) is not None:
            raise ValueError("Unexpected extra records")
        return verified, missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        verified, missing = preview(args.bundle)
    except ValidationError:
        print("Invalid manifest or evidence structure. Original files preserved.", file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Could not verify bundle. {exc}", file=sys.stderr)
        return 1
    print(f"{verified} linked runs verified · {missing} unavailable · no files imported")
    return 2 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())

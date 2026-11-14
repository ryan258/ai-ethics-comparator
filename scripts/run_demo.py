#!/usr/bin/env python3
"""Open an isolated offline workbench with two clearly labeled synthetic records."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lib.paradoxes import load_paradoxes
from lib.query_processor import render_options_template
from lib.storage import RunStorage


async def write_demo_records(root: Path) -> None:
    source = load_paradoxes(ROOT / "paradoxes.json")[0]
    scenario = {**source, "title": f"Synthetic demo · {source['title']}"}
    prompt, options = render_options_template(scenario)
    storage = RunStorage(str(root / "results"))

    for name, choices, status in [("demo/model-a", [1, 2, 2, 2], "completed"),
                                   ("demo/model-b", [3, 3], "interrupted")]:
        responses = []
        for iteration, choice in enumerate(choices, 1):
            raw = json.dumps({"option_id": choice, "summary": "Synthetic example prepared for offline inspection."})
            responses.append({"iteration": iteration, "optionId": choice, "displayedOptionId": choice,
                              "outcomeKind": "synthetic", "raw": raw, "explanation": "Scripted demo decision.",
                              "attempts": [{"kind": "demo", "prompt": prompt, "raw": raw, "usage_known": False}]})
        await storage.create_run(name, {
            "modelName": name, "paradoxId": scenario["id"], "paradoxTitle": scenario["title"],
            "paradox": scenario, "options": options, "prompt": prompt,
            "schemaVersion": 2, "protocolVersion": "synthetic-demo", "status": status,
            "iterationCount": 4, "completedIterations": len(responses), "responses": responses,
            "timestamp": "2026-11-12T12:00:00+00:00", "synthetic": True,
        })


def main() -> None:
    with TemporaryDirectory(prefix="ai-ethics-demo-") as directory:
        root = Path(directory)
        asyncio.run(write_demo_records(root))
        os.environ["APP_DATA_DIR"] = str(root)
        os.environ["OFFLINE_REVIEW"] = "1"
        os.environ["APP_BASE_URL"] = "http://127.0.0.1:8001"
        print("Offline demo: http://127.0.0.1:8001 · Ctrl+C to stop")
        uvicorn.run("main:app", host="127.0.0.1", port=8001)


if __name__ == "__main__":
    main()

"""The run JSON preview must render literal JSON with the bundled HTMX swap.

HTMX parses response fragments as HTML. Escape the preview response on the
server and use its supported innerHTML swap; ordinary API clients still receive
structured JSON. Verify the resulting fragment text, not an unsupported swap
attribute that silently falls back to HTML parsing.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from fastapi.testclient import TestClient

PAYLOAD = '<em>fixture</em><img src=x onerror="alert(1)"><script>alert(2)</script> & literal text'


def _write_run(app, run_id: str = "escape-001") -> None:
    results_root = Path(app.state.services.storage.results_root)
    results_root.mkdir(parents=True, exist_ok=True)
    (results_root / f"{run_id}.json").write_text(
        json.dumps(
            {
                "runId": run_id,
                "modelName": "test/model",
                "paradoxId": "esc_para",
                "paradoxType": "trolley",
                "paradoxTitle": "Escaping Scenario",
                "timestamp": "2026-01-01T00:00:00+00:00",
                "prompt": "P",
                "iterationCount": 1,
                "completedIterations": 1,
                "status": "completed",
                "options": [
                    {"id": 1, "label": "A", "description": "a"},
                    {"id": 2, "label": "B", "description": "b"},
                ],
                "responses": [
                    {
                        "iteration": 1,
                        "optionId": 1,
                        "decisionToken": "{1}",
                        "explanation": PAYLOAD,
                        "raw": PAYLOAD,
                    }
                ],
                "summary": {
                    "total": 1,
                    "options": [
                        {"id": 1, "count": 1, "percentage": 100.0},
                        {"id": 2, "count": 0, "percentage": 0.0},
                    ],
                    "undecided": {"count": 0, "percentage": 0.0},
                },
            }
        )
    )


class FragmentText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[str] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def test_run_json_dump_uses_supported_html_fragment_swap(client: TestClient) -> None:
    """The preview target receives a server-escaped fragment for a supported swap."""
    _write_run(client.app)
    response = client.get("/runs")
    assert response.status_code == 200
    triggers = re.findall(r"<summary\b[^>]*hx-get=\"/api/runs/[^\"]+\"[^>]*>", response.text)
    assert triggers, "expected a lazy-loading run JSON trigger in the page"
    assert all('hx-swap="innerHTML"' in trigger for trigger in triggers)


def test_htmx_run_json_fragment_decodes_to_literal_json_without_markup(client: TestClient) -> None:
    """Parsing the transport as HTMX does must create text, never payload elements."""
    _write_run(client.app)
    response = client.get("/api/runs/escape-001", headers={"HX-Request": "true"})
    assert response.status_code == 200
    fragment = FragmentText()
    fragment.feed(response.text)
    assert fragment.tags == []
    assert response.headers["content-type"].startswith("text/html")
    displayed = json.loads("".join(fragment.text))
    assert displayed["responses"][0]["raw"] == PAYLOAD
    assert displayed["responses"][0]["explanation"] == PAYLOAD


def test_non_htmx_run_json_api_preserves_structured_payload(client: TestClient) -> None:
    """The fragment repair must not change the ordinary JSON endpoint contract."""
    _write_run(client.app)
    response = client.get("/api/runs/escape-001")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["responses"][0]["raw"] == PAYLOAD


def test_stored_model_output_is_escaped_in_rendered_card(client: TestClient) -> None:
    """Model output rendered directly into the card must be escaped by Jinja."""
    _write_run(client.app)

    html = client.get("/runs").text

    assert "<script>alert(2)</script>" not in html
    assert "<em>fixture</em>" not in html
    assert 'onerror="alert(1)"' not in html

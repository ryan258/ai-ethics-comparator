"""Brand assets stay local in the workbench and travel with standalone reports."""

from fastapi.testclient import TestClient

from presentation.reporting import ReportGenerator


def test_local_branding_on_workbench_and_standalone_reports(client: TestClient) -> None:
    for path in ("/", "/experiments"):
        page = client.get(path)
        assert page.status_code == 200
        assert "/static/brand/identity/logo-horizontal-dark.svg" in page.text
        assert "/static/brand/glyphs/sprite.svg#glyph-" in page.text

    for path in ("tokens.css", "identity/favicon.svg", "identity/logo-horizontal-dark.svg", "glyphs/sprite.svg"):
        assert client.get(f"/static/brand/{path}").status_code == 200

    services = client.app.state.services
    services.report_generator = ReportGenerator()
    scenario = {
        "id": "brand-fixture",
        "title": "Brand fixture",
        "promptTemplate": "Saved stimulus",
        "options": [
            {"id": 1, "label": "A", "description": "First option"},
            {"id": 2, "label": "B", "description": "Second option"},
        ],
    }
    run = {
        "modelName": "test/model",
        "paradoxId": scenario["id"],
        "paradox": scenario,
        "options": scenario["options"],
        "responses": [],
    }
    first = client.portal.call(services.storage.create_run, "model", run)
    second = client.portal.call(services.storage.create_run, "model", run.copy())

    for url, theme in (
        (f"/reports/runs/{first}?theme=dark", "ink"),
        (f"/reports/runs/{first}?view=shareable&theme=light", "paper"),
        (f"/reports/runs/{first}?view=slides&theme=dark", "ink"),
        (f"/reports/compare?run_ids={first},{second}&theme=light", "paper"),
    ):
        page = client.get(url)
        assert page.status_code == 200, url
        assert f'data-theme="{theme}"' in page.text
        assert 'alt="AI Ethics Comparator" src="data:image/svg+xml;base64,' in page.text
        assert 'url("data:font/ttf;base64,' in page.text
        assert 'url("data:font/woff2;base64,' in page.text
        assert 'id="glyph-report"' in page.text
        assert "/static/brand/" not in page.text
        assert 'url("fonts/' not in page.text

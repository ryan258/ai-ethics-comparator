import asyncio

from httpx import ASGITransport, AsyncClient

import main
from lib.config import AppConfig

SCENARIO = "borges_forking_deployment"


def test_matrix_preview_is_read_only_and_freezes_the_executed_plan(client, monkeypatch):
    request = {
        "title": "Matched run",
        "paradoxIds": [SCENARIO],
        "conditions": [{"modelName": "test/model"}, {"modelName": "test/other", "iterations": 2}],
    }
    assert client.post("/api/experiments/preview", json={**request, "paradoxIds": [SCENARIO, SCENARIO]}).status_code == 422
    assert client.post("/api/experiments", json={**request, "paradoxIds": ["unknown"]}).status_code == 400
    assert client.post("/api/experiments", json={**request, "conditions": [
        {"modelName": "test/model", "iterations": 51},
    ]}).status_code == 400
    preview = client.post("/api/experiments/preview", json=request).json()
    assert client.get("/api/experiments").json() == []
    assert preview["runs"] == 2
    assert preview["primaryIterations"] == 12
    assert preview["maximumProviderRequests"] > preview["primaryIterations"]
    assert preview["conditions"][0]["shuffleSeed"] == preview["conditions"][1]["shuffleSeed"]
    assert len(preview["promptPreview"]) == preview["runs"]
    assert preview["promptPreview"][0]["optionOrder"] == preview["promptPreview"][1]["optionOrder"]

    manifest = client.post("/api/experiments", json=request).json()
    assert manifest["scenarioSnapshots"] == preview["scenarioSnapshots"]
    assert manifest["conditions"] == preview["conditions"]
    runner = client.app.state.services.experiment_runner
    provider_request_limit = runner.max_provider_requests
    runner.max_provider_requests = 1
    assert client.post("/api/experiments/preview", json=request).status_code == 400
    assert client.post(f"/api/experiments/{manifest['id']}/execute").status_code == 409
    assert client.get(f"/api/experiments/{manifest['id']}").json()["status"] == "pending"
    runner.max_provider_requests = provider_request_limit

    def unavailable_catalog(*args):
        raise AssertionError("A frozen plan must not read the current catalog")

    async def blocked_provider(*args, **kwargs):
        await asyncio.Future()

    monkeypatch.setattr(main, "load_paradoxes", unavailable_catalog)
    monkeypatch.setattr(client.app.state.services.query_processor.ai_service, "get_model_response", blocked_provider)
    assert client.post(f"/api/experiments/{manifest['id']}/execute").status_code == 202


async def test_resume_waits_for_durable_cancel_in_same_process(app, monkeypatch):
    first_started = asyncio.Event()
    worker_interrupted = asyncio.Event()
    finish_worker = asyncio.Event()
    second_started = asyncio.Event()
    resume_arrived = asyncio.Event()
    run_count = 0

    async def worker(_processor, storage, _config, initial):
        nonlocal run_count
        run_count += 1
        if run_count == 1:
            first_started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                await storage.update_run(initial["runId"], lambda latest: latest.update(status="interrupted"))
                worker_interrupted.set()
                await finish_worker.wait()
                raise
        second_started.set()
        await asyncio.Future()

    async def observed_app(scope, receive, send):
        if scope["type"] == "http" and scope["path"].endswith("/resume"):
            resume_arrived.set()
        await app(scope, receive, send)

    monkeypatch.setattr(main, "execute_persisted_run", worker)
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=observed_app), base_url="http://localhost",
    ) as client:
        query = await client.post("/api/query", json={
            "paradoxId": SCENARIO, "modelName": "test/model", "iterations": 1,
        })
        assert query.status_code == 202
        run_id = query.json()["runId"]
        await asyncio.wait_for(first_started.wait(), 2)
        cancel = asyncio.create_task(client.post(f"/api/runs/{run_id}/cancel"))
        await asyncio.wait_for(worker_interrupted.wait(), 2)
        assert app.state.services.transitions.locked()
        resume = asyncio.create_task(client.post(f"/api/runs/{run_id}/resume"))
        try:
            await asyncio.wait_for(resume_arrived.wait(), 2)
            assert not resume.done()
        finally:
            finish_worker.set()
            await asyncio.gather(cancel, resume)
        assert cancel.result().json()["status"] == "cancelled"
        assert resume.result().json()["status"] == "running"
        await asyncio.wait_for(second_started.wait(), 2)
        assert (await client.get(f"/api/runs/{run_id}")).json()["status"] == "running"


async def test_cancelling_condition_does_not_stop_later_batch(app, monkeypatch):
    first_started = asyncio.Event()
    second_started = asyncio.Event()

    async def provider(model_name, *args, **kwargs):
        if model_name == "test/first":
            first_started.set()
            await asyncio.Future()
        second_started.set()
        return (
            '{"option_id":1,"summary":"Reason","value_priorities":["Duty"],'
            '"key_assumptions":["Assumption"],"main_risk":"Risk",'
            '"switch_condition":"Condition","evidence_needed":"Evidence"}',
            {},
        )

    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://localhost",
    ) as client:
        services = app.state.services
        services.experiment_runner.max_concurrent_conditions = 1
        monkeypatch.setattr(services.query_processor.ai_service, "get_model_response", provider)
        manifest = (await client.post("/api/experiments", json={
            "title": "Cancel one condition", "paradoxIds": [SCENARIO],
            "conditions": [{"modelName": f"test/{name}", "iterations": 1} for name in ("first", "second")],
        })).json()
        manifest_route = f"/api/experiments/{manifest['id']}"
        assert (await client.post(f"{manifest_route}/execute")).status_code == 202
        task = app.state.active_run_tasks[manifest["id"]]
        await asyncio.wait_for(first_started.wait(), 2)
        first = (await client.get(manifest_route)).json()["runIds"][0]
        cancelled = await client.post(f"/api/runs/{first}/cancel")
        assert cancelled.json()["status"] == "cancelled"
        await asyncio.wait_for(second_started.wait(), 2)
        await asyncio.wait_for(task, 2)
        result = (await client.get(manifest_route)).json()
        assert result["status"] == "interrupted"
        assert list(result["conditionStates"].values()) == ["cancelled", "completed"]


async def test_offline_review_keeps_saved_evidence_and_blocks_paid_routes(tmp_path):
    offline = main.create_app(AppConfig(
        APP_DATA_DIR=tmp_path, OFFLINE_REVIEW=True,
        OPENROUTER_API_KEY=None, OPENROUTER_BASE_URL=None, APP_BASE_URL=None,
    ))
    async with offline.router.lifespan_context(offline), AsyncClient(
        transport=ASGITransport(app=offline), base_url="http://localhost",
    ) as client:
        stored_id = await offline.state.services.storage.create_run("test/model", {
            "modelName": "test/model", "status": "completed", "responses": [],
        })
        evidence = await client.get(f"/api/runs/{stored_id}")
        assert evidence.status_code == 200
        assert evidence.headers["Cache-Control"] == "no-store"
        assert "HX-Request" in evidence.headers["Vary"]
        assert (await client.get("/health")).json()["providerReady"] is False
        assert (await client.post("/api/query", json={"modelName": "test/model", "paradoxId": SCENARIO})).status_code == 503

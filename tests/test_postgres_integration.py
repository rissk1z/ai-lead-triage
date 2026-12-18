"""API integration tests against an isolated schema on a real PostgreSQL server."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from lead_triage.api import create_app
from lead_triage.config import Settings


@pytest.fixture
def postgres_url(tmp_path, monkeypatch):
    raw = os.getenv("TEST_POSTGRES_URL")
    if not raw:
        pytest.skip("Set TEST_POSTGRES_URL to a disposable PostgreSQL test database")
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    schema = f"lead_test_{uuid4().hex}"
    base = make_url(raw)
    engine = create_engine(base)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    try:
        # A generated identifier and a schema confined to this test.
        scoped = base.update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("AGENT_DATABASE_URL", scoped.render_as_string(hide_password=False))
        monkeypatch.chdir(Path(__file__).resolve().parents[1])
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")  # repeated deployments are a no-op
        yield scoped.render_as_string(hide_password=False)
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


@pytest.fixture
def api(postgres_url, tmp_path):
    cfg = Settings(
        use_mock_llm=True,
        db_path=tmp_path / "legacy.db",
        agent_db_path=tmp_path / "unused-agent.db",
        agent_database_url=postgres_url,
        agent_tenant_tokens={"a": "review-a", "b": "review-b"},
        agent_intake_tenant_tokens={"a": "intake-a"},
    )
    with TestClient(create_app(cfg)) as client:
        yield client
    assert not cfg.agent_db_path.exists()


def bearer(value):
    return {"Authorization": f"Bearer {value}"}


def post_lead(api, delivery_id, message="Need a Telegram bot for appointment requests.", who="intake-a"):
    return api.post("/agent/intake", headers=bearer(who), json={
        "delivery_id": delivery_id, "source": "site", "name": "Ada",
        "contact": "ada@example.test", "message": message,
    })


def decide(api, pid):
    return api.post(f"/agent/proposals/{pid}/decision", headers=bearer("review-a"),
                    json={"decision": "approve"})


def test_tenant_roles_replay_and_history(api):
    first_text = "Need a Telegram bot for appointment requests."
    update_text = "Also need an English version for the operator."
    first = post_lead(api, "one", first_text)
    assert first.status_code == 200
    receipt = first.json()
    assert set(receipt) == {"id", "source", "delivery_id", "received"}
    assert post_lead(api, "one", first_text).json() == receipt
    assert post_lead(api, "one", update_text).status_code == 409
    assert api.get("/agent/leads", headers=bearer("intake-a")).status_code == 401
    assert api.post(f"/agent/proposals/{receipt['id']}/decision",
                    headers=bearer("intake-a"), json={"decision": "approve"}).status_code == 401
    assert api.get("/agent/leads", headers=bearer("review-a")).json() == []
    approved = decide(api, receipt["id"])
    assert approved.status_code == 200
    lead = approved.json()["result_lead_id"]
    assert decide(api, receipt["id"]).json() == approved.json()
    assert api.get(f"/agent/proposals/{receipt['id']}", headers=bearer("review-b")).status_code == 404
    assert api.get(f"/agent/leads/{lead}/history", headers=bearer("review-b")).status_code == 404
    next_id = post_lead(api, "two", update_text).json()["id"]
    assert decide(api, next_id).json()["result_lead_id"] == lead
    history = api.get(f"/agent/leads/{lead}/history", headers=bearer("review-a")).json()
    assert [row["lead"]["message"] for row in history] == [update_text, first_text]
    assert all("sequence_id" not in row for row in history)


def test_concurrent_replay_and_stale_approval(api):
    def simultaneously(func, values):
        start = threading.Barrier(len(values))
        def attempt(value):
            start.wait(timeout=10)
            return func(api, value)
        with ThreadPoolExecutor(max_workers=len(values)) as pool:
            return list(pool.map(attempt, values))

    identical = simultaneously(post_lead, ["same", "same"])
    assert [r.status_code for r in identical] == [200, 200]
    assert identical[0].json()["id"] == identical[1].json()["id"]
    lead = decide(api, identical[0].json()["id"]).json()["result_lead_id"]
    one = post_lead(api, "update1", "Please send the result to the manager daily.").json()["id"]
    two = post_lead(api, "update2", "Please also deliver a weekly operations summary.").json()["id"]
    results = simultaneously(decide, [one, two])
    assert sorted(result.status_code for result in results) == [200, 409]
    history = api.get(f"/agent/leads/{lead}/history", headers=bearer("review-a")).json()
    assert len(history) == 2  # initial event and one committed update
    assert history[0]["id"] == next(r.json()["id"] for r in results if r.status_code == 200)

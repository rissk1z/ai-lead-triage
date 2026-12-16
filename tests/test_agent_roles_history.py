from fastapi.testclient import TestClient
import pytest

from lead_triage.api import create_app
from lead_triage.config import Settings


def test_intake_role_and_approval_preserve_history(tmp_path):
    cfg = Settings(agent_token="reviewer", agent_intake_token="submission",
                   agent_db_path=tmp_path / "agent.db", db_path=tmp_path / "legacy.db")
    body = {"source": "site", "delivery_id": "first", "name": "Ada",
            "contact": "ada@example.com", "message": "Нужен бот для заявок"}
    ingest = {"Authorization": "Bearer submission"}
    manager = {"Authorization": "Bearer reviewer"}
    with TestClient(create_app(cfg)) as client:
        proposal = client.post("/agent/intake", headers=ingest, json=body).json()
        assert set(proposal) == {"id", "source", "delivery_id", "received"}
        decision = f"/agent/proposals/{proposal['id']}/decision"
        assert client.get("/agent/proposals", headers=ingest).status_code == 401
        assert client.get("/agent/leads", headers=ingest).status_code == 401
        assert client.post(decision, headers=ingest, json={"decision":"approve"}).status_code == 401
        approved = client.post(decision, headers=manager, json={"decision":"approve"}).json()
        lead_id = approved["result_lead_id"]
        latest = {**body, "delivery_id": "second", "message": "Перед запуском нужна локализация"}
        changed = client.post("/agent/intake", headers=ingest, json=latest).json()
        assert client.get(f"/agent/proposals/{changed['id']}", headers=manager).json()["action"] == "update"
        assert client.post(f"/agent/proposals/{changed['id']}/decision", headers=manager,
                           json={"decision":"approve"}).json()["result_lead_id"] == lead_id
        history_path = f"/agent/leads/{lead_id}/history"
        assert client.get(history_path, headers=ingest).status_code == 401
        history = client.get(history_path, headers=manager).json()
        assert [x["lead"]["message"] for x in history] == [latest["message"], body["message"]]


def test_overlapping_tokens_fail_at_startup(tmp_path):
    with pytest.raises(ValueError, match="must not overlap"):
        create_app(Settings(agent_token="same", agent_intake_token="same",
                            db_path=tmp_path / "legacy.db"))

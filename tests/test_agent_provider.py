import json
from copy import deepcopy

from fastapi.testclient import TestClient

from lead_triage.agent import MockAgentProvider
from lead_triage.api import create_app
from lead_triage.config import Settings


def test_native_tool_transcript_and_stale_update_rejection(tmp_path, monkeypatch):
    async def no_http(*args, **kwargs):
        raise AssertionError("Unexpected outbound HTTP")

    monkeypatch.setattr("httpx.AsyncClient.send", no_http)

    class RecordingProvider(MockAgentProvider):
        def __init__(self):
            self.turns = []

        async def complete(self, messages, tools):
            answer = await super().complete(messages, tools)
            self.turns.append(deepcopy((messages, tools, answer)))
            return answer

    provider = RecordingProvider()
    settings = Settings(
        use_mock_llm=True,
        db_path=tmp_path / "legacy.sqlite3",
        agent_db_path=tmp_path / "agent.sqlite3",
        agent_token="offline-test",
    )
    app = create_app(settings=settings, agent_provider=provider)
    with TestClient(app, headers={"Authorization": "Bearer offline-test"}) as client:
        def submit(delivery_id, message):
            response = client.post("/agent/intake", json={
                "delivery_id": delivery_id, "source": "website_form",
                "name": "Alice", "contact": "alice@example.test", "message": message,
            })
            assert response.status_code == 200, response.text
            return response.json()

        def approve(proposal):
            return client.post(f"/agent/proposals/{proposal['id']}/decision", json={"decision": "approve"})

        initial = approve(submit("1", "Please build a booking bot."))
        assert initial.status_code == 200, initial.text
        lead_id = initial.json()["result_lead_id"]

        provider.turns.clear()
        first = submit("2", "Please add appointment reminders.")
        assert first["action"] == "update"
        assert len(provider.turns) == 3
        assert {tool["function"]["name"] for tool in provider.turns[0][1]} == {"search_leads", "get_lead"}
        for index, name, args in (
            (0, "search_leads", {}), (1, "get_lead", {"lead_id": lead_id}),
        ):
            assistant = provider.turns[index][2]
            [call] = assistant["tool_calls"]
            assert call["type"] == "function"
            assert call["function"]["name"] == name
            assert json.loads(call["function"]["arguments"]) == args
            transcript = provider.turns[index + 1][0]
            assert transcript[-2] == assistant
            assert transcript[-1]["role"] == "tool"
            assert transcript[-1]["tool_call_id"] == call["id"]
        assert json.loads(provider.turns[-1][2]["content"])["action"] == "update"

        second = submit("3", "Please add online payment.")
        accepted = approve(first)
        assert accepted.status_code == 200, accepted.text
        snapshot = client.get("/agent/leads").json()
        stale = approve(second)
        assert stale.status_code == 409, stale.text
        assert client.get("/agent/leads").json() == snapshot
        still_pending = client.get(f"/agent/proposals/{second['id']}")
        assert still_pending.status_code == 200
        assert still_pending.json()["status"] == "pending"

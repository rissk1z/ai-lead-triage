"""Exercise three lead-review paths without credentials or network access."""

import os
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

TOKEN = "demo-only-agent-token"


def request(client, method, path, status=200, **kwargs):
    response = client.request(method, path, **kwargs)
    if response.status_code != status:
        raise RuntimeError(f"{method} {path}: expected {status}, got {response.status_code}: {response.text}")
    return response.json()


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run_scenarios(client):
    def submit(delivery_id, name, message, contact=None):
        payload = {
            "source": "demo-form",
            "delivery_id": delivery_id,
            "name": name,
            "message": message,
        }
        if contact is not None:
            payload["contact"] = contact
        return request(client, "POST", "/agent/intake", json=payload)

    def leads():
        return request(client, "GET", "/agent/leads")

    def review(proposal, decision):
        proposal_path = f"/agent/proposals/{proposal['id']}"
        inspected = request(client, "GET", proposal_path)
        check(inspected["status"] == "pending", "Expected a pending proposal before review")
        return request(client, "POST", f"{proposal_path}/decision", json={"decision": decision})

    first = submit(
        "demo-1", "Анна", "Нужен Telegram-бот для записи клиентов и напоминаний. Бюджет 80000 рублей, срок один месяц.",
        "anna@example.com",
    )
    check(first["action"] == "create" and leads() == [], "Intake must not create a CRM lead")
    approved = review(first, "approve")
    initial_leads = leads()
    check(approved["status"] == "approved" and len(initial_leads) == 1, "Approval must create one local lead")
    print("1. CREATE proposed; no CRM lead before review. Approved: one local lead.")

    second = submit(
        "demo-2", "Анна", "По проекту Telegram-бота дополнительно нужна очередь заявок и выгрузка отчёта. Бюджет 100000 рублей.",
        "anna@EXAMPLE.COM",
    )
    check(second["action"] == "update" and second["lead_id"] == approved["result_lead_id"], "Expected matching update")
    check(leads() == initial_leads, "Intake must not modify the existing lead")
    rejected = review(second, "reject")
    check(rejected["status"] == "rejected" and leads() == initial_leads, "Rejection must leave CRM unchanged")
    print("2. UPDATE proposed for the same normalized email. Rejected: local lead unchanged.")

    third = submit("demo-3", "Иван", "Нужен бот.")
    check(third["action"] == "request_info" and third["draft"], "Expected a missing-information draft")
    approved_draft = review(third, "approve")
    check(approved_draft["status"] == "approved" and leads() == initial_leads, "Draft review must not write a lead")
    print(f"3. REQUEST_INFO draft (approval recorded, no send): {third['draft']}")

    proposals = request(client, "GET", "/agent/proposals")
    check(len(proposals) == 3, "Expected exactly three review records")


def main():
    attempts = []

    def blocked(*args, **kwargs):
        attempts.append("outbound HTTP")
        raise RuntimeError("The offline demo forbids outbound HTTP")

    with TemporaryDirectory(prefix="lead-triage-demo-") as directory, ExitStack() as stack:
        database = Path(directory) / "demo.sqlite3"
        legacy_database = Path(directory) / "legacy.sqlite3"
        stack.enter_context(patch.dict(os.environ, {
            "DB_PATH": str(legacy_database), "AGENT_DB_PATH": str(database),
            "USE_MOCK_LLM": "true", "AGENT_TOKEN": TOKEN, "AGENT_TENANT_TOKENS": "",
            "AGENT_INTAKE_TOKEN": "", "AGENT_INTAKE_TENANT_TOKENS": "",
        }))
        stack.enter_context(patch.object(httpx.HTTPTransport, "handle_request", blocked))
        stack.enter_context(patch.object(httpx.AsyncHTTPTransport, "handle_async_request", blocked))

        from lead_triage.api import create_app
        from lead_triage.config import Settings

        config = Settings(
            db_path=legacy_database,
            agent_db_path=database,
            agent_token=TOKEN,
            use_mock_llm=True,
            telegram_bot_token="unused",
            telegram_chat_id="unused",
            crm_webhook_url="https://crm.example.invalid/webhook",
        )
        client = stack.enter_context(TestClient(create_app(config), headers={"Authorization": f"Bearer {TOKEN}"}))
        run_scenarios(client)
        check(not attempts, "Unexpected outbound HTTP attempt")
    print("Outbound HTTP attempts: 0. Temporary databases removed.")


if __name__ == "__main__":
    main()

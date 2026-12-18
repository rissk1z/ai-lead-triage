# AI Lead Triage API

A FastAPI service that turns incoming sales inquiries into reviewable CRM proposals. The agent can propose a new lead, an update to a matching lead, or a follow-up draft. A human decides what to approve.

The legacy webhook still classifies leads through an OpenAI-compatible provider, stores them in SQLite, exports CSV, and supports optional Telegram alerts and CRM forwarding.

---

## Legacy webhook architecture

```mermaid
flowchart LR
    FORM["Website Form / n8n / Make"] -- "POST /webhooks/lead<br/>+ X-Webhook-Secret" --> API["FastAPI Service"]
    API --> LLM["OpenAI-compatible LLM<br/>(DeepSeek / OpenRouter / Ollama)"]
    LLM --> PYD["Pydantic Validation<br/>+ Prompt-Injection Guard"]
    PYD --> DB["SQLite WAL<br/>GET /leads, /stats, /export.csv"]
    PYD -- "non-spam" --> TG["Telegram Manager Card"]
    PYD -- "optional" --> CRM["Downstream CRM Webhook"]
```

### Engineering Highlights
- **Strict Structured Output:** enforces enum categories (`ai_automation`, `telegram_bot`, `backend_dev`, `consulting`, `spam_or_other`), priority levels, budget extraction, and reply drafts via Pydantic v2.
- **Security built-in:** optional constant-time `X-Webhook-Secret` header verification + `<untrusted_lead_message>` prompt isolation.
- **Provider-agnostic & offline-testable:** switch between DeepSeek, OpenRouter, Ollama, or OpenAI via `.env`, or run with `USE_MOCK_LLM=true` for instant local demos and CI.
- **CRM / Google Sheets ready:** built-in `/leads/export.csv` endpoint + optional downstream `CRM_WEBHOOK_URL` forwarding (fits cleanly into n8n / Make workflows).

---

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
uvicorn lead_triage.api:app --reload
```

Open interactive Swagger UI at `http://localhost:8000/docs` and test `POST /webhooks/lead`.

## Agent workflow: proposals and approval

The `/agent/*` endpoints keep intake and approval separate. A submitted lead produces a pending proposal, not a CRM write. The reviewer can inspect the reason, draft (if present), and matched lead ID before approving or rejecting it. Approved create/update proposals write to the agent's local SQLite CRM; approving a follow-up draft only records the review decision. The agent endpoints do not send customer messages, Telegram notifications, or CRM webhooks.

### Offline demo

After installing the project as shown above, run:

```bash
python3 demo.py
```

The demo uses three synthetic inputs, a deterministic classifier, and a fresh temporary database. It runs the API in-process and fails if an outbound HTTP request is attempted. No API key, account, or running server is required.

1. **New lead:** inspect a create proposal and verify the CRM is empty. Approve it to create one local lead.
2. **Matching lead:** submit another inquiry with the same email with an uppercase domain. Inspect the proposed update, then reject it and verify the stored lead is unchanged.
3. **Incomplete lead:** submit an inquiry without contact details. Review the missing-information draft and verify that approval neither sends a message nor changes the CRM.

[Watch the 16-second offline demo](docs/ai-lead-triage-demo.mp4). It uses synthetic data and shows the actual terminal output.

### Try it in Swagger

Set `AGENT_TOKEN` to a private token and optionally set `AGENT_DB_PATH` to choose a separate agent database. Alternatively, `AGENT_TENANT_TOKENS` accepts a JSON object mapping tenant names to unique tokens; do not combine it with `AGENT_TOKEN`. Use `USE_MOCK_LLM=true` to avoid calling an LLM provider. With a remote provider enabled, triage can send the incoming name, contact, message, and limited matching context to that provider. Use the offline mode for data that must stay on the local machine. Start the server and send `Authorization: Bearer <token>` with each agent request.

For a trusted form backend or webhook relay, give the relay an intake-only credential rather than a reviewer token. Set `AGENT_INTAKE_TOKEN` for the default tenant, or `AGENT_INTAKE_TENANT_TOKENS` as a JSON mapping for tenants already configured in `AGENT_TENANT_TOKENS`. Intake-only credentials can submit leads and receive a receipt, but cannot read proposals or CRM records or record decisions. Keep all credentials server-side, use different tokens for each role and tenant, and do not relay the raw intake response to end customers.

| Method and path | Purpose |
| --- | --- |
| `POST /agent/intake` | Submit `source`, `delivery_id`, `name`, `message`, and optional `contact`. Keep the same source and delivery ID when retrying the same submission. Concurrent retries may each invoke the model before a single proposal is persisted. |
| `GET /agent/proposals` | List proposals and review statuses. |
| `GET /agent/proposals/{id}` | Inspect an individual proposal. |
| `POST /agent/proposals/{id}/decision` | Submit `{"decision":"approve"}` or `{"decision":"reject"}`. |
| `GET /agent/leads` | Inspect the local CRM after review. |
| `GET /agent/leads/{lead_id}/history` | Inspect previously approved submissions for the same lead. |

The existing `/webhooks/lead` endpoint is separate. Its configured Telegram and CRM integrations can make external requests; use `/agent/intake` for the approval-only workflow. Legacy lead listings, stats, and CSV export are not authenticated by the application; do not expose them publicly without separate authentication.

### Optional Telegram review

If you already operate an aiogram 3 bot, install `aiogram>=3.7,<4` and mount the read-only review router:

```python
from lead_triage.telegram_review import build_review_router

dispatcher.include_router(build_review_router(manager_ids, load_proposal))
```

Supply an explicit allowlist of Telegram manager user IDs and an async `load_proposal(proposal_id)` callable that fetches that exact proposal from a trusted local store or the authenticated API. Scope the loader to the managers' authorized tenant. In an allowlisted manager's private chat, `/proposal <id>` displays the review card. Approve or reject via the API. The adapter does not start a bot or send anything to a lead.

### Docker
```bash
cp .env.example .env
docker compose up --build
```

### Tests
```bash
pytest -v
```

## PostgreSQL review workflow (optional)

The default/demo remains SQLite. PostgreSQL replaces **only the separate
`/agent/*` review store** when `AGENT_DATABASE_URL` is set. The original
webhook/list/statistics/CSV endpoints still use `DB_PATH` (SQLite).
Existing SQLite data is not transferred; PostgreSQL starts empty.

Run a local demo on loopback with Docker Compose (no LLM/API keys needed):

```bash
docker compose -f docker-compose.postgres.yml up --build
```

Open <http://127.0.0.1:8000/docs>. For `POST /agent/intake`, use the
`Authorization: Bearer local-demo-intake` header and a lead with a new
`delivery_id`. Approve its proposal with
`Authorization: Bearer local-demo-reviewer`. Both credentials are
deliberately public **local-demo** values; never deploy them unchanged.
Do not expose these Compose files publicly or expose the unauthenticated
legacy list/stats/CSV routes without access control.

Without Docker, install `pip install -e ".[dev,postgres]"`, export a
`postgresql+psycopg://` URL as `AGENT_DATABASE_URL`, set separate local
reviewer and intake tokens, run `python -m alembic upgrade head`, and start
`uvicorn lead_triage.api:app`. Enable mock mode with `USE_MOCK_LLM=true`.
Run migrations as a single deployment step before starting API processes.
Use an application database account with only required permissions in
non-demo environments.

For integration tests, point `TEST_POSTGRES_URL` at a disposable database
using the same URL scheme. The test role needs permission to create schemas;
the suite installs migrations in unique temporary schemas and removes only
those schemas. Run `pytest -v tests/test_postgres_integration.py`.
Without the variable, PostgreSQL tests skip and SQLite tests continue to work.

PostgreSQL transactions serialize writes for a tenant, enforce unique
delivery IDs and contacts, and store historical approval snapshots.
A stale competing decision conflicts without altering the approved history.

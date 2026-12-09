# AI Lead Triage API

Production-style **FastAPI + LLM** webhook automation service: receives incoming leads from website forms, bots, or n8n/Make, classifies them into a strict **Pydantic** JSON schema via any **OpenAI-compatible LLM** (**DeepSeek**, OpenRouter, Ollama, OpenAI), persists them in **SQLite (WAL)**, exports **CSV** for Google Sheets/CRM, and notifies managers in **Telegram** with a ready-to-send reply draft.

---

## Architecture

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

### Docker
```bash
cp .env.example .env
docker compose up --build
```

### Tests
```bash
pytest -v
```

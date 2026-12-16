from __future__ import annotations

import secrets
from typing import Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse

from lead_triage.agent import AgentProvider, agent_router
from lead_triage.classifier import (
    LeadClassifierProtocol,
    MockLeadClassifier,
    OpenAICompatibleLeadClassifier,
)
from lead_triage.config import Settings
from lead_triage.models import LeadIncoming, LeadRecord
from lead_triage.notifier import forward_to_crm_webhook, send_telegram_alert
from lead_triage.storage import LeadRepository


def create_app(
    settings: Optional[Settings] = None,
    classifier: Optional[LeadClassifierProtocol] = None,
    repository: Optional[LeadRepository] = None,
    agent_provider: Optional[AgentProvider] = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    repo = repository or LeadRepository(cfg.db_path)

    clf: LeadClassifierProtocol
    if classifier is not None:
        clf = classifier
    elif cfg.use_mock_llm or not cfg.llm_api_key:
        clf = MockLeadClassifier()
    else:
        clf = OpenAICompatibleLeadClassifier(
            base_url=cfg.llm_base_url,
            api_key=cfg.llm_api_key,
            model=cfg.llm_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )

    app = FastAPI(
        title="AI Lead Triage API",
        version="0.1.0",
        description="Webhook intake -> LLM structured JSON classification -> SQLite WAL -> Telegram / CRM / CSV.",
    )

    @app.get("/health")
    async def health() -> Dict[str, object]:
        return {
            "status": "ok",
            "mode": "mock" if isinstance(clf, MockLeadClassifier) else "llm",
            "model": cfg.llm_model,
        }

    @app.post("/webhooks/lead", response_model=LeadRecord, status_code=201)
    async def ingest_lead(
        lead: LeadIncoming,
        x_webhook_secret: Optional[str] = Header(default=None),
    ) -> LeadRecord:
        if cfg.webhook_secret:
            if not x_webhook_secret or not secrets.compare_digest(
                x_webhook_secret, cfg.webhook_secret
            ):
                raise HTTPException(status_code=401, detail="Invalid or missing X-Webhook-Secret")

        analysis = await clf.classify(lead)

        notified_tg = False
        if cfg.has_telegram and analysis.category != "spam_or_other":
            notified_tg = await send_telegram_alert(
                bot_token=cfg.telegram_bot_token,
                chat_id=cfg.telegram_chat_id,
                lead=lead,
                analysis=analysis,
            )

        forwarded_crm = False
        if cfg.crm_webhook_url and analysis.category != "spam_or_other":
            forwarded_crm = await forward_to_crm_webhook(
                webhook_url=cfg.crm_webhook_url,
                lead=lead,
                analysis=analysis,
            )

        return repo.create(
            lead,
            analysis,
            notified_telegram=notified_tg,
            forwarded_crm=forwarded_crm,
        )

    @app.get("/leads", response_model=List[LeadRecord])
    async def list_leads(
        priority: Optional[str] = Query(default=None),
        category: Optional[str] = Query(default=None),
        limit: int = Query(default=50, ge=1, le=500),
    ) -> List[LeadRecord]:
        return repo.list_leads(priority=priority, category=category, limit=limit)

    @app.get("/leads/stats")
    async def get_stats() -> Dict[str, object]:
        return repo.stats()

    @app.get("/leads/export.csv", response_class=PlainTextResponse)
    async def export_csv() -> PlainTextResponse:
        return PlainTextResponse(
            content=repo.export_csv(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=leads.csv"},
        )

    app.include_router(agent_router(cfg, agent_provider))
    return app


app = create_app()

from __future__ import annotations

import html
import logging

import httpx

from lead_triage.models import LeadAnalysis, LeadIncoming

logger = logging.getLogger(__name__)


def format_lead_telegram_card(lead: LeadIncoming, analysis: LeadAnalysis) -> str:
    badge = {"high": "🔥 HIGH", "medium": "⚡ MEDIUM", "low": "💤 LOW"}.get(
        analysis.priority, analysis.priority
    )
    lines = [
        f"<b>{badge} | {html.escape(analysis.category)}</b>",
        f"<b>Клиент:</b> {html.escape(lead.name)} ({html.escape(lead.contact)})",
        f"<b>Источник:</b> {html.escape(lead.source)}",
    ]
    if analysis.estimated_budget:
        lines.append(f"<b>Бюджет:</b> {html.escape(analysis.estimated_budget)}")
    lines.extend(
        [
            f"\n<b>Суть:</b> {html.escape(analysis.summary)}",
            f"<b>Следующий шаг:</b> {html.escape(analysis.next_action)}",
            f"\n<b>Черновик ответа:</b>\n<code>{html.escape(analysis.reply_draft)}</code>",
        ]
    )
    return "\n".join(lines)


async def send_telegram_alert(
    *,
    bot_token: str,
    chat_id: str,
    lead: LeadIncoming,
    analysis: LeadAnalysis,
) -> bool:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": format_lead_telegram_card(lead, analysis),
        "parse_mode": "HTML",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning("Telegram delivery failed: %s", exc)
        return False


async def forward_to_crm_webhook(
    *,
    webhook_url: str,
    lead: LeadIncoming,
    analysis: LeadAnalysis,
) -> bool:
    payload = {
        "lead": lead.model_dump(),
        "analysis": analysis.model_dump(),
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(webhook_url, json=payload)
            resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning("CRM webhook forward failed: %s", exc)
        return False

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class LeadIncoming(BaseModel):
    name: str = Field(min_length=1, max_length=120, examples=["Алексей"])
    contact: str = Field(min_length=2, max_length=160, examples=["@alexey_biz"])
    source: str = Field(default="website_form", max_length=64)
    message: str = Field(
        min_length=5,
        max_length=4000,
        examples=["Нужен Telegram-бот с интеграцией в amoCRM и GPT для обработки заявок, бюджет до 150к."],
    )


class LeadAnalysis(BaseModel):
    category: Literal["ai_automation", "telegram_bot", "backend_dev", "consulting", "spam_or_other"]
    priority: Literal["high", "medium", "low"]
    estimated_budget: Optional[str] = Field(default=None, max_length=80)
    summary: str = Field(min_length=3, max_length=400)
    next_action: str = Field(min_length=3, max_length=240)
    reply_draft: str = Field(min_length=5, max_length=1000)
    tags: List[str] = Field(default_factory=list, max_length=6)


class LeadRecord(BaseModel):
    id: int
    name: str
    contact: str
    source: str
    message: str
    analysis: LeadAnalysis
    notified_telegram: bool = False
    forwarded_crm: bool = False
    created_at: datetime

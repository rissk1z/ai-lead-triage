from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _parse_bool(raw: str, default: bool = False) -> bool:
    if not raw:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: float = 25.0
    use_mock_llm: bool = True

    webhook_secret: str = ""
    db_path: Path = Path("data/leads.sqlite3")

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    crm_webhook_url: str = ""

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_token.strip() and self.telegram_chat_id.strip())

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(override=False)
        api_key = os.getenv("LLM_API_KEY", "").strip()
        default_mock = not bool(api_key)
        return cls(
            llm_base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip(),
            llm_api_key=api_key,
            llm_model=os.getenv("LLM_MODEL", "deepseek-chat").strip(),
            llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "25")),
            use_mock_llm=_parse_bool(os.getenv("USE_MOCK_LLM", ""), default=default_mock),
            webhook_secret=os.getenv("WEBHOOK_SECRET", "").strip(),
            db_path=Path(os.getenv("DB_PATH", "data/leads.sqlite3")),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            crm_webhook_url=os.getenv("CRM_WEBHOOK_URL", "").strip(),
        )

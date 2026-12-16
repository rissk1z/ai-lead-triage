"""Optional, pull-only proposal reviews in allowed managers' private chats."""

import re
from typing import Any, Awaitable, Callable, Iterable, Mapping, Optional

ProposalLoader = Callable[[str], Awaitable[Optional[Mapping[str, Any]]]]


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        return "—"
    raw = value.strip().encode("utf-16-le", errors="replace")
    if len(raw) > 2 * limit:
        return raw[: 2 * (limit - 1)].decode("utf-16-le", errors="ignore") + "…"
    return value.strip()


def format_proposal_card(proposal: Mapping[str, Any]) -> str:
    """Render plain text without echoing the raw lead/contact fields."""
    return "\n".join((
        "Черновик для проверки",
        f"ID: {_text(proposal.get('id'), 128)}",
        f"Действие: {_text(proposal.get('action'), 80)}",
        f"Статус: {_text(proposal.get('status'), 80)}",
        f"Причина: {_text(proposal.get('reason'), 500)}",
        "",
        _text(proposal.get("draft"), 2800),
        "",
        "Для решения используйте защищённый API. Бот ничего не отправляет клиенту.",
    ))


def parse_proposal_id(value: Optional[str]) -> Optional[str]:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", value):
        return None
    return value


def can_review(manager_ids: frozenset, user_id: object, chat_id: object, chat_type: str) -> bool:
    return (
        chat_type == "private"
        and type(user_id) is int
        and type(chat_id) is int
        and user_id == chat_id
        and user_id in manager_ids
    )


def build_review_router(manager_ids: Iterable[int], load_proposal: ProposalLoader) -> Any:
    """Mount in aiogram 3; inject a trusted local/authenticated proposal loader.

    An empty allowlist denies everyone. No credential lookup, bot startup,
    decision endpoint, or customer recipient is provided here.
    """
    from aiogram import Router
    from aiogram.filters import Command
    from aiogram.types import LinkPreviewOptions

    managers = tuple(manager_ids)
    if any(type(user_id) is not int or user_id <= 0 for user_id in managers):
        raise ValueError("Manager IDs must be positive Telegram user IDs.")
    allowed = frozenset(managers)
    router = Router(name="lead_triage_private_review")

    @router.message(Command("proposal"))
    async def review(message: Any, command: Any) -> None:
        sender = message.from_user
        if sender is None or sender.is_bot or not can_review(
            allowed, sender.id, message.chat.id, message.chat.type
        ) or message.forward_origin is not None:
            return

        async def answer(text: str) -> None:
            await message.answer(
                text, parse_mode=None, protect_content=True,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )

        proposal_id = parse_proposal_id(command.args)
        if proposal_id is None:
            await answer("Укажите ID: /proposal <id>")
            return
        proposal = await load_proposal(proposal_id)
        if proposal is None or proposal.get("id") != proposal_id:
            await answer("Черновик не найден.")
            return
        await answer(format_proposal_card(proposal))

    return router

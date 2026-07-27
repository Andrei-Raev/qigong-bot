"""Middleware that converts unhandled errors into a friendly user message."""

from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any

import structlog
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from qigong_tgbot import texts

logger = structlog.get_logger(__name__)


class ErrorMiddleware(BaseMiddleware):
    """Catch handler exceptions, log them, and never expose internals."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """Run the handler, reporting a generic message on failure."""
        try:
            return await handler(event, data)
        except Exception:
            logger.exception("unhandled_error", event_type=type(event).__name__)
            if isinstance(event, CallbackQuery):
                with suppress(Exception):
                    await event.answer(texts.SERVICE_UNAVAILABLE, show_alert=True)
            elif isinstance(event, Message):
                with suppress(Exception):
                    await event.answer(texts.SERVICE_UNAVAILABLE)
            return None

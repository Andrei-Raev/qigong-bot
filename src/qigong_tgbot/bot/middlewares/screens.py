"""Middleware that injects the backend ``bot_screens`` block into handlers.

Every user-facing string is served from the backend, so each handler needs the
current screens payload. This middleware fetches it (with a short TTL cache so
copy edits propagate without a restart) and injects a typed :class:`Screens`
accessor as ``screens`` in handler data.
"""

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from qigong_tgbot.backend.client import BackendClient
from qigong_tgbot.backend.screens import Screens

_DEFAULT_TTL_SECONDS = 60.0


class ScreensMiddleware(BaseMiddleware):
    """Fetch and cache ``bot_screens`` and inject it as ``screens``."""

    def __init__(
        self,
        backend: BackendClient,
        *,
        ttl_seconds: float = _DEFAULT_TTL_SECONDS,
    ) -> None:
        """Store the backend client and configure the cache TTL."""
        self._backend = backend
        self._ttl = ttl_seconds
        self._cached: Screens | None = None
        self._fetched_at = 0.0

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """Resolve the screens payload and add it to handler data."""
        data["screens"] = await self.get_screens()
        return await handler(event, data)

    async def get_screens(self) -> Screens:
        """Return the cached ``bot_screens`` accessor, refreshing past the TTL.

        Public so the notifications poller can reuse the same TTL cache instead
        of fetching the block on every cycle.
        """
        now = time.monotonic()
        if self._cached is None or now - self._fetched_at >= self._ttl:
            payload = await self._backend.get_screens()
            self._cached = Screens(payload=payload)
            self._fetched_at = now
        return self._cached

"""Middleware that maps each Telegram user to a backend access token."""

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User

from qigong_tgbot.backend.client import BackendClient
from qigong_tgbot.backend.errors import UnauthorizedError


class AuthMiddleware(BaseMiddleware):
    """Inject a backend JWT (``access_token``) into handler data per user.

    The per-user token is cached lazily. If a downstream backend call rejects
    the token with HTTP 401 (:class:`UnauthorizedError`), the cached token is
    dropped and the handler is retried once with a freshly minted token, so an
    expired JWT self-heals without a process restart.
    """

    def __init__(self, backend: BackendClient) -> None:
        """Store the backend client and initialize the per-user token cache."""
        self._backend = backend
        self._tokens: dict[int, str] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        """Resolve the user's backend token and add it to handler data."""
        user: User | None = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        data["access_token"] = await self._token_for(user)
        try:
            return await handler(event, data)
        except UnauthorizedError:
            # The cached token is stale: drop it, re-authenticate once, retry.
            self._tokens.pop(user.id, None)
            data["access_token"] = await self._token_for(user)
            return await handler(event, data)

    async def _token_for(self, user: User) -> str:
        """Return a cached token for the user, authenticating if needed."""
        token = self._tokens.get(user.id)
        if token is None:
            auth = await self._backend.authenticate_telegram(
                telegram_id=user.id,
                username=user.username,
                first_name=user.first_name,
            )
            token = auth.access_token
            self._tokens[user.id] = token
        return token

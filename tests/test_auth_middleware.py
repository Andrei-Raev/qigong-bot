"""Tests for the per-user JWT auth middleware (re-auth on 401)."""

from __future__ import annotations

from typing import Any

import pytest
from aiogram.types import TelegramObject, User

from qigong_tgbot.backend.client import TelegramAuth
from qigong_tgbot.backend.errors import UnauthorizedError
from qigong_tgbot.bot.middlewares.auth import AuthMiddleware


class _AuthBackend:
    """Mints sequential tokens and records authentication calls."""

    def __init__(self) -> None:
        self.auth_calls = 0

    async def authenticate_telegram(
        self,
        *,
        telegram_id: int,  # noqa: ARG002
        username: str | None,  # noqa: ARG002
        first_name: str | None,  # noqa: ARG002
    ) -> TelegramAuth:
        self.auth_calls += 1
        return TelegramAuth(user_id="u-1", access_token=f"token-{self.auth_calls}")


def _user() -> User:
    return User.model_construct(id=42, is_bot=False, first_name="Diana", username="diana")


def _event() -> TelegramObject:
    return TelegramObject()


async def test_auth_caches_token_across_calls() -> None:
    backend = _AuthBackend()
    middleware = AuthMiddleware(backend)  # type: ignore[arg-type]
    seen: list[str] = []

    async def handler(_event: TelegramObject, data: dict[str, Any]) -> None:
        seen.append(data["access_token"])

    data: dict[str, Any] = {"event_from_user": _user()}
    await middleware(handler, _event(), data)
    await middleware(handler, _event(), data)

    # Authenticated once; the cached token served both calls.
    assert backend.auth_calls == 1
    assert seen == ["token-1", "token-1"]


async def test_auth_reauths_once_on_401() -> None:
    backend = _AuthBackend()
    middleware = AuthMiddleware(backend)  # type: ignore[arg-type]
    tokens_used: list[str] = []
    calls = {"n": 0}

    async def handler(_event: TelegramObject, data: dict[str, Any]) -> str:
        calls["n"] += 1
        tokens_used.append(data["access_token"])
        if calls["n"] == 1:
            # First attempt: the cached token is stale -> backend rejects it.
            message = "Token expired."
            raise UnauthorizedError(message)
        return "ok"

    data: dict[str, Any] = {"event_from_user": _user()}
    result = await middleware(handler, _event(), data)

    # The stale token was dropped, re-auth happened once, and the retry used a
    # fresh token and succeeded.
    assert result == "ok"
    assert backend.auth_calls == 2
    assert tokens_used == ["token-1", "token-2"]


async def test_auth_does_not_loop_forever_on_persistent_401() -> None:
    backend = _AuthBackend()
    middleware = AuthMiddleware(backend)  # type: ignore[arg-type]

    async def handler(_event: TelegramObject, _data: dict[str, Any]) -> None:
        message = "Still unauthorized."
        raise UnauthorizedError(message)

    data: dict[str, Any] = {"event_from_user": _user()}
    # The middleware retries exactly once; a second 401 propagates out.
    with pytest.raises(UnauthorizedError):
        await middleware(handler, _event(), data)
    assert backend.auth_calls == 2


async def test_auth_skips_when_no_user() -> None:
    backend = _AuthBackend()
    middleware = AuthMiddleware(backend)  # type: ignore[arg-type]
    saw_token = {"present": True}

    async def handler(_event: TelegramObject, data: dict[str, Any]) -> None:
        saw_token["present"] = "access_token" in data

    await middleware(handler, _event(), {})

    # No user -> no auth call, no token injected.
    assert backend.auth_calls == 0
    assert saw_token["present"] is False

"""Tests for the admin commands and the add-practice FSM flow (CONTRACT §8)."""

from __future__ import annotations

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from qigong_tgbot.backend.client import Subscriber, SubscriberList
from qigong_tgbot.bot.filters.admin import AdminFilter
from qigong_tgbot.bot.handlers import admin
from tests.fake_telegram import FakeAdminMessage, FakeBot, FakeUser, FakeVideo


def _state() -> FSMContext:
    key = StorageKey(bot_id=1, chat_id=1, user_id=1)
    return FSMContext(storage=MemoryStorage(), key=key)


async def test_admin_filter_admits_only_configured_ids() -> None:
    flt = AdminFilter(frozenset({42}))
    assert await flt(FakeAdminMessage(from_user=FakeUser(id=42))) is True  # type: ignore[arg-type]
    assert await flt(FakeAdminMessage(from_user=FakeUser(id=7))) is False  # type: ignore[arg-type]
    assert await flt(FakeAdminMessage(from_user=None)) is False  # type: ignore[arg-type]


async def test_subscribers_renders_count_and_items() -> None:
    listing = SubscriberList(
        count=1,
        items=(
            Subscriber(
                user_id="u-1",
                telegram_id=555,
                username="diana",
                first_name="Диана",
                plan_type="bot_monthly",
                expires_at="2026-07-26T00:00:00+00:00",
            ),
        ),
    )
    from tests.fakes import FakeBackend

    backend = FakeBackend(subscribers=listing)
    message = FakeAdminMessage()

    await admin.handle_subscribers(message, backend)  # type: ignore[arg-type]

    text = message.answers[-1]
    assert "1" in text
    assert "@diana" in text
    assert "2026-07-26" in text


async def test_grant_flow_collects_user_id_and_grants() -> None:
    from tests.fakes import FakeBackend

    backend = FakeBackend()
    state = _state()

    await admin.start_grant(FakeAdminMessage(), state)  # type: ignore[arg-type]
    assert await state.get_state() == admin.Grant.user_id.state

    await admin.grant_collect_user_id(FakeAdminMessage(text="user-123"), state, backend)  # type: ignore[arg-type]

    assert backend.grant_calls == [("user-123", "bot_monthly")]
    assert await state.get_state() is None


async def test_revoke_flow_collects_id_and_revokes() -> None:
    from tests.fakes import FakeBackend

    backend = FakeBackend()
    state = _state()

    await admin.start_revoke(FakeAdminMessage(), state)  # type: ignore[arg-type]
    await admin.revoke_collect_id(FakeAdminMessage(text="sub-9"), state, backend)  # type: ignore[arg-type]

    assert backend.revoke_calls == ["sub-9"]
    assert await state.get_state() is None


async def test_broadcast_flow_enqueues_text() -> None:
    from tests.fakes import FakeBackend

    backend = FakeBackend(broadcast_queued=12)
    state = _state()

    await admin.start_broadcast(FakeAdminMessage(), state)  # type: ignore[arg-type]
    confirm = FakeAdminMessage(text="Важное сообщение")
    await admin.broadcast_collect_text(confirm, state, backend)  # type: ignore[arg-type]

    assert backend.broadcast_calls == ["Важное сообщение"]
    assert "12" in confirm.answers[-1]
    assert await state.get_state() is None


async def test_add_practice_flow_creates_uploads_and_patches() -> None:
    from tests.fakes import FakeBackend

    backend = FakeBackend(created_exercise_id="ex-new")
    state = _state()
    bot = FakeBot(file_bytes=b"the-practice-mp4")

    await admin.start_add_practice(FakeAdminMessage(), state)  # type: ignore[arg-type]
    await admin.add_practice_course_id(FakeAdminMessage(text="course-1"), state)  # type: ignore[arg-type]
    await admin.add_practice_title(FakeAdminMessage(text="Новая практика"), state)  # type: ignore[arg-type]
    await admin.add_practice_description(FakeAdminMessage(text="Описание"), state)  # type: ignore[arg-type]
    video_message = FakeAdminMessage(video=FakeVideo(file_id="tg-file"), bot=bot)
    await admin.add_practice_video(video_message, state, backend)  # type: ignore[arg-type]

    assert backend.created_exercises == [
        {
            "course_id": "course-1",
            "title": "Новая практика",
            "description": "Описание",
            "repetitions": "",
        },
    ]
    assert bot.downloaded == ["tg-file"]
    assert backend.uploaded == [b"the-practice-mp4"]
    assert backend.patched_videos == [("ex-new", backend._presigned.object_key)]
    assert await state.get_state() is None


@pytest.mark.parametrize("blank", ["", "   "])
async def test_grant_rejects_blank_user_id(blank: str) -> None:
    from tests.fakes import FakeBackend

    backend = FakeBackend()
    state = _state()
    await admin.start_grant(FakeAdminMessage(), state)  # type: ignore[arg-type]
    await admin.grant_collect_user_id(FakeAdminMessage(text=blank), state, backend)  # type: ignore[arg-type]

    # Blank input does not grant and keeps the flow open for a retry.
    assert backend.grant_calls == []
    assert await state.get_state() == admin.Grant.user_id.state

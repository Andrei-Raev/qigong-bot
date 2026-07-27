"""Tests for the notifications outbox render/ack logic (CONTRACT §7)."""

from __future__ import annotations

import asyncio

import pytest

from qigong_tgbot.backend.client import PendingNotification
from qigong_tgbot.backend.screens import Screens
from qigong_tgbot.bot.keyboards import common
from qigong_tgbot.bot.services.notifications import (
    deliver_pending,
    render_notification,
    run_poller,
)
from tests.fake_telegram import RecordingNotificationSink
from tests.fakes import SCREENS_PAYLOAD, FakeBackend, make_screens


class _FakeScreensProvider:
    """Minimal ScreensProvider for the poller (returns a fixed Screens)."""

    def __init__(self, screens: Screens) -> None:
        self._screens = screens

    async def get_screens(self) -> Screens:
        return self._screens


def _note(
    note_type: str, payload: dict[str, object], *, telegram_id: int = 100
) -> PendingNotification:
    return PendingNotification(
        id=f"id-{note_type}-{telegram_id}",
        telegram_id=telegram_id,
        type=note_type,
        payload=payload,
    )


def test_render_welcome_uses_after_payment_text() -> None:
    screens = make_screens()
    rendered = render_notification(_note("welcome", {}), screens)
    assert rendered is not None
    assert rendered.text == SCREENS_PAYLOAD["after_payment"]["text"]
    assert rendered.reply_markup is None


def test_render_expiry_formats_date() -> None:
    screens = make_screens()
    rendered = render_notification(
        _note("expiry_3d", {"expires_at": "2026-07-26T00:00:00+00:00"}),
        screens,
    )
    assert rendered is not None
    assert "2026-07-26" in rendered.text


def test_render_new_practice_uses_payload_and_open_button() -> None:
    screens = make_screens()
    rendered = render_notification(
        _note(
            "new_practice",
            {"course_id": "course-7", "title": "Новая практика", "description": "Описание."},
        ),
        screens,
    )
    assert rendered is not None
    assert "Новая практика" in rendered.text
    assert "Описание." in rendered.text
    assert rendered.reply_markup is not None
    callbacks = [b.callback_data for row in rendered.reply_markup.inline_keyboard for b in row]
    assert callbacks == [f"{common.CB_OPEN_PRACTICE_PREFIX}course-7"]


def test_render_broadcast_uses_payload_text() -> None:
    screens = make_screens()
    rendered = render_notification(_note("broadcast", {"text": "Объявление"}), screens)
    assert rendered is not None
    assert rendered.text == "Объявление"


def test_render_unknown_type_is_skipped() -> None:
    assert render_notification(_note("mystery", {}), make_screens()) is None


async def test_deliver_pending_sends_and_acks_all() -> None:
    backend = FakeBackend(
        pending_notifications=[
            _note("welcome", {}, telegram_id=1),
            _note("broadcast", {"text": "Привет"}, telegram_id=2),
        ],
    )
    sink = RecordingNotificationSink()

    acked = await deliver_pending(backend=backend, screens=make_screens(), sink=sink)

    assert [send.telegram_id for send in sink.sends] == [1, 2]
    assert acked == ["id-welcome-1", "id-broadcast-2"]
    assert backend.acked_ids == [["id-welcome-1", "id-broadcast-2"]]


async def test_deliver_pending_acks_only_sent_on_failure() -> None:
    backend = FakeBackend(
        pending_notifications=[
            _note("welcome", {}, telegram_id=1),
            _note("broadcast", {"text": "Привет"}, telegram_id=2),
            _note("welcome", {}, telegram_id=3),
        ],
    )
    # Telegram id 2 fails to send; it must NOT be acked, the others must be.
    sink = RecordingNotificationSink(fail_for=frozenset({2}))

    acked = await deliver_pending(backend=backend, screens=make_screens(), sink=sink)

    assert [send.telegram_id for send in sink.sends] == [1, 3]
    assert acked == ["id-welcome-1", "id-welcome-3"]
    assert backend.acked_ids == [["id-welcome-1", "id-welcome-3"]]


async def test_deliver_pending_skips_unrenderable_without_ack() -> None:
    backend = FakeBackend(
        pending_notifications=[
            _note("mystery", {}, telegram_id=1),
            _note("welcome", {}, telegram_id=2),
        ],
    )
    sink = RecordingNotificationSink()

    acked = await deliver_pending(backend=backend, screens=make_screens(), sink=sink)

    # The unknown type is dropped (logged, never acked); only the welcome ships.
    assert [send.telegram_id for send in sink.sends] == [2]
    assert acked == ["id-welcome-2"]


async def test_deliver_pending_with_nothing_does_not_ack() -> None:
    backend = FakeBackend(pending_notifications=[])
    sink = RecordingNotificationSink()

    acked = await deliver_pending(backend=backend, screens=make_screens(), sink=sink)

    assert acked == []
    assert backend.acked_ids == []


async def test_run_poller_delivers_then_cancels_cleanly() -> None:
    # The background poller loops: it runs at least one deliver cycle (sending +
    # acking pending notifications) and, when cancelled on shutdown, propagates
    # CancelledError cleanly instead of swallowing it.
    backend = FakeBackend(
        pending_notifications=[_note("welcome", {}, telegram_id=1)],
    )
    sink = RecordingNotificationSink()
    provider = _FakeScreensProvider(make_screens())

    task = asyncio.create_task(
        run_poller(
            backend=backend,
            screens_provider=provider,
            sink=sink,
            interval_seconds=0,
        ),
    )

    # Wait for the first deliver cycle to ack the welcome notification.
    for _ in range(1000):
        if backend.acked_ids:
            break
        await asyncio.sleep(0)
    assert backend.acked_ids == [["id-welcome-1"]]
    assert [send.telegram_id for send in sink.sends] == [1]

    # Cancelling the task must re-raise CancelledError out of run_poller.
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_run_poller_survives_cycle_errors() -> None:
    # A backend failure inside a cycle is logged and swallowed; the loop keeps
    # running and is still cancellable cleanly.
    class _BoomBackend(FakeBackend):
        async def notifications_pending(
            self,
            *,
            limit: int = 100,  # noqa: ARG002
        ) -> list[PendingNotification]:
            message = "backend down"
            raise RuntimeError(message)

    backend = _BoomBackend()
    sink = RecordingNotificationSink()
    provider = _FakeScreensProvider(make_screens())

    task = asyncio.create_task(
        run_poller(
            backend=backend,
            screens_provider=provider,
            sink=sink,
            interval_seconds=0,
        ),
    )

    # Let a few cycles run; none should crash the poller.
    for _ in range(10):
        await asyncio.sleep(0)
    assert not task.done()

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

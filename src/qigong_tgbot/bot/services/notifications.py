"""Notifications outbox poller (CONTRACT §7).

A background asyncio task periodically pulls pending notifications, renders each
from ``bot_screens`` (fixed copy) and the payload (dynamic copy), sends them via
Telegram, and acks only the ones that were delivered. Per-message send failures
never block the rest of the batch.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol

import structlog
from aiogram.types import InlineKeyboardMarkup

from qigong_tgbot.backend.client import BackendClient, PendingNotification
from qigong_tgbot.backend.screens import Screens, ScreensError
from qigong_tgbot.bot.keyboards import common

logger = structlog.get_logger(__name__)

NEW_PRACTICE = "new_practice"
EXPIRY_3D = "expiry_3d"
WELCOME = "welcome"
BROADCAST = "broadcast"


@dataclass(frozen=True, slots=True)
class RenderedNotification:
    """A notification ready to send: a chat, text and optional keyboard."""

    telegram_id: int
    text: str
    reply_markup: InlineKeyboardMarkup | None


class NotificationSink(Protocol):
    """Sends a text message (with optional inline keyboard) to a chat."""

    async def send(
        self,
        *,
        telegram_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | None,
    ) -> None:
        """Deliver a rendered notification to Telegram."""
        ...


def render_notification(
    notification: PendingNotification,
    screens: Screens,
) -> RenderedNotification | None:
    """Render a pending notification, or None if its type/copy is unusable.

    Fixed copy comes from ``bot_screens`` (welcome, expiry); dynamic copy comes
    from the payload (new_practice title/description, broadcast text). Returns
    None when the type is unknown or required copy is missing — the caller logs
    and skips it (does NOT ack), never substituting a placeholder.
    """
    payload = notification.payload
    try:
        if notification.type == WELCOME:
            text = screens.after_payment
            markup = None
        elif notification.type == EXPIRY_3D:
            text = screens.expiry_notification.format(expires_at=_date(payload.get("expires_at")))
            markup = None
        elif notification.type == NEW_PRACTICE:
            text = _new_practice_text(payload)
            course_id = payload.get("course_id")
            markup = (
                common.open_practice_keyboard(screens, str(course_id))
                if course_id is not None
                else None
            )
        elif notification.type == BROADCAST:
            text = str(payload.get("text") or "").strip()
            markup = None
        else:
            logger.warning("notification_unknown_type", type=notification.type)
            return None
    except ScreensError:
        logger.exception("notification_missing_copy", type=notification.type)
        return None

    if not text:
        logger.warning("notification_empty_text", type=notification.type)
        return None
    return RenderedNotification(
        telegram_id=notification.telegram_id,
        text=text,
        reply_markup=markup,
    )


async def deliver_pending(
    *,
    backend: BackendClient,
    screens: Screens,
    sink: NotificationSink,
    limit: int = 100,
) -> list[str]:
    """Render and send one batch of pending notifications; ack the sent ones.

    Returns the list of acked notification ids. Robust to per-message failures:
    only successfully sent notifications are acked.
    """
    pending = await backend.notifications_pending(limit=limit)
    sent_ids: list[str] = []
    for notification in pending:
        rendered = render_notification(notification, screens)
        if rendered is None:
            continue
        try:
            await sink.send(
                telegram_id=rendered.telegram_id,
                text=rendered.text,
                reply_markup=rendered.reply_markup,
            )
        except Exception:
            logger.exception(
                "notification_send_failed",
                notification_id=notification.id,
                telegram_id=notification.telegram_id,
            )
            continue
        sent_ids.append(notification.id)
    if sent_ids:
        await backend.notifications_ack(ids=sent_ids)
    return sent_ids


async def run_poller(
    *,
    backend: BackendClient,
    screens_provider: ScreensProvider,
    sink: NotificationSink,
    interval_seconds: int,
    limit: int = 100,
) -> None:
    """Loop forever, delivering pending notifications every ``interval_seconds``.

    Cancellation (on shutdown) propagates cleanly; transient errors in a single
    cycle are logged and the loop continues.
    """
    logger.info("notifications_poller_started", interval=interval_seconds)
    try:
        while True:
            try:
                screens = await screens_provider.get_screens()
                acked = await deliver_pending(
                    backend=backend,
                    screens=screens,
                    sink=sink,
                    limit=limit,
                )
                if acked:
                    logger.info("notifications_delivered", count=len(acked))
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("notifications_cycle_failed")
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("notifications_poller_stopped")
        raise


class ScreensProvider(Protocol):
    """Provides the current ``bot_screens`` accessor for the poller."""

    async def get_screens(self) -> Screens:
        """Return a fresh (or cached) Screens accessor."""
        ...


def _new_practice_text(payload: dict[str, object]) -> str:
    """Build the new-practice body from payload title/description."""
    title = str(payload.get("title") or "").strip()
    description = str(payload.get("description") or "").strip()
    if title and description:
        return f"{title}\n\n{description}"
    return title or description


def _date(value: object) -> str:
    """Format an ISO datetime/date down to ``YYYY-MM-DD``."""
    return str(value)[:10] if value is not None else ""

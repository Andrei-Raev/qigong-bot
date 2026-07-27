"""Tests for the subscription card and cancellation (CONTRACT §2, §3)."""

from __future__ import annotations

from qigong_tgbot.backend.client import SubscriptionStatus
from qigong_tgbot.bot.handlers import menu
from qigong_tgbot.bot.keyboards import common
from tests.fake_telegram import FakeCallback
from tests.fakes import SCREENS_PAYLOAD, FakeBackend, make_screens

ACCESS = "jwt-token"


def _active(*, auto_renew: bool) -> SubscriptionStatus:
    return SubscriptionStatus(
        has_subscription=True,
        is_valid=True,
        plan_type="bot_monthly",
        expires_at="2026-07-26T00:00:00+00:00",
        auto_renew=auto_renew,
        all_free_mode=False,
    )


async def test_active_subscription_shows_cancel_button() -> None:
    backend = FakeBackend(subscription=_active(auto_renew=True))
    callback = FakeCallback.build(data=common.CB_MENU_SUBSCRIPTION)

    await menu.menu_subscription(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    edit = callback.fake_message.edits[-1]
    expected = SCREENS_PAYLOAD["subscription"]["active"].format(expires_at="2026-07-26")
    assert edit.text == expected
    callbacks = [b.callback_data for row in edit.reply_markup.inline_keyboard for b in row]
    assert callbacks == [common.CB_SUB_CANCEL, common.CB_BACK_MENU]


async def test_cancel_subscription_rerenders_as_cancelled() -> None:
    backend = FakeBackend(
        subscription=_active(auto_renew=True),
        cancelled_subscription=_active(auto_renew=False),
    )
    callback = FakeCallback.build(data=common.CB_SUB_CANCEL)

    await menu.cancel_subscription(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    assert backend.cancel_calls == 1
    edit = callback.fake_message.edits[-1]
    expected = SCREENS_PAYLOAD["subscription"]["cancelled"].format(expires_at="2026-07-26")
    assert edit.text == expected
    # A cancelled (auto_renew=false) subscription drops the cancel button but
    # keeps the back-to-menu button.
    callbacks = [b.callback_data for row in edit.reply_markup.inline_keyboard for b in row]
    assert callbacks == [common.CB_BACK_MENU]


async def test_none_subscription_has_no_cancel_button() -> None:
    backend = FakeBackend(
        subscription=SubscriptionStatus(
            has_subscription=False,
            is_valid=False,
            plan_type=None,
            expires_at=None,
            auto_renew=False,
            all_free_mode=False,
        ),
    )
    callback = FakeCallback.build(data=common.CB_MENU_SUBSCRIPTION)

    await menu.menu_subscription(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    edit = callback.fake_message.edits[-1]
    assert edit.text == SCREENS_PAYLOAD["subscription"]["none"]
    callbacks = [b.callback_data for row in edit.reply_markup.inline_keyboard for b in row]
    assert callbacks == [common.CB_BACK_MENU]


async def test_expired_subscription_shows_expired_copy() -> None:
    # A subscription that EXISTS but has lapsed (has_subscription=True,
    # is_valid=False) shows the §3 errors.expired «доступ приостановлен» copy,
    # not the «нет подписки» (none) message.
    backend = FakeBackend(
        subscription=SubscriptionStatus(
            has_subscription=True,
            is_valid=False,
            plan_type="bot_monthly",
            expires_at="2026-05-01T00:00:00+00:00",
            auto_renew=False,
            all_free_mode=False,
        ),
    )
    callback = FakeCallback.build(data=common.CB_MENU_SUBSCRIPTION)

    await menu.menu_subscription(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    edit = callback.fake_message.edits[-1]
    assert edit.text == SCREENS_PAYLOAD["errors"]["expired"]
    callbacks = [b.callback_data for row in edit.reply_markup.inline_keyboard for b in row]
    assert callbacks == [common.CB_BACK_MENU]

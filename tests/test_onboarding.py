"""Tests for the /start onboarding screen sequence (CONTRACT §3, §5)."""

from __future__ import annotations

from qigong_tgbot.backend.client import Intro
from qigong_tgbot.bot.handlers.start import accept_documents, handle_start, start_payment
from qigong_tgbot.bot.keyboards import common
from tests.fake_telegram import FakeCallback, FakeMessage
from tests.fakes import DOCUMENTS, SCREENS_PAYLOAD, FakeBackend, make_screens

ACCESS = "jwt-token"


async def test_start_sends_intro_then_welcome_with_buttons() -> None:
    backend = FakeBackend(
        intro=Intro(telegram_file_id="cached-id", video_url=None, video_url_expires_in=None),
    )
    message = FakeMessage.build()

    await handle_start(message, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    # Intro video first (by cached file_id), then the welcome text.
    assert message.videos and message.videos[0].media == "cached-id"
    assert len(message.sent) == 1
    welcome = message.sent[0]
    # Text is served verbatim from the bot_screens block — not hardcoded.
    assert welcome.text == SCREENS_PAYLOAD["welcome"]["text"]

    # The welcome keyboard exposes the benefits + start callbacks with
    # backend-served labels.
    rows = welcome.reply_markup.inline_keyboard
    labels = [button.text for row in rows for button in row]
    callbacks = [button.callback_data for row in rows for button in row]
    assert labels == [
        SCREENS_PAYLOAD["buttons"]["benefits"],
        SCREENS_PAYLOAD["buttons"]["start"],
    ]
    assert callbacks == [common.CB_SHOW_BENEFITS, common.CB_SHOW_PAYMENT]


async def test_start_without_intro_still_sends_welcome() -> None:
    backend = FakeBackend(
        intro=Intro(telegram_file_id=None, video_url=None, video_url_expires_in=None),
    )
    message = FakeMessage.build()

    await handle_start(message, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    # No intro configured -> no video, but the welcome text still goes out.
    assert message.videos == []
    assert len(message.sent) == 1
    assert message.sent[0].text == SCREENS_PAYLOAD["welcome"]["text"]


async def test_start_downloads_intro_and_caches_file_id() -> None:
    backend = FakeBackend(
        intro=Intro(
            telegram_file_id=None,
            video_url="https://s3.example/intro.mp4",
            video_url_expires_in=3600,
        ),
    )
    message = FakeMessage.build(video_file_id="telegram-id-42")

    await handle_start(message, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    # Downloaded once, sent as a buffered video, and the resulting file_id is
    # cached back to the backend.
    assert backend.downloaded_urls == ["https://s3.example/intro.mp4"]
    assert len(message.videos) == 1
    assert backend.set_intro_file_id_calls == ["telegram-id-42"]


async def test_start_payment_shows_503_alert_then_consent_screen() -> None:
    # Acquiring is stubbed: create_payment raises (HTTP 503). The detail is
    # surfaced as an alert and the user is moved to the consent screen with the
    # backend-served document links.
    backend = FakeBackend(payment_detail="Оплата временно недоступна.")
    callback = FakeCallback.build(data=common.CB_PAY)

    await start_payment(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    assert backend.create_payment_calls == 1
    # The 503 detail was shown as an alert.
    assert callback.answers == [{"text": "Оплата временно недоступна.", "show_alert": True}]
    # The consent screen (documents_intro + doc links) replaces the screen in place.
    consent = callback.fake_message.edits[-1]
    assert consent.text == SCREENS_PAYLOAD["documents_intro"]["text"]
    urls = [b.url for row in consent.reply_markup.inline_keyboard for b in row if b.url]
    assert urls == [doc.url for doc in DOCUMENTS]
    # Seamless: the consent screen is an edit, not a new message.
    assert callback.fake_message.sent == []


async def test_start_payment_without_503_still_reaches_consent() -> None:
    # If acquiring were available (no detail -> no raise), the user still lands
    # on the consent screen; the callback is just answered without an alert.
    backend = FakeBackend(payment_detail=None)
    callback = FakeCallback.build(data=common.CB_PAY)

    await start_payment(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    assert backend.create_payment_calls == 1
    assert callback.answers == [{"text": None, "show_alert": False}]
    consent = callback.fake_message.edits[-1]
    assert consent.text == SCREENS_PAYLOAD["documents_intro"]["text"]


async def test_accept_documents_persists_consent_and_opens_menu() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.CB_ACCEPT_DOCS)

    await accept_documents(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    # Consent is persisted to the backend (not cosmetic).
    assert backend.accept_consent_calls == 1
    edit = callback.fake_message.edits[-1]
    assert edit.text == SCREENS_PAYLOAD["menu_title"]
    callbacks = [b.callback_data for row in edit.reply_markup.inline_keyboard for b in row]
    assert callbacks == [
        common.CB_MENU_PRACTICES,
        common.CB_MENU_SUBSCRIPTION,
        common.CB_MENU_HELP,
        common.CB_MENU_DOCUMENTS,
    ]


async def test_start_consented_user_skips_onboarding_to_menu() -> None:
    # A returning, already-consented user lands straight on the menu: no intro
    # video, no welcome funnel — just the menu.
    backend = FakeBackend(
        intro=Intro(telegram_file_id="cached-id", video_url=None, video_url_expires_in=None),
        consent_accepted=True,
    )
    message = FakeMessage.build()

    await handle_start(message, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    assert message.videos == []
    assert len(message.sent) == 1
    menu_screen = message.sent[0]
    assert menu_screen.text == SCREENS_PAYLOAD["menu_title"]
    callbacks = [b.callback_data for row in menu_screen.reply_markup.inline_keyboard for b in row]
    assert callbacks == [
        common.CB_MENU_PRACTICES,
        common.CB_MENU_SUBSCRIPTION,
        common.CB_MENU_HELP,
        common.CB_MENU_DOCUMENTS,
    ]

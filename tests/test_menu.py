"""Tests for the help and documents menu items (CONTRACT §3, §4)."""

from __future__ import annotations

from qigong_tgbot.bot.handlers import menu
from qigong_tgbot.bot.keyboards import common
from tests.fake_telegram import FakeCallback
from tests.fakes import DOCUMENTS, SCREENS_PAYLOAD, FakeBackend, make_screens


async def test_help_shows_backend_faq_text() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.CB_MENU_HELP)

    await menu.menu_help(callback, make_screens())  # type: ignore[arg-type]

    # Help text is served from bot_screens.help.text — not hardcoded, edited in place.
    edit = callback.fake_message.edits[-1]
    assert edit.text == SCREENS_PAYLOAD["help"]["text"]
    assert callback.fake_message.sent == []
    # A back-to-menu button keeps help from being a dead-end.
    callbacks = [b.callback_data for row in edit.reply_markup.inline_keyboard for b in row]
    assert callbacks == [common.CB_BACK_MENU]
    assert backend.get_documents_calls == 0


async def test_documents_lists_backend_links() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.CB_MENU_DOCUMENTS)

    await menu.menu_documents(callback, backend, make_screens())  # type: ignore[arg-type]

    assert backend.get_documents_calls == 1
    # Documents open by editing the menu in place (no new message).
    edit = callback.fake_message.edits[-1]
    assert callback.fake_message.sent == []
    assert edit.text == SCREENS_PAYLOAD["documents_intro"]["text"]
    buttons = [button for row in edit.reply_markup.inline_keyboard for button in row]
    link_urls = [button.url for button in buttons if button.url]
    assert link_urls == [doc.url for doc in DOCUMENTS]
    # Reached from the menu (informational): a back-to-menu button, NOT «Принимаю».
    assert buttons[-1].callback_data == common.CB_BACK_MENU
    assert all(button.callback_data != common.CB_ACCEPT_DOCS for button in buttons)

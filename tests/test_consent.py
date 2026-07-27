"""Tests for the consent / documents screen (CONTRACT §4)."""

from __future__ import annotations

from qigong_tgbot.bot.keyboards import common
from tests.fakes import DOCUMENTS, make_screens


async def test_consent_keyboard_lists_three_doc_links_and_accept() -> None:
    screens = make_screens()

    markup = common.consent_keyboard(screens, DOCUMENTS)
    buttons = [button for row in markup.inline_keyboard for button in row]

    # Three document links (url buttons) + one «Принимаю» callback button.
    assert len(buttons) == 4

    link_buttons = buttons[:3]
    assert [button.text for button in link_buttons] == [doc.title for doc in DOCUMENTS]
    assert [button.url for button in link_buttons] == [doc.url for doc in DOCUMENTS]
    # No placeholder URLs — every link comes from the backend documents.
    assert all(button.url for button in link_buttons)

    accept = buttons[3]
    assert accept.text == screens.button("accept")
    assert accept.callback_data == common.CB_ACCEPT_DOCS


async def test_consent_keyboard_fetches_documents_from_backend() -> None:
    # The documents are passed in by the handler after fetching them from the
    # backend; the keyboard never invents URLs of its own.
    screens = make_screens()
    markup = common.consent_keyboard(screens, DOCUMENTS)
    urls = [button.url for row in markup.inline_keyboard for button in row if button.url]
    assert urls == [doc.url for doc in DOCUMENTS]

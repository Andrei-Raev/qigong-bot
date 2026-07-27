"""Tests for the Screens accessor (NO-FALLBACKS: missing key -> error)."""

from __future__ import annotations

import pytest

from qigong_tgbot.backend.screens import Screens, ScreensError
from tests.fakes import SCREENS_PAYLOAD, make_screens


def test_screens_renders_backend_texts() -> None:
    screens = make_screens()
    assert screens.welcome == SCREENS_PAYLOAD["welcome"]["text"]
    assert screens.payment == SCREENS_PAYLOAD["payment"]["text"]
    assert screens.menu_title == SCREENS_PAYLOAD["menu_title"]
    assert screens.button("pay") == SCREENS_PAYLOAD["buttons"]["pay"]
    assert screens.subscription("none") == SCREENS_PAYLOAD["subscription"]["none"]


def test_missing_text_raises_operational_error() -> None:
    screens = Screens(payload={})
    with pytest.raises(ScreensError):
        _ = screens.welcome


def test_missing_button_raises_operational_error() -> None:
    screens = Screens(payload={"buttons": {}})
    with pytest.raises(ScreensError):
        screens.button("pay")


def test_empty_text_is_treated_as_missing() -> None:
    screens = Screens(payload={"welcome": {"text": ""}})
    with pytest.raises(ScreensError):
        _ = screens.welcome

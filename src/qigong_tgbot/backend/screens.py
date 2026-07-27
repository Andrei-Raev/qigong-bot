"""Typed accessor over the ``bot_screens`` content block.

All user-facing material (screen texts, button labels, the price) lives in the
backend ``bot_screens`` block. This module wraps the raw payload so handlers
never dig into raw dict keys. A missing required key raises
:class:`ScreensError` (an operational error) — NEVER a hardcoded placeholder.
"""

from dataclasses import dataclass
from typing import Any

from qigong_tgbot.backend.errors import BackendError


class ScreensError(BackendError):
    """Raised when the ``bot_screens`` block is missing a required key."""


@dataclass(frozen=True, slots=True)
class Screens:
    """Read-only view over the ``bot_screens`` payload."""

    payload: dict[str, Any]

    # --- screen texts ---

    @property
    def welcome(self) -> str:
        """Screen 1 — welcome text."""
        return self._text("welcome")

    @property
    def benefits(self) -> str:
        """Screen 2 — benefits text."""
        return self._text("benefits")

    @property
    def payment(self) -> str:
        """Screen 3 — payment text (price comes from here)."""
        return self._text("payment")

    @property
    def after_payment(self) -> str:
        """Screen 4 — post-payment / welcome text."""
        return self._text("after_payment")

    @property
    def help(self) -> str:
        """Help / FAQ text."""
        return self._text("help")

    @property
    def documents_intro(self) -> str:
        """Intro text for the consent / documents screen."""
        return self._text("documents_intro")

    @property
    def expiry_notification(self) -> str:
        """Notification body for the 3-day expiry warning ({expires_at}).

        Read from ``notifications.expiry_3d`` when present, otherwise the §3
        ``errors.expired`` template, both backend-served (never hardcoded).
        """
        notifications = self.payload.get("notifications")
        if isinstance(notifications, dict):
            value = notifications.get("expiry_3d")
            if isinstance(value, str) and value:
                return value
        return self._nested("errors", "expired")

    @property
    def menu_title(self) -> str:
        """Main-menu title."""
        return self._string("menu_title")

    # --- nested groups ---

    def subscription(self, key: str) -> str:
        """Return a subscription status template by key (active/none/…)."""
        return self._nested("subscription", key)

    def error(self, key: str) -> str:
        """Return an error message template by key (subscription_required/…)."""
        return self._nested("errors", key)

    def button(self, key: str) -> str:
        """Return a button label by key."""
        return self._nested("buttons", key)

    # --- internals ---

    def _section(self, key: str) -> dict[str, Any]:
        section = self.payload.get(key)
        if not isinstance(section, dict):
            message = f"bot_screens missing section '{key}'"
            raise ScreensError(message)
        return section

    def _text(self, key: str) -> str:
        text = self._section(key).get("text")
        if not isinstance(text, str) or not text:
            message = f"bot_screens.{key}.text is missing or empty"
            raise ScreensError(message)
        return text

    def _string(self, key: str) -> str:
        value = self.payload.get(key)
        if not isinstance(value, str) or not value:
            message = f"bot_screens.{key} is missing or empty"
            raise ScreensError(message)
        return value

    def _nested(self, section: str, key: str) -> str:
        value = self._section(section).get(key)
        if not isinstance(value, str) or not value:
            message = f"bot_screens.{section}.{key} is missing or empty"
            raise ScreensError(message)
        return value

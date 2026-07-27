"""Regression: ADMIN_IDS must load from the environment without JSON pre-parsing.

`frozenset[int]` is a "complex" type, so pydantic-settings would try `json.loads`
on the raw env value before the comma-split validator runs. An empty or
comma-separated `ADMIN_IDS` is not valid JSON, so the bot crashed on startup
until the field was annotated with `NoDecode`. These tests use the env source.
"""

import pytest

from qigong_tgbot.config import Settings


def test_admin_ids_empty_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_IDS", "")
    settings = Settings(_env_file=None)
    assert settings.admin_ids == frozenset()


def test_admin_ids_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADMIN_IDS", raising=False)
    settings = Settings(_env_file=None)
    assert settings.admin_ids == frozenset()


def test_admin_ids_csv_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_IDS", "1, 2 ,3")
    settings = Settings(_env_file=None)
    assert settings.admin_ids == frozenset({1, 2, 3})

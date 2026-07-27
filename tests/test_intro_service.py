"""Tests for the intro-video delivery branches (CONTRACT §5)."""

from __future__ import annotations

import pytest

from qigong_tgbot.backend.client import Intro
from qigong_tgbot.bot.services.intro import deliver_intro
from tests.fakes import FakeBackend, FakeVideoSink


async def test_intro_uses_cached_file_id() -> None:
    backend = FakeBackend(
        intro=Intro(telegram_file_id="cached-id", video_url=None, video_url_expires_in=None),
    )
    sink = FakeVideoSink()

    sent = await deliver_intro(sink=sink, backend=backend)  # type: ignore[arg-type]

    assert sent is True
    assert sink.sent_file_ids == ["cached-id"]
    assert sink.sent_bytes == []
    # No download and no re-cache when the file_id is already known.
    assert backend.downloaded_urls == []
    assert backend.set_intro_file_id_calls == []


async def test_intro_downloads_then_caches_new_file_id() -> None:
    backend = FakeBackend(
        intro=Intro(
            telegram_file_id=None,
            video_url="https://s3.example/intro.mp4",
            video_url_expires_in=3600,
        ),
        download_bytes=b"the-mp4-bytes",
    )
    sink = FakeVideoSink(file_id_for_bytes="fresh-file-id")

    sent = await deliver_intro(sink=sink, backend=backend)  # type: ignore[arg-type]

    assert sent is True
    assert backend.downloaded_urls == ["https://s3.example/intro.mp4"]
    assert sink.sent_bytes == [b"the-mp4-bytes"]
    assert sink.sent_file_ids == []
    # The newly minted Telegram file_id is cached back to the backend.
    assert backend.set_intro_file_id_calls == ["fresh-file-id"]


async def test_intro_not_configured_sends_nothing() -> None:
    backend = FakeBackend(
        intro=Intro(telegram_file_id=None, video_url=None, video_url_expires_in=None),
    )
    sink = FakeVideoSink()

    sent = await deliver_intro(sink=sink, backend=backend)  # type: ignore[arg-type]

    assert sent is False
    assert sink.sent_file_ids == []
    assert sink.sent_bytes == []
    assert backend.set_intro_file_id_calls == []


@pytest.mark.parametrize("file_id_for_bytes", [None])
async def test_intro_download_without_returned_file_id_skips_cache(file_id_for_bytes: None) -> None:
    backend = FakeBackend(
        intro=Intro(
            telegram_file_id=None,
            video_url="https://s3.example/intro.mp4",
            video_url_expires_in=3600,
        ),
    )
    sink = FakeVideoSink(file_id_for_bytes=file_id_for_bytes)

    sent = await deliver_intro(sink=sink, backend=backend)  # type: ignore[arg-type]

    assert sent is True
    assert backend.set_intro_file_id_calls == []

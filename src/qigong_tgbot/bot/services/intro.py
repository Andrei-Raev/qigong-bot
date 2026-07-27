"""Intro-video delivery: file_id fast path vs presigned-URL download path.

Per CONTRACT §5: prefer the cached Telegram ``file_id``; otherwise download
the presigned ``video_url`` bytes, send as a Telegram video, then cache the
resulting ``file_id`` back to the backend. If neither is configured this is
logged as "no intro configured" (NOT a fallback) and nothing is sent.
"""

from typing import Protocol

import structlog

from qigong_tgbot.backend.client import BackendClient

logger = structlog.get_logger(__name__)


class VideoSink(Protocol):
    """Something that can send a Telegram video to a chat.

    Implemented over an aiogram ``Message`` in production and over a fake in
    tests. ``send_video_bytes`` returns the new Telegram ``file_id``.
    """

    async def send_video_file_id(self, file_id: str) -> None:
        """Send a video referenced by an existing Telegram file_id."""
        ...

    async def send_video_bytes(self, data: bytes, *, filename: str) -> str | None:
        """Send a video from raw bytes; return the resulting file_id, if any."""
        ...


async def deliver_intro(
    *,
    sink: VideoSink,
    backend: BackendClient,
) -> bool:
    """Deliver the intro video. Returns True if a video was sent.

    file_id present -> send by file_id.
    else video_url present -> download bytes, send, cache the new file_id.
    else -> log "no intro configured" and send nothing.
    """
    intro = await backend.get_intro()

    if intro.telegram_file_id is not None:
        await sink.send_video_file_id(intro.telegram_file_id)
        return True

    if intro.video_url is not None:
        data = await backend.download(intro.video_url)
        file_id = await sink.send_video_bytes(data, filename="intro.mp4")
        if file_id is not None:
            await backend.set_intro_file_id(file_id=file_id)
        return True

    logger.warning("no_intro_configured")
    return False

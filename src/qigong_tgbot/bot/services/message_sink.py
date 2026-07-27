"""Adapter implementing :class:`VideoSink` over an aiogram ``Message``."""

from aiogram.types import BufferedInputFile, Message


class MessageVideoSink:
    """Send videos into the chat of a given aiogram ``Message``."""

    def __init__(self, message: Message) -> None:
        """Store the message whose chat receives the videos."""
        self._message = message

    async def send_video_file_id(self, file_id: str) -> None:
        """Send a video by an existing Telegram file_id."""
        await self._message.answer_video(file_id)

    async def send_video_bytes(self, data: bytes, *, filename: str) -> str | None:
        """Send a video from bytes; return the cached file_id, if Telegram gives one."""
        sent = await self._message.answer_video(BufferedInputFile(data, filename=filename))
        return sent.video.file_id if sent.video is not None else None

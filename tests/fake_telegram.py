"""Recording fakes for aiogram Message / CallbackQuery.

These subclass the real aiogram types (so handler ``isinstance(..., Message)``
guards pass) but override every outbound method to record calls instead of
performing network I/O. The handlers can therefore be exercised end-to-end
without real Telegram.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from aiogram.types import CallbackQuery, Chat
from aiogram.types import Message as AiogramMessage

_CHAT = Chat.model_construct(id=1, type="private")
_NOW = datetime(2026, 6, 26, tzinfo=UTC)


@dataclass
class SentMessage:
    """A recorded text message the bot produced."""

    text: str
    reply_markup: Any | None = None


@dataclass
class SentVideo:
    """A recorded video the bot produced (by file_id or buffered bytes)."""

    media: Any


@dataclass
class _Video:
    file_id: str


@dataclass
class _Sent:
    """Return value of ``answer_video`` carrying the cached file_id."""

    video: _Video


class FakeMessage(AiogramMessage):
    """A real ``Message`` that records ``answer`` / ``answer_video`` / ``edit_text``."""

    @classmethod
    def build(cls, *, video_file_id: str = "telegram-returned-file-id") -> FakeMessage:
        """Construct a recording message without pydantic validation."""
        instance = cls.model_construct(message_id=1, date=_NOW, chat=_CHAT)
        instance.__dict__["_sent"] = []
        instance.__dict__["_videos"] = []
        instance.__dict__["_edits"] = []
        instance.__dict__["_video_file_id"] = video_file_id
        return instance

    @property
    def sent(self) -> list[SentMessage]:
        return self.__dict__["_sent"]

    @property
    def videos(self) -> list[SentVideo]:
        return self.__dict__["_videos"]

    @property
    def edits(self) -> list[SentMessage]:
        return self.__dict__["_edits"]

    async def answer(self, text: str, reply_markup: Any | None = None, **_: Any) -> FakeMessage:
        self.sent.append(SentMessage(text=text, reply_markup=reply_markup))
        return self

    async def answer_video(self, video: Any, **_: Any) -> _Sent:
        self.videos.append(SentVideo(media=video))
        return _Sent(video=_Video(file_id=self.__dict__["_video_file_id"]))

    async def edit_text(self, text: str, reply_markup: Any | None = None, **_: Any) -> None:
        self.edits.append(SentMessage(text=text, reply_markup=reply_markup))


class FakeCallback(CallbackQuery):
    """A real ``CallbackQuery`` that records ``answer`` and exposes a fake message."""

    @classmethod
    def build(cls, *, data: str = "", message: FakeMessage | None = None) -> FakeCallback:
        """Construct a recording callback without pydantic validation."""
        msg = message or FakeMessage.build()
        instance = cls.model_construct(
            id="cb-1",
            chat_instance="chat-instance",
            data=data,
            message=msg,
        )
        instance.__dict__["_answers"] = []
        return instance

    @property
    def answers(self) -> list[dict[str, Any]]:
        return self.__dict__["_answers"]

    @property
    def fake_message(self) -> FakeMessage:
        assert isinstance(self.message, FakeMessage)
        return self.message

    async def answer(
        self,
        text: str | None = None,
        *,
        show_alert: bool = False,
        **_: Any,
    ) -> bool:
        self.answers.append({"text": text, "show_alert": show_alert})
        return True


@dataclass
class _FileBuffer:
    """Minimal stand-in for the BytesIO returned by ``Bot.download``."""

    data: bytes

    def read(self) -> bytes:
        return self.data


@dataclass
class FakeBot:
    """Records ``download`` calls and returns canned bytes."""

    file_bytes: bytes = b"practice-video-bytes"
    downloaded: list[str] = field(default_factory=list)

    async def download(self, file_id: str) -> _FileBuffer:
        self.downloaded.append(file_id)
        return _FileBuffer(data=self.file_bytes)


@dataclass
class FakeVideo:
    """A minimal video attachment for admin add-practice tests."""

    file_id: str
    mime_type: str | None = "video/mp4"


@dataclass
class FakeUser:
    """A minimal Telegram user for admin gating tests."""

    id: int


class FakeAdminMessage:
    """Records ``answer`` and exposes text/video/from_user/bot like a Message.

    The admin handlers only touch this surface; a full aiogram ``Message`` is
    unnecessary and would require pydantic plumbing for the optional fields.
    """

    def __init__(
        self,
        *,
        text: str | None = None,
        from_user: FakeUser | None = None,
        video: FakeVideo | None = None,
        bot: FakeBot | None = None,
    ) -> None:
        self.text = text
        self.from_user = from_user
        self.video = video
        self.document = None
        self.bot = bot
        self.answers: list[str] = []

    async def answer(self, text: str, **_: Any) -> None:
        self.answers.append(text)


@dataclass
class RecordedSend:
    """A notification send recorded by :class:`RecordingNotificationSink`."""

    telegram_id: int
    text: str
    reply_markup: Any | None


@dataclass
class RecordingNotificationSink:
    """Records notification sends; can be told to fail for specific chats."""

    fail_for: frozenset[int] = field(default_factory=frozenset)
    sends: list[RecordedSend] = field(default_factory=list)

    async def send(
        self,
        *,
        telegram_id: int,
        text: str,
        reply_markup: Any | None,
    ) -> None:
        if telegram_id in self.fail_for:
            message = f"send failed for {telegram_id}"
            raise RuntimeError(message)
        self.sends.append(
            RecordedSend(telegram_id=telegram_id, text=text, reply_markup=reply_markup),
        )

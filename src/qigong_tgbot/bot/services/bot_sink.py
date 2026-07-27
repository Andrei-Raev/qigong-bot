"""Adapter implementing :class:`NotificationSink` over an aiogram ``Bot``."""

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup


class BotNotificationSink:
    """Send notification messages to chats via the aiogram ``Bot``."""

    def __init__(self, bot: Bot) -> None:
        """Store the bot used to deliver messages."""
        self._bot = bot

    async def send(
        self,
        *,
        telegram_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | None,
    ) -> None:
        """Send a text message (with optional inline keyboard) to a chat."""
        await self._bot.send_message(
            chat_id=telegram_id,
            text=text,
            reply_markup=reply_markup,
        )

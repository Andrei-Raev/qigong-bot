"""Shared helpers for callback-query handlers."""

from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message


async def edit_screen(
    callback: CallbackQuery,
    text: str,
    markup: InlineKeyboardMarkup,
) -> None:
    """Replace the callback message text/markup in place and acknowledge it."""
    if isinstance(callback.message, Message):
        await callback.message.edit_text(text, reply_markup=markup)
    await callback.answer()


async def answer_text(callback: CallbackQuery, text: str) -> None:
    """Acknowledge the callback and send a new text message."""
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.answer(text)

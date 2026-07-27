"""Filter that admits only configured admin Telegram ids."""

from collections.abc import Container

from aiogram.filters import BaseFilter
from aiogram.types import Message


class AdminFilter(BaseFilter):
    """Pass only messages from a Telegram id in ``admin_ids``."""

    def __init__(self, admin_ids: Container[int]) -> None:
        """Store the set of admitted Telegram ids."""
        self._admin_ids = admin_ids

    async def __call__(self, message: Message) -> bool:
        """Return whether the message author is an admin."""
        user = message.from_user
        return user is not None and user.id in self._admin_ids

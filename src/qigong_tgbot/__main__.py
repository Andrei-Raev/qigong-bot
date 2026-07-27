"""Entrypoint: ``python -m qigong_tgbot``."""

import asyncio
import contextlib

from qigong_tgbot.bot.factory import run


def main() -> None:
    """Run the bot until interrupted."""
    with contextlib.suppress(KeyboardInterrupt, SystemExit):
        asyncio.run(run())


if __name__ == "__main__":
    main()

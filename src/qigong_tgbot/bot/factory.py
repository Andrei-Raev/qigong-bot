"""Bot/dispatcher construction and the long-polling entrypoint."""

import asyncio
import contextlib

import structlog
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from qigong_tgbot.backend.client import BackendClient
from qigong_tgbot.bot.handlers import admin, menu, start
from qigong_tgbot.bot.middlewares.auth import AuthMiddleware
from qigong_tgbot.bot.middlewares.errors import ErrorMiddleware
from qigong_tgbot.bot.middlewares.screens import ScreensMiddleware
from qigong_tgbot.bot.services.bot_sink import BotNotificationSink
from qigong_tgbot.bot.services.notifications import run_poller
from qigong_tgbot.config import Settings, get_settings
from qigong_tgbot.logging import configure_logging

logger = structlog.get_logger(__name__)


def build_dispatcher(
    backend: BackendClient,
    *,
    admin_ids: frozenset[int],
) -> tuple[Dispatcher, ScreensMiddleware]:
    """Build a dispatcher with middlewares and routers wired in.

    Returns the dispatcher and the screens middleware (whose TTL cache the
    notifications poller reuses).
    """
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["backend"] = backend

    error_middleware = ErrorMiddleware()
    dispatcher.message.outer_middleware(error_middleware)
    dispatcher.callback_query.outer_middleware(error_middleware)

    auth_middleware = AuthMiddleware(backend)
    dispatcher.message.middleware(auth_middleware)
    dispatcher.callback_query.middleware(auth_middleware)

    screens_middleware = ScreensMiddleware(backend)
    dispatcher.message.middleware(screens_middleware)
    dispatcher.callback_query.middleware(screens_middleware)

    # Admin router first so its command filters claim admin messages.
    dispatcher.include_router(admin.build_admin_router(admin_ids=admin_ids))
    dispatcher.include_router(start.router)
    dispatcher.include_router(menu.router)
    return dispatcher, screens_middleware


def _build_bot(settings: Settings) -> Bot:
    """Create the Bot, using a self-hosted API server when configured."""
    session: AiohttpSession | None = None
    if settings.bot_api_server_url:
        session = AiohttpSession(api=TelegramAPIServer.from_base(settings.bot_api_server_url))
    return Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def run() -> None:
    """Configure and start the bot in long-polling mode."""
    settings = get_settings()
    configure_logging(level=settings.log_level, json_logs=settings.log_json)

    if not settings.bot_token:
        message = "BOT_TOKEN is required"
        raise RuntimeError(message)

    bot = _build_bot(settings)
    backend = BackendClient(
        base_url=settings.backend_base_url,
        bot_key=settings.backend_bot_key,
        admin_key=settings.backend_admin_key,
    )
    dispatcher, screens_middleware = build_dispatcher(backend, admin_ids=settings.admin_ids)

    poller = asyncio.create_task(
        run_poller(
            backend=backend,
            screens_provider=screens_middleware,
            sink=BotNotificationSink(bot),
            interval_seconds=settings.notify_poll_interval_seconds,
        ),
        name="notifications-poller",
    )

    logger.info("bot_starting", backend=settings.backend_base_url)
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dispatcher.start_polling(bot)
    finally:
        poller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poller
        await backend.aclose()
        await bot.session.close()

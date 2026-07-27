"""Admin commands, gated by ``settings.admin_ids`` and the ``X-Admin-Key``.

Commands: list/count subscribers, grant/revoke a subscription, broadcast, and
a stepwise "add practice" flow (create exercise -> presign -> upload bytes ->
attach video object key), which triggers the backend ``new_practice`` enqueue.

These strings are operational admin prompts (not the user-facing onboarding copy
governed by NO-FALLBACKS), so they live here as plain constants.
"""
# ruff: noqa: RUF001

from __future__ import annotations

import structlog
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Document as TgDocument
from aiogram.types import Message, Video

from qigong_tgbot.backend.client import BackendClient, SubscriberList
from qigong_tgbot.bot.filters.admin import AdminFilter

logger = structlog.get_logger(__name__)

_CANCEL = "отмена"
_DEFAULT_VIDEO_CONTENT_TYPE = "video/mp4"


class AddPractice(StatesGroup):
    """Stepwise state for the admin "add practice" flow."""

    course_id = State()
    title = State()
    description = State()
    video = State()


class Grant(StatesGroup):
    """Single-step state collecting a user id to grant."""

    user_id = State()


class Revoke(StatesGroup):
    """Single-step state collecting a subscription id to revoke."""

    subscription_id = State()


class Broadcast(StatesGroup):
    """Single-step state collecting a broadcast text."""

    text = State()


def build_admin_router(*, admin_ids: frozenset[int]) -> Router:
    """Build the admin router, gated to the configured admin ids."""
    router = Router(name="admin")
    admin = AdminFilter(admin_ids)
    router.message.filter(admin)

    router.message.register(handle_cancel, Command("cancel"))
    router.message.register(handle_cancel, F.text.lower() == _CANCEL)

    router.message.register(handle_admin_help, Command("admin"))
    router.message.register(handle_subscribers, Command("subscribers"))
    router.message.register(start_grant, Command("grant"))
    router.message.register(start_revoke, Command("revoke"))
    router.message.register(start_broadcast, Command("broadcast"))
    router.message.register(start_add_practice, Command("addpractice"))

    router.message.register(grant_collect_user_id, StateFilter(Grant.user_id))
    router.message.register(revoke_collect_id, StateFilter(Revoke.subscription_id))
    router.message.register(broadcast_collect_text, StateFilter(Broadcast.text))
    router.message.register(add_practice_course_id, StateFilter(AddPractice.course_id))
    router.message.register(add_practice_title, StateFilter(AddPractice.title))
    router.message.register(add_practice_description, StateFilter(AddPractice.description))
    router.message.register(add_practice_video, StateFilter(AddPractice.video))
    return router


async def handle_cancel(message: Message, state: FSMContext) -> None:
    """Abort any in-progress admin flow."""
    if await state.get_state() is not None:
        await state.clear()
        await message.answer("Отменено.")


async def handle_admin_help(message: Message) -> None:
    """List the available admin commands."""
    await message.answer(
        "Админ-команды:\n"
        "/subscribers — список и количество активных подписчиков\n"
        "/grant — выдать подписку (по user_id)\n"
        "/revoke — отозвать подписку (по subscription_id)\n"
        "/broadcast — рассылка активным подписчикам\n"
        "/addpractice — добавить практику (видео)\n"
        "/cancel — отменить текущее действие",
    )


async def handle_subscribers(message: Message, backend: BackendClient) -> None:
    """Show the count and list of active subscribers."""
    listing = await backend.subscribers(active=True)
    await message.answer(_render_subscribers(listing))


# --- Grant ----------------------------------------------------------------------


async def start_grant(message: Message, state: FSMContext) -> None:
    """Begin the grant flow by asking for a user id."""
    await state.set_state(Grant.user_id)
    await message.answer("Введи user_id (UUID) для выдачи подписки. /cancel — отмена.")


async def grant_collect_user_id(
    message: Message,
    state: FSMContext,
    backend: BackendClient,
) -> None:
    """Grant a bot_monthly subscription to the supplied user id."""
    user_id = (message.text or "").strip()
    if not user_id:
        await message.answer("Нужен user_id. Попробуй ещё раз или /cancel.")
        return
    await backend.grant(user_id=user_id, plan_type="bot_monthly")
    await state.clear()
    await message.answer(f"Подписка выдана пользователю {user_id}.")


# --- Revoke ---------------------------------------------------------------------


async def start_revoke(message: Message, state: FSMContext) -> None:
    """Begin the revoke flow by asking for a subscription id."""
    await state.set_state(Revoke.subscription_id)
    await message.answer("Введи subscription_id (UUID) для отзыва. /cancel — отмена.")


async def revoke_collect_id(
    message: Message,
    state: FSMContext,
    backend: BackendClient,
) -> None:
    """Revoke the supplied subscription id."""
    subscription_id = (message.text or "").strip()
    if not subscription_id:
        await message.answer("Нужен subscription_id. Попробуй ещё раз или /cancel.")
        return
    await backend.revoke(subscription_id=subscription_id)
    await state.clear()
    await message.answer(f"Подписка {subscription_id} отозвана.")


# --- Broadcast ------------------------------------------------------------------


async def start_broadcast(message: Message, state: FSMContext) -> None:
    """Begin the broadcast flow by asking for the text."""
    await state.set_state(Broadcast.text)
    await message.answer("Введи текст рассылки для активных подписчиков. /cancel — отмена.")


async def broadcast_collect_text(
    message: Message,
    state: FSMContext,
    backend: BackendClient,
) -> None:
    """Enqueue a broadcast to all active subscribers."""
    text = (message.text or "").strip()
    if not text:
        await message.answer("Текст пустой. Попробуй ещё раз или /cancel.")
        return
    queued = await backend.broadcast(text=text)
    await state.clear()
    await message.answer(f"Рассылка поставлена в очередь: {queued} получателей.")


# --- Add practice ---------------------------------------------------------------


async def start_add_practice(message: Message, state: FSMContext) -> None:
    """Begin the add-practice flow by asking for the course id."""
    await state.set_state(AddPractice.course_id)
    await message.answer("Добавление практики. Введи course_id (UUID). /cancel — отмена.")


async def add_practice_course_id(message: Message, state: FSMContext) -> None:
    """Store the course id and ask for the title."""
    course_id = (message.text or "").strip()
    if not course_id:
        await message.answer("Нужен course_id. Попробуй ещё раз или /cancel.")
        return
    await state.update_data(course_id=course_id)
    await state.set_state(AddPractice.title)
    await message.answer("Введи название практики.")


async def add_practice_title(message: Message, state: FSMContext) -> None:
    """Store the title and ask for the description."""
    title = (message.text or "").strip()
    if not title:
        await message.answer("Название пустое. Попробуй ещё раз или /cancel.")
        return
    await state.update_data(title=title)
    await state.set_state(AddPractice.description)
    await message.answer("Введи описание практики.")


async def add_practice_description(message: Message, state: FSMContext) -> None:
    """Store the description and ask for the video file."""
    description = (message.text or "").strip()
    if not description:
        await message.answer("Описание пустое. Попробуй ещё раз или /cancel.")
        return
    await state.update_data(description=description)
    await state.set_state(AddPractice.video)
    await message.answer("Пришли видео практики (как видео или файл).")


async def add_practice_video(
    message: Message,
    state: FSMContext,
    backend: BackendClient,
) -> None:
    """Create the exercise, upload the video bytes, and attach the object key."""
    file_id, content_type = _extract_video(message)
    if file_id is None:
        await message.answer("Нужно видео. Пришли видео или файл, либо /cancel.")
        return
    if message.bot is None:
        await message.answer("Не удалось получить доступ к файлу. Попробуй ещё раз.")
        return

    data = await state.get_data()
    await state.clear()

    exercise_id = await backend.create_exercise(
        course_id=str(data["course_id"]),
        title=str(data["title"]),
        description=str(data["description"]),
    )
    video_bytes = await _download_telegram_file(message, file_id)
    presigned = await backend.presign_upload(
        resource_type="exercise_video",
        resource_id=exercise_id,
        content_type=content_type,
    )
    await backend.upload_bytes(url=presigned.url, data=video_bytes, content_type=content_type)
    await backend.patch_exercise_video(
        exercise_id=exercise_id,
        video_object_key=presigned.object_key,
    )
    await message.answer(f"Практика добавлена (exercise_id={exercise_id}).")


def _extract_video(message: Message) -> tuple[str | None, str]:
    """Return ``(file_id, content_type)`` for a video sent as video or document."""
    video: Video | None = message.video
    if video is not None:
        return video.file_id, video.mime_type or _DEFAULT_VIDEO_CONTENT_TYPE
    document: TgDocument | None = message.document
    if document is not None:
        return document.file_id, document.mime_type or _DEFAULT_VIDEO_CONTENT_TYPE
    return None, _DEFAULT_VIDEO_CONTENT_TYPE


async def _download_telegram_file(message: Message, file_id: str) -> bytes:
    """Download a Telegram file's bytes via the bot API."""
    assert message.bot is not None
    buffer = await message.bot.download(file_id)
    if buffer is None:
        message_text = "telegram returned no file content"
        raise RuntimeError(message_text)
    return buffer.read()


def _render_subscribers(listing: SubscriberList) -> str:
    """Render the subscriber listing into a human-readable message."""
    if listing.count == 0:
        return "Активных подписчиков нет."
    lines = [f"Активных подписчиков: {listing.count}", ""]
    for item in listing.items:
        handle = f"@{item.username}" if item.username else (item.first_name or "—")
        lines.append(f"• {handle} (tg={item.telegram_id}) до {item.expires_at[:10]}")
    return "\n".join(lines)

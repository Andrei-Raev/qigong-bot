"""Main menu handlers: practices, subscription, help and documents.

All copy is served from the backend ``bot_screens`` block (injected as
``screens``). The practices catalog, exercise cards, gated video delivery,
and subscription cancellation all live here (CONTRACT §6, §8, §3).

Every navigation step edits the current screen message in place so the chat
stays a single, app-like surface. Only videos (a text message cannot become a
video) and push notifications are separate messages.
"""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from qigong_tgbot.backend.client import BackendClient, Course, Exercise, SubscriptionStatus
from qigong_tgbot.backend.errors import SubscriptionRequiredError
from qigong_tgbot.backend.screens import Screens
from qigong_tgbot.bot.handlers.utils import edit_screen
from qigong_tgbot.bot.keyboards import common
from qigong_tgbot.bot.services.message_sink import MessageVideoSink
from qigong_tgbot.bot.services.practice_video import deliver_practice

router = Router(name="menu")


@router.message(Command("menu"))
async def handle_menu(message: Message, screens: Screens) -> None:
    """Show the subscriber main menu."""
    await message.answer(screens.menu_title, reply_markup=common.main_menu_keyboard(screens))


@router.callback_query(F.data == common.CB_BACK_MENU)
async def back_to_menu(callback: CallbackQuery, screens: Screens) -> None:
    """Return to the main menu, editing the current screen in place."""
    await edit_screen(callback, screens.menu_title, common.main_menu_keyboard(screens))


# --- Practices catalog -----------------------------------------------------------


@router.callback_query(F.data == common.CB_MENU_PRACTICES)
@router.callback_query(F.data == common.CB_BACK_PRACTICES)
async def menu_practices(
    callback: CallbackQuery,
    backend: BackendClient,
    screens: Screens,
) -> None:
    """List the practice courses grouped by tag (Утро/Вечер and others)."""
    courses = await backend.list_courses()
    await edit_screen(callback, screens.menu_title, common.courses_keyboard(screens, courses))


@router.callback_query(F.data.startswith(common.CB_COURSE_PREFIX))
@router.callback_query(F.data.startswith(common.CB_BACK_COURSE_PREFIX))
async def open_course(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Show a course card: its gated exercise list (or a paywall on 403)."""
    course_id = _id_after_prefix(callback.data)
    if course_id is None:
        await callback.answer()
        return
    try:
        exercises = await backend.list_exercises(
            access_token=access_token,
            course_id=course_id,
        )
    except SubscriptionRequiredError:
        await _show_paywall(callback, screens)
        return
    course = await _find_course(backend, course_id)
    text = _course_card_text(course, course_id)
    await edit_screen(callback, text, common.course_card_keyboard(screens, exercises))


@router.callback_query(F.data.startswith(common.CB_EXERCISE_PREFIX))
async def open_exercise(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Show an exercise card with the ▶ watch button."""
    exercise_id = _id_after_prefix(callback.data)
    if exercise_id is None:
        await callback.answer()
        return
    try:
        exercise = await backend.get_exercise(access_token=access_token, exercise_id=exercise_id)
    except SubscriptionRequiredError:
        await _show_paywall(callback, screens)
        return
    await edit_screen(
        callback,
        _exercise_card_text(exercise),
        common.exercise_card_keyboard(screens, exercise.course_id, exercise.id),
    )


@router.callback_query(F.data.startswith(common.CB_WATCH_PREFIX))
async def watch_exercise(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Deliver the practice as a Telegram video (file_id or download+cache)."""
    exercise_id = _id_after_prefix(callback.data)
    if exercise_id is None or not isinstance(callback.message, Message):
        await callback.answer()
        return
    try:
        exercise = await backend.get_exercise(access_token=access_token, exercise_id=exercise_id)
        await callback.answer()
        await deliver_practice(
            sink=MessageVideoSink(callback.message),
            backend=backend,
            access_token=access_token,
            exercise=exercise,
        )
    except SubscriptionRequiredError:
        await _show_paywall(callback, screens)


@router.callback_query(F.data.startswith(common.CB_OPEN_PRACTICE_PREFIX))
async def open_practice_from_notification(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Deep-link from a ``new_practice`` notification: open the course card."""
    course_id = _id_after_prefix(callback.data)
    if course_id is None:
        await callback.answer()
        return
    try:
        exercises = await backend.list_exercises(
            access_token=access_token,
            course_id=course_id,
        )
    except SubscriptionRequiredError:
        await _show_paywall(callback, screens)
        return
    await callback.answer()
    if isinstance(callback.message, Message):
        course = await _find_course(backend, course_id)
        await callback.message.answer(
            _course_card_text(course, course_id),
            reply_markup=common.course_card_keyboard(screens, exercises),
        )


# --- Subscription ----------------------------------------------------------------


@router.callback_query(F.data == common.CB_MENU_SUBSCRIPTION)
async def menu_subscription(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Show the user's subscription status with a cancel button when active."""
    status = await backend.get_subscription(access_token=access_token)
    await edit_screen(
        callback,
        _format_subscription(status, screens),
        common.subscription_keyboard(screens, can_cancel=_can_cancel(status)),
    )


@router.callback_query(F.data == common.CB_SUB_CANCEL)
async def cancel_subscription(
    callback: CallbackQuery,
    backend: BackendClient,
    access_token: str,
    screens: Screens,
) -> None:
    """Cancel auto-renew and re-render the (now cancelled) subscription card."""
    status = await backend.cancel_subscription(access_token=access_token)
    await edit_screen(
        callback,
        _format_subscription(status, screens),
        common.subscription_keyboard(screens, can_cancel=_can_cancel(status)),
    )


# --- Help & documents ------------------------------------------------------------


@router.callback_query(F.data == common.CB_MENU_HELP)
async def menu_help(callback: CallbackQuery, screens: Screens) -> None:
    """Show help / FAQ, editing in place with a back-to-menu button."""
    await edit_screen(callback, screens.help, common.help_keyboard(screens))


@router.callback_query(F.data == common.CB_MENU_DOCUMENTS)
async def menu_documents(
    callback: CallbackQuery,
    backend: BackendClient,
    screens: Screens,
) -> None:
    """List the legal documents with their links (edit in place, back to menu)."""
    documents = await backend.get_documents()
    await edit_screen(
        callback,
        screens.documents_intro,
        common.documents_keyboard(screens, documents),
    )


# --- Helpers ---------------------------------------------------------------------


async def _show_paywall(callback: CallbackQuery, screens: Screens) -> None:
    """Render the §3 subscription-required screen with a pay/renew button.

    The user-facing copy comes from ``bot_screens`` (NO-FALLBACKS); the backend's
    403 ``detail`` is an internal API message and is never shown to the user.
    """
    await edit_screen(
        callback,
        screens.error("subscription_required"),
        common.paywall_keyboard(screens),
    )


async def _find_course(backend: BackendClient, course_id: str) -> Course | None:
    """Look up a course by id from the public catalog."""
    courses = await backend.list_courses()
    return next((course for course in courses if course.id == course_id), None)


def _course_card_text(course: Course | None, course_id: str) -> str:
    """Render the course-card body from catalog data."""
    if course is None:
        return course_id
    if course.description:
        return f"{course.title}\n\n{course.description}"
    return course.title


def _exercise_card_text(exercise: Exercise) -> str:
    """Render the exercise-card body from backend data (title + description).

    No decorative copy is hardcoded here (NO-FALLBACKS): only the exercise's own
    backend-served title and description are shown.
    """
    if exercise.description:
        return f"{exercise.title}\n\n{exercise.description}"
    return exercise.title


def _format_subscription(status: SubscriptionStatus, screens: Screens) -> str:
    """Render a subscription status into a user-facing message."""
    if status.all_free_mode:
        return screens.subscription("free_mode")
    if status.has_subscription and status.is_valid:
        expires_at = status.expires_at[:10] if status.expires_at else ""
        key = "active" if status.auto_renew else "cancelled"
        return screens.subscription(key).format(expires_at=expires_at)
    if status.has_subscription and not status.is_valid:
        # A subscription that exists but has lapsed: show the §3 «доступ
        # приостановлен» copy rather than the «нет подписки» message.
        return screens.error("expired")
    return screens.subscription("none")


def _can_cancel(status: SubscriptionStatus) -> bool:
    """Return whether the user has an active, still-renewing subscription."""
    return status.has_subscription and status.is_valid and status.auto_renew


def _id_after_prefix(data: str | None) -> str | None:
    """Return the single id following the first colon, or None."""
    if data is None or ":" not in data:
        return None
    return data.split(":", 1)[1] or None

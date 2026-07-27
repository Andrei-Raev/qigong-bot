"""Inline keyboard builders for the bot screens.

Button labels are NEVER hardcoded here — they come from the backend
``bot_screens`` block and are passed in via a :class:`Screens` accessor.
"""

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from qigong_tgbot.backend.client import Course, Document, Exercise
from qigong_tgbot.backend.screens import Screens

# Callback data identifiers
CB_SHOW_BENEFITS = "show_benefits"
CB_SHOW_PAYMENT = "show_payment"
CB_BACK_WELCOME = "back:welcome"
CB_PAY = "pay"
CB_ACCEPT_DOCS = "docs:accept"
CB_MENU_PRACTICES = "menu:practices"
CB_MENU_SUBSCRIPTION = "menu:subscription"
CB_MENU_HELP = "menu:help"
CB_MENU_DOCUMENTS = "menu:documents"
CB_BACK_MENU = "back:menu"

# Practices navigation. Course/exercise callbacks carry a SINGLE uuid so the
# data stays under Telegram's 64-byte callback_data limit; the backend resolves
# an exercise's parent course itself.
CB_COURSE_PREFIX = "course:"
CB_EXERCISE_PREFIX = "ex:"
CB_WATCH_PREFIX = "watch:"
CB_BACK_PRACTICES = "back:practices"
CB_BACK_COURSE_PREFIX = "backcourse:"

# Subscription actions.
CB_SUB_CANCEL = "sub:cancel"

# Notification deep-link (open a practice course).
CB_OPEN_PRACTICE_PREFIX = "open:"


def course_callback(course_id: str) -> str:
    """Callback data that opens a course card."""
    return f"{CB_COURSE_PREFIX}{course_id}"


def exercise_callback(exercise_id: str) -> str:
    """Callback data that opens an exercise card (single id, course derived)."""
    return f"{CB_EXERCISE_PREFIX}{exercise_id}"


def watch_callback(exercise_id: str) -> str:
    """Callback data that plays an exercise video (single id, course derived)."""
    return f"{CB_WATCH_PREFIX}{exercise_id}"


def back_to_course_callback(course_id: str) -> str:
    """Callback data that returns from an exercise card to its course."""
    return f"{CB_BACK_COURSE_PREFIX}{course_id}"


def welcome_keyboard(screens: Screens) -> InlineKeyboardMarkup:
    """Keyboard for the welcome screen (screen 1)."""
    builder = InlineKeyboardBuilder()
    builder.button(text=screens.button("benefits"), callback_data=CB_SHOW_BENEFITS)
    builder.button(text=screens.button("start"), callback_data=CB_SHOW_PAYMENT)
    builder.adjust(1)
    return builder.as_markup()


def benefits_keyboard(screens: Screens) -> InlineKeyboardMarkup:
    """Keyboard for the benefits screen (screen 2)."""
    builder = InlineKeyboardBuilder()
    builder.button(text=screens.button("start"), callback_data=CB_SHOW_PAYMENT)
    builder.adjust(1)
    return builder.as_markup()


def payment_keyboard(screens: Screens) -> InlineKeyboardMarkup:
    """Keyboard for the payment screen (screen 3)."""
    builder = InlineKeyboardBuilder()
    builder.button(text=screens.button("pay"), callback_data=CB_PAY)
    builder.button(text=screens.button("back"), callback_data=CB_BACK_WELCOME)
    builder.adjust(1)
    return builder.as_markup()


def consent_keyboard(screens: Screens, documents: list[Document]) -> InlineKeyboardMarkup:
    """Consent screen: a link per document + an «Принимаю» button."""
    builder = InlineKeyboardBuilder()
    for document in documents:
        builder.button(text=document.title, url=document.url)
    builder.button(text=screens.button("accept"), callback_data=CB_ACCEPT_DOCS)
    builder.adjust(1)
    return builder.as_markup()


def main_menu_keyboard(screens: Screens) -> InlineKeyboardMarkup:
    """Subscriber main menu keyboard."""
    builder = InlineKeyboardBuilder()
    builder.button(text=screens.button("practices"), callback_data=CB_MENU_PRACTICES)
    builder.button(text=screens.button("subscription"), callback_data=CB_MENU_SUBSCRIPTION)
    builder.button(text=screens.button("help"), callback_data=CB_MENU_HELP)
    builder.button(text=screens.button("documents"), callback_data=CB_MENU_DOCUMENTS)
    builder.adjust(1)
    return builder.as_markup()


def courses_keyboard(screens: Screens, courses: list[Course]) -> InlineKeyboardMarkup:
    """Practice catalog: one button per course (grouped by tag) + back to menu."""
    builder = InlineKeyboardBuilder()
    for course in _sort_courses_by_tag(courses):
        label = f"{course.tag.label} · {course.title}" if course.tag else course.title
        builder.button(text=label, callback_data=course_callback(course.id))
    builder.button(text=screens.button("back"), callback_data=CB_BACK_MENU)
    builder.adjust(1)
    return builder.as_markup()


def course_card_keyboard(
    screens: Screens,
    exercises: list[Exercise],
) -> InlineKeyboardMarkup:
    """Course card: one button per exercise + back to the catalog."""
    builder = InlineKeyboardBuilder()
    for exercise in exercises:
        builder.button(
            text=exercise.title,
            callback_data=exercise_callback(exercise.id),
        )
    builder.button(text=screens.button("back_to_list"), callback_data=CB_BACK_PRACTICES)
    builder.adjust(1)
    return builder.as_markup()


def exercise_card_keyboard(
    screens: Screens,
    course_id: str,
    exercise_id: str,
) -> InlineKeyboardMarkup:
    """Exercise card: ▶ watch + back to the course's exercise list."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text=screens.button("watch"),
        callback_data=watch_callback(exercise_id),
    )
    builder.button(
        text=screens.button("back_to_list"),
        callback_data=back_to_course_callback(course_id),
    )
    builder.adjust(1)
    return builder.as_markup()


def paywall_keyboard(screens: Screens) -> InlineKeyboardMarkup:
    """403 paywall: a pay/renew button + back to the catalog."""
    builder = InlineKeyboardBuilder()
    builder.button(text=screens.button("renew"), callback_data=CB_SHOW_PAYMENT)
    builder.button(text=screens.button("back_to_list"), callback_data=CB_BACK_PRACTICES)
    builder.adjust(1)
    return builder.as_markup()


def subscription_keyboard(screens: Screens, *, can_cancel: bool) -> InlineKeyboardMarkup:
    """Subscription card: «Отменить подписку» when cancellable + back to menu."""
    builder = InlineKeyboardBuilder()
    if can_cancel:
        builder.button(text=screens.button("cancel_sub"), callback_data=CB_SUB_CANCEL)
    builder.button(text=screens.button("back"), callback_data=CB_BACK_MENU)
    builder.adjust(1)
    return builder.as_markup()


def help_keyboard(screens: Screens) -> InlineKeyboardMarkup:
    """Help screen: a single back-to-menu button."""
    builder = InlineKeyboardBuilder()
    builder.button(text=screens.button("back"), callback_data=CB_BACK_MENU)
    builder.adjust(1)
    return builder.as_markup()


def documents_keyboard(screens: Screens, documents: list[Document]) -> InlineKeyboardMarkup:
    """Documents screen reached from the menu: doc links + back to menu."""
    builder = InlineKeyboardBuilder()
    for document in documents:
        builder.button(text=document.title, url=document.url)
    builder.button(text=screens.button("back"), callback_data=CB_BACK_MENU)
    builder.adjust(1)
    return builder.as_markup()


def open_practice_keyboard(screens: Screens, course_id: str) -> InlineKeyboardMarkup:
    """Notification deep-link: «Открыть практику» opens the course."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text=screens.button("open_practice"),
        callback_data=f"{CB_OPEN_PRACTICE_PREFIX}{course_id}",
    )
    builder.adjust(1)
    return builder.as_markup()


def _sort_courses_by_tag(courses: list[Course]) -> list[Course]:
    """Order courses by tag ``order_index`` (untagged last), then by title."""
    return sorted(
        courses,
        key=lambda course: (
            course.tag.order_index if course.tag else 1_000_000,
            course.tag.label if course.tag else "",
            course.title,
        ),
    )

"""Tests for the practices catalog, exercise cards, and gated video delivery.

Covers (CONTRACT §6): catalog grouping by tag, course card -> exercise list,
exercise card, the ▶ watch file_id fast path AND the download+cache branch, and
the 403 -> paywall path.
"""

from __future__ import annotations

from qigong_tgbot.bot.handlers import menu
from qigong_tgbot.bot.keyboards import common
from tests.fake_telegram import FakeCallback, FakeMessage
from tests.fakes import FakeBackend, make_screens

ACCESS = "jwt-token"

# Telegram rejects callback_data over 64 bytes with BUTTON_DATA_INVALID. A raw
# UUID is 36 chars, so a worst-case single-id callback must still fit.
_UUID = "11111111-1111-1111-1111-111111111111"
_TELEGRAM_CALLBACK_LIMIT = 64


def test_practice_callbacks_fit_telegram_limit() -> None:
    callbacks = [
        common.course_callback(_UUID),
        common.exercise_callback(_UUID),
        common.watch_callback(_UUID),
        common.back_to_course_callback(_UUID),
        f"{common.CB_OPEN_PRACTICE_PREFIX}{_UUID}",
    ]
    for data in callbacks:
        assert len(data.encode("utf-8")) <= _TELEGRAM_CALLBACK_LIMIT, data


def _labels(markup: object) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row]  # type: ignore[attr-defined]


def _callbacks(markup: object) -> list[str | None]:
    return [button.callback_data for row in markup.inline_keyboard for button in row]  # type: ignore[attr-defined]


async def test_practices_lists_courses_grouped_by_tag() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.CB_MENU_PRACTICES)

    await menu.menu_practices(callback, backend, make_screens())  # type: ignore[arg-type]

    markup = callback.fake_message.edits[-1].reply_markup
    callbacks = _callbacks(markup)
    # Morning (order 0) comes before evening (order 1); back-to-menu button last.
    assert callbacks == [
        common.course_callback("course-morning"),
        common.course_callback("course-evening"),
        common.CB_BACK_MENU,
    ]
    labels = _labels(markup)
    assert labels[0].startswith("Утро")
    assert labels[1].startswith("Вечер")


async def test_open_course_shows_exercise_list() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.course_callback("course-morning"))

    await menu.open_course(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    markup = callback.fake_message.edits[-1].reply_markup
    callbacks = _callbacks(markup)
    assert callbacks == [
        common.exercise_callback("ex-1"),
        common.exercise_callback("ex-2"),
        common.CB_BACK_PRACTICES,
    ]
    # Course-card body comes from backend catalog data.
    assert "Утренний комплекс" in callback.fake_message.edits[-1].text


async def test_open_exercise_shows_watch_and_back_buttons() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.exercise_callback("ex-1"))

    await menu.open_exercise(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    markup = callback.fake_message.edits[-1].reply_markup
    assert _callbacks(markup) == [
        common.watch_callback("ex-1"),
        common.back_to_course_callback("course-morning"),
    ]


async def test_watch_uses_cached_file_id_fast_path() -> None:
    backend = FakeBackend()
    callback = FakeCallback.build(data=common.watch_callback("ex-1"))

    await menu.watch_exercise(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    # ex-1 carries a cached file_id -> sent by file_id, no presign/download/cache.
    assert callback.fake_message.videos[0].media == "cached-ex-1"
    assert backend.exercise_url_calls == []
    assert backend.downloaded_urls == []
    assert backend.set_exercise_file_id_calls == []


async def test_watch_downloads_when_no_file_id() -> None:
    backend = FakeBackend()
    message = FakeMessage.build(video_file_id="fresh-ex-2-id")
    callback = FakeCallback.build(
        data=common.watch_callback("ex-2"),
        message=message,
    )

    await menu.watch_exercise(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    # ex-2 has no cached file_id -> presign + download + send + cache new id.
    assert backend.exercise_url_calls == ["ex-2"]
    assert backend.downloaded_urls == ["https://s3.example/exercise.mp4"]
    assert len(message.videos) == 1
    assert backend.set_exercise_file_id_calls == [("ex-2", "fresh-ex-2-id")]


async def test_forbidden_exercises_show_paywall() -> None:
    backend = FakeBackend(exercises_forbidden="Доступ по подписке. Оформи оплату.")
    callback = FakeCallback.build(data=common.course_callback("course-morning"))

    await menu.open_course(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    edit = callback.fake_message.edits[-1]
    assert edit.text == "Доступ по подписке. Оформи оплату."
    # The paywall offers a pay/renew button and a back-to-list button.
    assert _callbacks(edit.reply_markup) == [
        common.CB_SHOW_PAYMENT,
        common.CB_BACK_PRACTICES,
    ]


async def test_open_practice_from_notification_opens_course_card() -> None:
    # The «Открыть практику» deep-link from a new_practice notification opens
    # the course card (a fresh message, not an edit) with its exercise list.
    backend = FakeBackend()
    callback = FakeCallback.build(
        data=f"{common.CB_OPEN_PRACTICE_PREFIX}course-morning",
    )

    await menu.open_practice_from_notification(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    assert callback.answers == [{"text": None, "show_alert": False}]
    sent = callback.fake_message.sent[-1]
    assert "Утренний комплекс" in sent.text
    assert _callbacks(sent.reply_markup) == [
        common.exercise_callback("ex-1"),
        common.exercise_callback("ex-2"),
        common.CB_BACK_PRACTICES,
    ]


async def test_open_practice_from_notification_shows_paywall_on_403() -> None:
    # If the user lost access, the deep-link surfaces the paywall (an edit on
    # the notification message) instead of the course card.
    backend = FakeBackend(exercises_forbidden="Доступ по подписке. Оформи оплату.")
    callback = FakeCallback.build(
        data=f"{common.CB_OPEN_PRACTICE_PREFIX}course-morning",
    )

    await menu.open_practice_from_notification(callback, backend, ACCESS, make_screens())  # type: ignore[arg-type]

    edit = callback.fake_message.edits[-1]
    assert edit.text == "Доступ по подписке. Оформи оплату."
    assert _callbacks(edit.reply_markup) == [
        common.CB_SHOW_PAYMENT,
        common.CB_BACK_PRACTICES,
    ]

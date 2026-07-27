"""Fake backend client and helpers for the bot test suite.

A fake is the ONLY allowed non-source material. It records calls and returns
canned, contract-shaped data so handlers/services can be exercised without a
live backend or aiogram network I/O.
"""

# ruff: noqa: RUF001

from __future__ import annotations

from typing import Any

from qigong_tgbot.backend.client import (
    Course,
    CourseTag,
    Document,
    Exercise,
    Intro,
    MediaUrl,
    PendingNotification,
    PresignedUpload,
    SubscriberList,
    SubscriptionStatus,
    UserProfile,
)
from qigong_tgbot.backend.errors import PaymentUnavailableError, SubscriptionRequiredError
from qigong_tgbot.backend.screens import Screens

# A representative bot_screens payload, shaped exactly per CONTRACT §3.
SCREENS_PAYLOAD: dict[str, Any] = {
    "welcome": {"text": "Привет. Добро пожаловать."},
    "benefits": {"text": "Регулярные практики цигун дают энергию."},
    "payment": {"text": "Полный доступ. 450 ₽ в месяц."},
    "after_payment": {"text": "Отлично, ты внутри."},
    "menu_title": "Выбери раздел:",
    "help": {"text": "FAQ + контакт: dianafom1213@gmail.com"},
    "documents_intro": {"text": "Ознакомься с документами и нажми Принимаю."},
    "subscription": {
        "active": "Твоя подписка активна. Действует до {expires_at}.",
        "cancelled": "Подписка отменена. Доступ сохраняется до {expires_at}.",
        "none": "У тебя пока нет активной подписки.",
        "free_mode": "Сейчас все практики доступны бесплатно.",
    },
    "errors": {
        "subscription_required": "Доступ по подписке. Оформи оплату.",
        "expired": "Доступ приостановлен.",
    },
    "notifications": {
        "expiry_3d": "Подписка истекает {expires_at}. Продли, чтобы не потерять доступ.",
    },
    "buttons": {
        "benefits": "Что я получу от практик?",
        "start": "Начать — 450 ₽/месяц",
        "pay": "Оплатить",
        "back": "← Назад",
        "back_to_list": "← К списку практик",
        "watch": "▶ Смотреть практику",
        "practices": "📚 Практики",
        "subscription": "💳 Моя подписка",
        "help": "❓ Помощь",
        "documents": "📄 Документы",
        "accept": "Принимаю",
        "cancel_sub": "Отменить подписку",
        "renew": "Продлить подписку",
        "open_practice": "Открыть практику",
    },
}


def make_screens() -> Screens:
    """Return a Screens accessor over the canned payload."""
    return Screens(payload=SCREENS_PAYLOAD)


DOCUMENTS: list[Document] = [
    Document(key="offer", title="Публичная оферта", url="https://s3.example/offer.pdf"),
    Document(
        key="privacy",
        title="Политика конфиденциальности",
        url="https://s3.example/privacy.pdf",
    ),
    Document(
        key="consent",
        title="Согласие на обработку персональных данных",
        url="https://s3.example/consent.pdf",
    ),
]


MORNING_TAG = CourseTag(id="morning", label="Утро", order_index=0)
EVENING_TAG = CourseTag(id="evening", label="Вечер", order_index=1)

COURSES: list[Course] = [
    Course(
        id="course-evening",
        title="Вечерний комплекс",
        description="Мягкие практики перед сном.",
        is_free=False,
        tag=EVENING_TAG,
    ),
    Course(
        id="course-morning",
        title="Утренний комплекс",
        description="Бодрящие практики на утро.",
        is_free=False,
        tag=MORNING_TAG,
    ),
]

EXERCISES: dict[str, list[Exercise]] = {
    "course-morning": [
        Exercise(
            id="ex-1",
            course_id="course-morning",
            title="Разминка",
            description="Базовая разминка.",
            duration_sec=600,
            telegram_file_id="cached-ex-1",
        ),
        Exercise(
            id="ex-2",
            course_id="course-morning",
            title="Дыхание",
            description="Дыхательная практика.",
            duration_sec=None,
            telegram_file_id=None,
        ),
    ],
    "course-evening": [],
}


class FakeBackend:
    """In-memory stand-in for :class:`BackendClient`.

    Only the methods a given test exercises need to be configured; everything
    records its calls for assertions.
    """

    def __init__(
        self,
        *,
        intro: Intro | None = None,
        download_bytes: bytes = b"video-bytes",
        documents: list[Document] | None = None,
        screens_payload: dict[str, Any] | None = None,
        subscription: SubscriptionStatus | None = None,
        cancelled_subscription: SubscriptionStatus | None = None,
        payment_detail: str | None = None,
        courses: list[Course] | None = None,
        exercises: dict[str, list[Exercise]] | None = None,
        exercises_forbidden: str | None = None,
        video_url: str = "https://s3.example/exercise.mp4",
        pending_notifications: list[PendingNotification] | None = None,
        subscribers: SubscriberList | None = None,
        created_exercise_id: str = "new-exercise-id",
        presigned: PresignedUpload | None = None,
        broadcast_queued: int = 0,
        consent_accepted: bool = False,
    ) -> None:
        self._intro = intro or Intro(
            telegram_file_id=None,
            video_url=None,
            video_url_expires_in=None,
        )
        self._download_bytes = download_bytes
        self._documents = documents if documents is not None else list(DOCUMENTS)
        self._screens_payload = screens_payload or SCREENS_PAYLOAD
        self._subscription = subscription
        self._cancelled_subscription = cancelled_subscription
        self._payment_detail = payment_detail
        self._courses = courses if courses is not None else list(COURSES)
        self._exercises = exercises if exercises is not None else dict(EXERCISES)
        self._exercises_forbidden = exercises_forbidden
        self._video_url = video_url
        self._pending = list(pending_notifications or [])
        self._subscribers = subscribers
        self._created_exercise_id = created_exercise_id
        self._presigned = presigned or PresignedUpload(
            url="https://s3.example/upload",
            object_key="exercises/new-exercise-id/video.mp4",
        )
        self._broadcast_queued = broadcast_queued
        self._consent_accepted = consent_accepted
        self._exercise_index = {
            exercise.id: exercise
            for exercises in (self._exercises).values()
            for exercise in exercises
        }

        # Call records.
        self.set_intro_file_id_calls: list[str] = []
        self.downloaded_urls: list[str] = []
        self.get_documents_calls = 0
        self.create_payment_calls = 0
        self.get_intro_calls = 0
        self.get_profile_calls = 0
        self.accept_consent_calls = 0
        self.set_exercise_file_id_calls: list[tuple[str, str]] = []
        self.exercise_url_calls: list[str] = []
        self.cancel_calls = 0
        self.acked_ids: list[list[str]] = []
        self.grant_calls: list[tuple[str, str]] = []
        self.revoke_calls: list[str] = []
        self.broadcast_calls: list[str] = []
        self.created_exercises: list[dict[str, str]] = []
        self.uploaded: list[bytes] = []
        self.patched_videos: list[tuple[str, str]] = []

    async def get_screens(self) -> dict[str, Any]:
        return self._screens_payload

    async def get_intro(self) -> Intro:
        self.get_intro_calls += 1
        return self._intro

    async def set_intro_file_id(self, *, file_id: str) -> None:
        self.set_intro_file_id_calls.append(file_id)

    async def download(self, url: str) -> bytes:
        self.downloaded_urls.append(url)
        return self._download_bytes

    async def get_documents(self) -> list[Document]:
        self.get_documents_calls += 1
        return self._documents

    async def get_subscription(self, *, access_token: str) -> SubscriptionStatus:  # noqa: ARG002
        assert self._subscription is not None
        return self._subscription

    async def get_profile(self, *, access_token: str) -> UserProfile:  # noqa: ARG002
        self.get_profile_calls += 1
        return UserProfile(consent_accepted=self._consent_accepted)

    async def accept_consent(self, *, access_token: str) -> None:  # noqa: ARG002
        self.accept_consent_calls += 1
        self._consent_accepted = True

    async def cancel_subscription(self, *, access_token: str) -> SubscriptionStatus:  # noqa: ARG002
        self.cancel_calls += 1
        assert self._cancelled_subscription is not None
        self._subscription = self._cancelled_subscription
        return self._cancelled_subscription

    async def create_payment(self, *, access_token: str) -> None:  # noqa: ARG002
        self.create_payment_calls += 1
        if self._payment_detail is not None:
            raise PaymentUnavailableError(self._payment_detail)

    async def list_courses(self) -> list[Course]:
        return self._courses

    async def list_exercises(
        self,
        *,
        access_token: str,  # noqa: ARG002
        course_id: str,
    ) -> list[Exercise]:
        if self._exercises_forbidden is not None:
            raise SubscriptionRequiredError(self._exercises_forbidden)
        return self._exercises.get(course_id, [])

    async def get_exercise(self, *, access_token: str, exercise_id: str) -> Exercise:  # noqa: ARG002
        if self._exercises_forbidden is not None:
            raise SubscriptionRequiredError(self._exercises_forbidden)
        return self._exercise_index[exercise_id]

    async def get_exercise_video_url(
        self,
        *,
        access_token: str,  # noqa: ARG002
        exercise_id: str,
    ) -> MediaUrl:
        self.exercise_url_calls.append(exercise_id)
        return MediaUrl(url=self._video_url, expires_in=3600)

    async def set_exercise_file_id(self, *, exercise_id: str, file_id: str) -> None:
        self.set_exercise_file_id_calls.append((exercise_id, file_id))

    async def notifications_pending(self, *, limit: int = 100) -> list[PendingNotification]:  # noqa: ARG002
        return self._pending

    async def notifications_ack(self, *, ids: list[str]) -> None:
        self.acked_ids.append(ids)

    async def subscribers(self, *, active: bool = True) -> SubscriberList:  # noqa: ARG002
        assert self._subscribers is not None
        return self._subscribers

    async def grant(self, *, user_id: str, plan_type: str = "bot_monthly") -> None:
        self.grant_calls.append((user_id, plan_type))

    async def revoke(self, *, subscription_id: str) -> None:
        self.revoke_calls.append(subscription_id)

    async def broadcast(self, *, text: str) -> int:
        self.broadcast_calls.append(text)
        return self._broadcast_queued

    async def create_exercise(
        self,
        *,
        course_id: str,
        title: str,
        description: str,
        repetitions: str = "",
    ) -> str:
        self.created_exercises.append(
            {
                "course_id": course_id,
                "title": title,
                "description": description,
                "repetitions": repetitions,
            },
        )
        return self._created_exercise_id

    async def presign_upload(
        self,
        *,
        resource_type: str,
        resource_id: str,
        content_type: str,
    ) -> PresignedUpload:
        del resource_type, resource_id, content_type  # fake ignores upload params
        return self._presigned

    async def upload_bytes(self, *, url: str, data: bytes, content_type: str) -> None:  # noqa: ARG002
        self.uploaded.append(data)

    async def patch_exercise_video(self, *, exercise_id: str, video_object_key: str) -> None:
        self.patched_videos.append((exercise_id, video_object_key))


class FakeVideoSink:
    """Records intro-video sends for the intro-service tests."""

    def __init__(self, *, file_id_for_bytes: str | None = "cached-file-id") -> None:
        self._file_id_for_bytes = file_id_for_bytes
        self.sent_file_ids: list[str] = []
        self.sent_bytes: list[bytes] = []

    async def send_video_file_id(self, file_id: str) -> None:
        self.sent_file_ids.append(file_id)

    async def send_video_bytes(self, data: bytes, *, filename: str) -> str | None:  # noqa: ARG002
        self.sent_bytes.append(data)
        return self._file_id_for_bytes

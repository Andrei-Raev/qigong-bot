"""Async HTTP client for the qigong_back backend (the source of truth)."""

from dataclasses import dataclass
from typing import Any

import httpx

from qigong_tgbot.backend.errors import (
    BackendError,
    PaymentUnavailableError,
    SubscriptionRequiredError,
    UnauthorizedError,
)

_HTTP_UNAUTHORIZED = 401
_HTTP_FORBIDDEN = 403
_HTTP_SERVICE_UNAVAILABLE = 503


@dataclass(frozen=True, slots=True)
class TelegramAuth:
    """Result of authenticating a Telegram user against the backend."""

    user_id: str
    access_token: str


@dataclass(frozen=True, slots=True)
class SubscriptionStatus:
    """Current subscription state for a user."""

    has_subscription: bool
    is_valid: bool
    plan_type: str | None
    expires_at: str | None
    auto_renew: bool
    all_free_mode: bool


@dataclass(frozen=True, slots=True)
class Document:
    """A legal document link served from the backend."""

    key: str
    title: str
    url: str


@dataclass(frozen=True, slots=True)
class Intro:
    """Intro-video delivery descriptor from the backend.

    At most one of ``telegram_file_id`` / ``video_url`` is used; both ``None``
    means no intro is configured yet (callers must log this, not silently
    substitute a placeholder).
    """

    telegram_file_id: str | None
    video_url: str | None
    video_url_expires_in: int | None

    @property
    def is_configured(self) -> bool:
        """Return whether an intro video is available in any form."""
        return self.telegram_file_id is not None or self.video_url is not None


@dataclass(frozen=True, slots=True)
class CourseTag:
    """Tag attached to a course (e.g. «Утро» / «Вечер»)."""

    id: str
    label: str
    order_index: int


@dataclass(frozen=True, slots=True)
class Course:
    """A practice course in the catalog."""

    id: str
    title: str
    description: str | None
    is_free: bool
    tag: CourseTag | None


@dataclass(frozen=True, slots=True)
class Exercise:
    """A single gated practice video inside a course."""

    id: str
    course_id: str
    title: str
    description: str | None
    duration_sec: int | None
    telegram_file_id: str | None


@dataclass(frozen=True, slots=True)
class UserProfile:
    """Minimal user profile the bot branches on (onboarding gating)."""

    consent_accepted: bool


@dataclass(frozen=True, slots=True)
class MediaUrl:
    """A presigned media URL with its remaining lifetime in seconds."""

    url: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class Subscriber:
    """An active subscriber row from the admin subscriber listing."""

    user_id: str
    telegram_id: int | None
    username: str | None
    first_name: str | None
    plan_type: str
    expires_at: str


@dataclass(frozen=True, slots=True)
class SubscriberList:
    """Result of the admin subscriber listing."""

    count: int
    items: tuple[Subscriber, ...]


@dataclass(frozen=True, slots=True)
class PendingNotification:
    """A queued outbox notification to deliver via Telegram."""

    id: str
    telegram_id: int
    type: str
    payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class PresignedUpload:
    """A presigned PUT upload target for a media object."""

    url: str
    object_key: str


class BackendClient:
    """Thin async wrapper over the qigong_back REST API."""

    def __init__(
        self,
        *,
        base_url: str,
        bot_key: str,
        admin_key: str = "",
        timeout: float = 15.0,
    ) -> None:
        """Create the client for a backend base URL, bot key and admin key."""
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)
        self._bot_key = bot_key
        self._admin_key = admin_key

    async def aclose(self) -> None:
        """Close the underlying HTTP connection pool."""
        await self._client.aclose()

    # --- Identity & subscription -------------------------------------------------

    async def authenticate_telegram(
        self,
        *,
        telegram_id: int,
        username: str | None,
        first_name: str | None,
    ) -> TelegramAuth:
        """Register or restore a Telegram user and return an access token."""
        response = await self._client.post(
            "/api/v1/auth/telegram",
            headers=self._bot_headers(),
            json={
                "telegram_id": telegram_id,
                "username": username,
                "first_name": first_name,
            },
        )
        _raise_for_status(response)
        data = response.json()
        return TelegramAuth(user_id=str(data["user_id"]), access_token=str(data["access_token"]))

    async def get_subscription(self, *, access_token: str) -> SubscriptionStatus:
        """Return the authenticated user's subscription status."""
        response = await self._client.get(
            "/api/v1/users/me/subscription",
            headers=_bearer(access_token),
        )
        _raise_for_status(response)
        return _parse_subscription(response.json())

    async def get_profile(self, *, access_token: str) -> UserProfile:
        """Return the user's profile (used to skip onboarding once consented)."""
        response = await self._client.get(
            "/api/v1/users/me",
            headers=_bearer(access_token),
        )
        _raise_for_status(response)
        data = response.json()
        return UserProfile(consent_accepted=data.get("consent_accepted_at") is not None)

    async def accept_consent(self, *, access_token: str) -> None:
        """Record the user's legal consent on the backend (idempotent)."""
        response = await self._client.post(
            "/api/v1/users/me/consent",
            headers=_bearer(access_token),
        )
        _raise_for_status(response)

    async def cancel_subscription(self, *, access_token: str) -> SubscriptionStatus:
        """Cancel auto-renew; access stays until ``expires_at``.

        Returns the updated subscription status. A 404 (no active
        subscription) surfaces as a generic :class:`BackendError`.
        """
        response = await self._client.delete(
            "/api/v1/users/me/subscription",
            headers=_bearer(access_token),
        )
        _raise_for_status(response)
        return _parse_subscription(response.json())

    async def create_payment(self, *, access_token: str) -> None:
        """Start a subscription payment.

        Raises:
            PaymentUnavailableError: payments are not implemented yet (HTTP 503).
            BackendError: any other non-success response.
        """
        response = await self._client.post(
            "/api/v1/payments/create",
            headers=_bearer(access_token),
        )
        if response.status_code == _HTTP_SERVICE_UNAVAILABLE:
            raise PaymentUnavailableError(_detail(response))
        _raise_for_status(response)

    # --- Content blocks, documents, intro ----------------------------------------

    async def get_screens(self) -> dict[str, Any]:
        """Return the ``bot_screens`` content-block payload (public)."""
        response = await self._client.get("/api/v1/content-blocks/bot_screens")
        _raise_for_status(response)
        data = response.json()
        payload = data.get("payload") if isinstance(data, dict) else None
        if not isinstance(payload, dict):
            message = "bot_screens content block has no payload"
            raise BackendError(message)
        return payload

    async def get_documents(self) -> list[Document]:
        """Return the legal documents (offer/privacy/consent), public."""
        response = await self._client.get("/api/v1/documents")
        _raise_for_status(response)
        return [
            Document(key=str(item["key"]), title=str(item["title"]), url=str(item["url"]))
            for item in response.json()
        ]

    async def get_intro(self) -> Intro:
        """Return the intro-video descriptor (X-Bot-Key)."""
        response = await self._client.get("/api/v1/bot/intro", headers=self._bot_headers())
        _raise_for_status(response)
        data = response.json()
        return Intro(
            telegram_file_id=data.get("telegram_file_id"),
            video_url=data.get("video_url"),
            video_url_expires_in=data.get("video_url_expires_in"),
        )

    async def set_intro_file_id(self, *, file_id: str) -> None:
        """Cache the Telegram file_id for the intro video (X-Bot-Key)."""
        response = await self._client.post(
            "/api/v1/bot/intro/file-id",
            headers=self._bot_headers(),
            json={"telegram_file_id": file_id},
        )
        _raise_for_status(response)

    async def download(self, url: str) -> bytes:
        """Download raw bytes from a presigned URL (absolute, no base_url)."""
        response = await self._client.get(url)
        _raise_for_status(response)
        return response.content

    # --- Catalog & video delivery ------------------------------------------------

    async def list_courses(self) -> list[Course]:
        """Return the public practice catalog."""
        response = await self._client.get("/api/v1/courses")
        _raise_for_status(response)
        return [_parse_course(item) for item in response.json()]

    async def list_exercises(self, *, access_token: str, course_id: str) -> list[Exercise]:
        """Return the gated exercises for a course.

        Raises:
            SubscriptionRequiredError: the user has no access (HTTP 403).
            BackendError: any other non-success response.
        """
        response = await self._client.get(
            f"/api/v1/courses/{course_id}/exercises",
            headers=_bearer(access_token),
        )
        if response.status_code == _HTTP_FORBIDDEN:
            raise SubscriptionRequiredError(_detail(response))
        _raise_for_status(response)
        return [_parse_exercise(item) for item in response.json()]

    async def get_exercise(self, *, access_token: str, exercise_id: str) -> Exercise:
        """Return a single gated exercise by id (carries its own course_id).

        The backend resolves the parent course itself, so the bot needs only the
        exercise id — keeping Telegram ``callback_data`` within its 64-byte limit.

        Raises:
            SubscriptionRequiredError: the user has no access (HTTP 403).
            BackendError: any other non-success response.
        """
        response = await self._client.get(
            f"/api/v1/exercises/{exercise_id}",
            headers=_bearer(access_token),
        )
        if response.status_code == _HTTP_FORBIDDEN:
            raise SubscriptionRequiredError(_detail(response))
        _raise_for_status(response)
        return _parse_exercise(response.json())

    async def get_exercise_video_url(self, *, access_token: str, exercise_id: str) -> MediaUrl:
        """Return a presigned URL for an exercise video (gated, Bearer).

        ``parent_id`` is omitted — the backend derives the course from the
        exercise.
        """
        response = await self._client.get(
            f"/api/v1/media/exercise_video/{exercise_id}",
            headers=_bearer(access_token),
        )
        if response.status_code == _HTTP_FORBIDDEN:
            raise SubscriptionRequiredError(_detail(response))
        _raise_for_status(response)
        data = response.json()
        return MediaUrl(url=str(data["url"]), expires_in=int(data["expires_in"]))

    async def set_exercise_file_id(self, *, exercise_id: str, file_id: str) -> None:
        """Cache the Telegram file_id for an exercise video (X-Bot-Key)."""
        response = await self._client.post(
            f"/api/v1/bot/exercises/{exercise_id}/file-id",
            headers=self._bot_headers(),
            json={"telegram_file_id": file_id},
        )
        _raise_for_status(response)

    # --- Notifications outbox ----------------------------------------------------

    async def notifications_pending(self, *, limit: int = 100) -> list[PendingNotification]:
        """Return pending outbox notifications to deliver (X-Bot-Key)."""
        response = await self._client.get(
            "/api/v1/bot/notifications/pending",
            headers=self._bot_headers(),
            params={"limit": limit},
        )
        _raise_for_status(response)
        return [
            PendingNotification(
                id=str(item["id"]),
                telegram_id=int(item["telegram_id"]),
                type=str(item["type"]),
                payload=dict(item.get("payload") or {}),
            )
            for item in response.json()
        ]

    async def notifications_ack(self, *, ids: list[str]) -> None:
        """Mark the given notifications as sent (X-Bot-Key)."""
        response = await self._client.post(
            "/api/v1/bot/notifications/ack",
            headers=self._bot_headers(),
            json={"ids": ids},
        )
        _raise_for_status(response)

    # --- Admin (X-Admin-Key) -----------------------------------------------------

    async def subscribers(self, *, active: bool = True) -> SubscriberList:
        """Return the admin subscriber listing (X-Admin-Key)."""
        response = await self._client.get(
            "/api/v1/admin/subscribers",
            headers=self._admin_headers(),
            params={"active": active},
        )
        _raise_for_status(response)
        data = response.json()
        return SubscriberList(
            count=int(data["count"]),
            items=tuple(_parse_subscriber(item) for item in data.get("items", [])),
        )

    async def grant(self, *, user_id: str, plan_type: str = "bot_monthly") -> None:
        """Grant a subscription to a user (X-Admin-Key)."""
        response = await self._client.post(
            "/api/v1/admin/subscriptions/grant",
            headers=self._admin_headers(),
            json={"user_id": user_id, "plan_type": plan_type},
        )
        _raise_for_status(response)

    async def revoke(self, *, subscription_id: str) -> None:
        """Revoke a subscription by id (X-Admin-Key)."""
        response = await self._client.delete(
            f"/api/v1/admin/subscriptions/{subscription_id}",
            headers=self._admin_headers(),
        )
        _raise_for_status(response)

    async def broadcast(self, *, text: str) -> int:
        """Enqueue a broadcast to all active subscribers; return queued count."""
        response = await self._client.post(
            "/api/v1/admin/broadcast",
            headers=self._admin_headers(),
            json={"text": text},
        )
        _raise_for_status(response)
        return int(response.json()["queued"])

    async def create_exercise(
        self,
        *,
        course_id: str,
        title: str,
        description: str,
        repetitions: str = "",
    ) -> str:
        """Create an exercise under a course; return its id (X-Admin-Key).

        Nested under the course per the backend admin router:
        ``POST /api/v1/admin/courses/{course_id}/exercises``. The backend
        requires ``repetitions`` (a free-text field), so it is always sent.
        """
        response = await self._client.post(
            f"/api/v1/admin/courses/{course_id}/exercises",
            headers=self._admin_headers(),
            json={
                "title": title,
                "description": description,
                "repetitions": repetitions,
            },
        )
        _raise_for_status(response)
        return str(response.json()["id"])

    async def presign_upload(
        self,
        *,
        resource_type: str,
        resource_id: str,
        content_type: str,
    ) -> PresignedUpload:
        """Request a presigned PUT target for a media upload (X-Admin-Key).

        Matches the backend ``PresignUploadRequest`` ({resource_type, resource_id,
        content_type}) and ``PresignUploadResponse`` ({upload_url, object_key, ...}).
        """
        response = await self._client.post(
            "/api/v1/admin/upload/presign",
            headers=self._admin_headers(),
            json={
                "resource_type": resource_type,
                "resource_id": resource_id,
                "content_type": content_type,
            },
        )
        _raise_for_status(response)
        data = response.json()
        return PresignedUpload(url=str(data["upload_url"]), object_key=str(data["object_key"]))

    async def upload_bytes(self, *, url: str, data: bytes, content_type: str) -> None:
        """Upload raw bytes to a presigned PUT URL (absolute, no base_url)."""
        response = await self._client.put(
            url,
            content=data,
            headers={"Content-Type": content_type},
        )
        _raise_for_status(response)

    async def patch_exercise_video(self, *, exercise_id: str, video_object_key: str) -> None:
        """Attach an uploaded video object key to an exercise (X-Admin-Key).

        Uses the backend admin patch route ``PATCH /api/v1/admin/exercises/{id}``
        with a partial ``{video_object_key}`` body.
        """
        response = await self._client.patch(
            f"/api/v1/admin/exercises/{exercise_id}",
            headers=self._admin_headers(),
            json={"video_object_key": video_object_key},
        )
        _raise_for_status(response)

    # --- Header helpers ----------------------------------------------------------

    def _bot_headers(self) -> dict[str, str]:
        """Return the X-Bot-Key service header."""
        return {"X-Bot-Key": self._bot_key}

    def _admin_headers(self) -> dict[str, str]:
        """Return the X-Admin-Key admin header."""
        return {"X-Admin-Key": self._admin_key}


def _bearer(access_token: str) -> dict[str, str]:
    """Build an Authorization header for a bearer token."""
    return {"Authorization": f"Bearer {access_token}"}


def _parse_subscription(data: dict[str, Any]) -> SubscriptionStatus:
    """Parse a ``UserSubscriptionResponse`` into a typed status."""
    if data.get("has_subscription") is False:
        return SubscriptionStatus(
            has_subscription=False,
            is_valid=False,
            plan_type=None,
            expires_at=None,
            auto_renew=False,
            all_free_mode=bool(data.get("all_free_mode", False)),
        )
    return SubscriptionStatus(
        has_subscription=True,
        is_valid=bool(data.get("is_valid", False)),
        plan_type=data.get("plan_type"),
        expires_at=data.get("expires_at"),
        auto_renew=bool(data.get("auto_renew", True)),
        all_free_mode=False,
    )


def _parse_course(item: dict[str, Any]) -> Course:
    """Parse a ``CourseResponse`` (with embedded tag) into a typed course."""
    raw_tag = item.get("tag")
    tag = (
        CourseTag(
            id=str(raw_tag["id"]),
            label=str(raw_tag["label"]),
            order_index=int(raw_tag.get("order_index", 0)),
        )
        if isinstance(raw_tag, dict)
        else None
    )
    return Course(
        id=str(item["id"]),
        title=str(item["title"]),
        description=item.get("description"),
        is_free=bool(item.get("is_free", False)),
        tag=tag,
    )


def _parse_exercise(item: dict[str, Any]) -> Exercise:
    """Parse an ``ExerciseResponse`` into a typed exercise."""
    return Exercise(
        id=str(item["id"]),
        course_id=str(item["course_id"]),
        title=str(item["title"]),
        description=item.get("description"),
        duration_sec=item.get("duration_sec"),
        telegram_file_id=item.get("telegram_file_id"),
    )


def _parse_subscriber(item: dict[str, Any]) -> Subscriber:
    """Parse one admin subscriber row into a typed record."""
    return Subscriber(
        user_id=str(item["user_id"]),
        telegram_id=item.get("telegram_id"),
        username=item.get("username"),
        first_name=item.get("first_name"),
        plan_type=str(item["plan_type"]),
        expires_at=str(item["expires_at"]),
    )


def _detail(response: httpx.Response) -> str:
    """Extract a human-readable detail message from a backend response."""
    try:
        payload = response.json()
    except ValueError:
        return response.text
    detail = payload.get("detail") if isinstance(payload, dict) else None
    return str(detail) if detail is not None else response.text


def _raise_for_status(response: httpx.Response) -> None:
    """Raise on an unsuccessful response (401 -> UnauthorizedError)."""
    if response.is_success:
        return
    if response.status_code == _HTTP_UNAUTHORIZED:
        raise UnauthorizedError(_detail(response))
    message = f"backend request failed with status {response.status_code}"
    raise BackendError(message)

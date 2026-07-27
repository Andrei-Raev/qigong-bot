"""Backend client exceptions."""


class BackendError(Exception):
    """Raised when a qigong_back request fails unexpectedly."""


class PaymentUnavailableError(BackendError):
    """Raised when payment creation is temporarily unavailable (HTTP 503)."""


class UnauthorizedError(BackendError):
    """Raised when a Bearer-authenticated request is rejected (HTTP 401).

    Signals a stale/expired user JWT so the auth middleware can drop its cached
    token and re-authenticate once before giving up.
    """


class SubscriptionRequiredError(BackendError):
    """Raised when gated content is requested without an active subscription.

    Maps to an HTTP 403 from the backend (course not free, no valid
    subscription, and not in ``all_free_mode``). Carries the backend's
    Russian ``detail`` message so callers can surface it directly.
    """

    def __init__(self, detail: str) -> None:
        """Store the backend's human-readable detail message."""
        super().__init__(detail)
        self.detail = detail

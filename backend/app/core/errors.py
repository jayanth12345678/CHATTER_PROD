"""One JSON error shape for HTTP and one for WebSocket frames."""

from __future__ import annotations

from typing import Any

from fastapi import status


class AppError(Exception):
    """Expected failure with a stable code the browser can branch on."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
        retry_after_ms: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.details = details or {}
        self.retry_after_ms = retry_after_ms

    def as_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.details:
            payload["details"] = self.details
        if self.retry_after_ms is not None:
            payload["retry_after_ms"] = self.retry_after_ms
        return payload


def unauthorized(message: str = "Create a session to continue.") -> AppError:
    return AppError(
        "UNAUTHORIZED",
        message,
        status_code=status.HTTP_401_UNAUTHORIZED,
    )


def forbidden(message: str = "You cannot do that.") -> AppError:
    return AppError("FORBIDDEN", message, status_code=status.HTTP_403_FORBIDDEN)


def not_found(message: str = "Not found.") -> AppError:
    return AppError("NOT_FOUND", message, status_code=status.HTTP_404_NOT_FOUND)


def conflict(code: str, message: str) -> AppError:
    return AppError(code, message, status_code=status.HTTP_409_CONFLICT)


def rate_limited(retry_after_ms: int | None = None) -> AppError:
    return AppError(
        "RATE_LIMITED",
        "Slow down a little, then try again.",
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        retryable=True,
        retry_after_ms=retry_after_ms,
    )


def consent_required(missing: list[str]) -> AppError:
    return AppError(
        "CONSENT_REQUIRED",
        "Please accept the current policies to continue.",
        status_code=status.HTTP_409_CONFLICT,
        details={"missing": missing},
    )


def service_unavailable(
    message: str = "The service is briefly unavailable.",
) -> AppError:
    return AppError(
        "SERVICE_UNAVAILABLE",
        message,
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        retryable=True,
    )

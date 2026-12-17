"""Errors the auth services raise. Each maps to one HTTP status and error code."""

from http import HTTPStatus

from oacs.core.errors import AppError


class NotAuthenticatedError(AppError):
    """No valid session. Commits, so an expired session's revocation is kept."""

    status_code = HTTPStatus.UNAUTHORIZED
    code = "not_authenticated"
    commit = True

    def __init__(self, message: str = "Sign in to continue", *, code: str | None = None):
        super().__init__(message, code=code)

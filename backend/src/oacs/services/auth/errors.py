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


class PeopleOnlyError(AppError):
    """A connected system called a route about the signed-in person."""

    status_code = HTTPStatus.FORBIDDEN
    code = "people_only"

    def __init__(self) -> None:
        super().__init__("This is only for people who are signed in, not connected systems")


class PermissionDeniedError(AppError):
    """Signed in, but none of the user's roles allow this."""

    status_code = HTTPStatus.FORBIDDEN
    code = "permission_denied"

    def __init__(
        self, message: str = "Your role does not allow this. Contact an administrator."
    ) -> None:
        super().__init__(message)


class PasswordChangeRequiredError(AppError):
    """Signed in with a temporary password: nothing else works until it is changed."""

    status_code = HTTPStatus.FORBIDDEN
    code = "password_change_required"

    def __init__(self) -> None:
        super().__init__("Change your temporary password to continue")


class WrongPasswordError(AppError):
    """The current password given when changing it is wrong. Not a 401: the session is fine."""

    code = "wrong_password"
    commit = True  # keep the failed-attempt count and the log entry

    def __init__(self) -> None:
        super().__init__("Your current password is not correct")


class InvalidCredentialsError(AppError):
    """Wrong username or password. One message for both, so usernames cannot be probed."""

    status_code = HTTPStatus.UNAUTHORIZED
    code = "invalid_credentials"
    commit = True  # keep the failed-attempt count and the log entry

    def __init__(self) -> None:
        super().__init__("Incorrect username or password")


class AccountLockedError(AppError):
    """Raised only after the correct password, so it does not confirm an account to guessers."""

    status_code = HTTPStatus.LOCKED
    code = "account_locked"
    commit = True

    def __init__(self, minutes: int) -> None:
        unit = "minute" if minutes == 1 else "minutes"
        super().__init__(f"Too many failed sign-ins. Try again in {minutes} {unit}.")


class AccountDisabledError(AppError):
    """Raised only after the correct password, for the same reason as AccountLockedError."""

    status_code = HTTPStatus.FORBIDDEN
    code = "account_disabled"
    commit = True

    def __init__(self) -> None:
        super().__init__("This account is disabled. Contact an administrator.")

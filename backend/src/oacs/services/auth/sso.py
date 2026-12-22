"""Single sign-on with an OpenID Connect provider, such as MTR's (optional).

The authorization code flow with PKCE. The provider only proves who someone is: an
administrator must already have created their account here, and gives it its roles.

The ID token's signature is not checked, because the token does not pass through the browser:
the backend fetches it straight from the provider over TLS, which OpenID Connect Core 3.1.3.7
accepts as proof of where it came from. Everything it claims is checked.
"""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import anyio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.auth import User
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.events import record_event
from oacs.services.auth.login import SignInResult
from oacs.services.auth.sessions import create_session
from oacs.settings import Settings

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 1_000_000
METADATA_SECONDS = 3600
CLOCK_SKEW_SECONDS = 60


class SsoError(Exception):
    """Sign-in did not work. ``code`` goes to the sign-in page; the message only to the log."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class SsoAttempt:
    """What one sign-in must be matched against when the browser returns. Kept in a cookie."""

    state: str
    nonce: str
    verifier: str

    @classmethod
    def new(cls) -> "SsoAttempt":
        return cls(*(secrets.token_urlsafe(32) for _ in range(3)))

    @classmethod
    def from_cookie(cls, value: str | None) -> "SsoAttempt | None":
        parts = (value or "").split(".")
        return cls(*parts) if len(parts) == 3 and all(parts) else None

    def to_cookie(self) -> str:
        return f"{self.state}.{self.nonce}.{self.verifier}"


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """The code and client secret must go to the configured provider and nowhere else."""

    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None


class SsoClient:
    """Talks to the provider in the settings."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._metadata: tuple[float, dict[str, Any]] | None = None

    @property
    def enabled(self) -> bool:
        return bool(self._settings.sso_issuer)

    async def sign_in_url(self, attempt: SsoAttempt) -> str:
        """Where to send the browser."""
        metadata = await self._provider()
        challenge = _b64(hashlib.sha256(attempt.verifier.encode()).digest())
        query = urllib.parse.urlencode(
            {
                "response_type": "code",
                "client_id": self._settings.sso_client_id,
                "redirect_uri": self._settings.sso_redirect_url,
                "scope": self._settings.sso_scopes,
                "state": attempt.state,
                "nonce": attempt.nonce,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        endpoint = str(metadata["authorization_endpoint"])
        return f"{endpoint}{'&' if '?' in endpoint else '?'}{query}"

    async def identify(self, attempt: SsoAttempt | None, state: str | None, code: str) -> str:
        """Exchange the code the browser brought back for the person's email or username."""
        if attempt is None or not hmac.compare_digest(
            attempt.state.encode(), (state or "").encode()
        ):
            raise SsoError("failed", "The state does not match this browser's sign-in")
        metadata = await self._provider()
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self._settings.sso_redirect_url,
            "client_id": self._settings.sso_client_id,
            "code_verifier": attempt.verifier,
        }
        headers: dict[str, str] = {}
        if self._settings.sso_client_secret is not None:
            secret = self._settings.sso_client_secret.get_secret_value().strip()
            methods = metadata.get("token_endpoint_auth_methods_supported")
            if methods and "client_secret_basic" not in methods:
                form["client_secret"] = secret
            else:
                quoted = (urllib.parse.quote_plus(v) for v in (form["client_id"], secret))
                headers["Authorization"] = (
                    "Basic " + base64.b64encode(":".join(quoted).encode()).decode()
                )
        tokens = await self._fetch(str(metadata["token_endpoint"]), form, headers)
        claims = _claims(tokens.get("id_token"))
        self._check(claims, str(metadata["issuer"]), attempt.nonce)

        name = self._settings.sso_user_claim
        value = claims.get(name)
        if not isinstance(value, str) or not value.strip():
            raise SsoError("failed", f"The ID token has no {name}")
        if name == "email" and claims.get("email_verified") is False:
            raise SsoError("failed", "The provider has not verified this email address")
        return value.strip()

    def _check(self, claims: dict[str, Any], issuer: str, nonce: str) -> None:
        client_id = self._settings.sso_client_id
        audience = claims.get("aud")
        audiences = audience if isinstance(audience, list) else [audience]
        expires = claims.get("exp")
        if claims.get("iss") != issuer:
            raise SsoError("failed", "The ID token is from another issuer")
        if client_id not in audiences or claims.get("azp", client_id) != client_id:
            raise SsoError("failed", "The ID token is for another application")
        if (
            not isinstance(expires, int | float)
            or expires + CLOCK_SKEW_SECONDS < datetime.now(UTC).timestamp()
        ):
            raise SsoError("failed", "The ID token has expired")
        if not hmac.compare_digest(str(claims.get("nonce", "")).encode(), nonce.encode()):
            raise SsoError("failed", "The ID token is for another sign-in")

    async def _provider(self) -> dict[str, Any]:
        """The provider's published addresses, fetched at most once an hour."""
        if self._metadata is not None and self._metadata[0] > time.monotonic():
            return self._metadata[1]
        issuer = self._settings.sso_issuer.rstrip("/")
        metadata = await self._fetch(f"{issuer}/.well-known/openid-configuration")
        if str(metadata.get("issuer", "")).rstrip("/") != issuer:
            raise SsoError("failed", "The provider's configuration names another issuer")
        if not metadata.get("authorization_endpoint") or not metadata.get("token_endpoint"):
            raise SsoError("failed", "The provider's configuration is incomplete")
        self._metadata = (time.monotonic() + METADATA_SECONDS, metadata)
        return metadata

    async def _fetch(
        self, url: str, form: dict[str, str] | None = None, headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        # Plain HTTP only where the issuer itself uses it, which settings allow in development.
        scheme = urllib.parse.urlsplit(url).scheme
        if scheme != "https" and not (
            scheme == "http" and self._settings.sso_issuer.startswith("http://")
        ):
            raise SsoError("failed", f"Refusing to call {url}: not HTTPS")

        def call() -> dict[str, Any]:
            request = urllib.request.Request(  # noqa: S310 - scheme checked above
                url,
                data=urllib.parse.urlencode(form).encode() if form is not None else None,
                headers={"Accept": "application/json", **(headers or {})},
            )
            opener = urllib.request.build_opener(_NoRedirects)
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                body = json.loads(response.read(MAX_RESPONSE_BYTES))
            if not isinstance(body, dict):
                raise ValueError("not a JSON object")
            return body

        try:
            return await anyio.to_thread.run_sync(call)
        except (OSError, ValueError) as exc:  # URLError and HTTPError are OSErrors
            raise SsoError("unavailable", f"{url} failed: {exc}") from exc


async def sign_in_with_sso(
    db: AsyncSession,
    identity: str,
    settings: Settings,
    *,
    client: ClientInfo | None = None,
    now: datetime | None = None,
) -> SignInResult:
    """Start a session for the account with this email or username.

    A password lockout does not apply: it counts wrong passwords, and none was used.
    """
    now = now or datetime.now(UTC)
    column = User.email if settings.sso_user_claim == "email" else User.username
    user = await db.scalar(
        select(User)
        .where(func.lower(column) == identity.lower(), User.deleted_at.is_(None))
        .with_for_update()
    )
    if user is None:
        await record_event(
            db, "login_failed", client=client, username_attempted=identity, reason="unknown_user"
        )
        raise SsoError("no_account", "Signed in at the provider, but has no account here")
    if not user.is_active:
        await record_event(db, "login_failed", client=client, user_id=user.id, reason="inactive")
        raise SsoError("disabled", f"User {user.id} is disabled")
    user.last_login_at = now
    session, token = await create_session(
        db, user, settings, client=client, now=now, auth_method="sso"
    )
    await record_event(db, "login_succeeded", client=client, user_id=user.id, session_id=session.id)
    return SignInResult(user=user, session=session, token=token)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _claims(id_token: object) -> dict[str, Any]:
    try:
        payload = str(id_token).split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError) as exc:
        raise SsoError("failed", "The provider sent no readable ID token") from exc
    if not isinstance(claims, dict):
        raise SsoError("failed", "The provider sent no readable ID token")
    return claims

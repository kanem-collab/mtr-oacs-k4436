"""Links that open one file for a limited time, for whoever holds them.

The API hands them out after checking a permission. The signature covers the file and the
expiry, so neither can be changed. This is what presigned links do on S3; when files move
there, its own can replace these.
"""

import base64
import hashlib
import hmac
import secrets
import time
from collections.abc import Mapping
from datetime import timedelta
from urllib.parse import urlencode

EXPIRES = "expires"
SIGNATURE = "signature"


class LinkSigner:
    def __init__(self, key: str = "") -> None:
        # Without a key (development), links stop working when this process restarts.
        self._key = key.encode() or secrets.token_bytes(32)

    def query(self, subject: str, lifetime: timedelta, *, now: float | None = None) -> str:
        """The query string that opens ``subject`` for between one and two ``lifetime``s.

        Links made in the same period are identical, so browsers can cache what they open.
        """
        period = int(lifetime.total_seconds())
        expires = (int(time.time() if now is None else now) // period + 2) * period
        return urlencode({EXPIRES: expires, SIGNATURE: self._sign(subject, str(expires))})

    def allows(self, subject: str, params: Mapping[str, str], *, now: float | None = None) -> bool:
        """Whether these query parameters open ``subject`` now."""
        expires, signature = params.get(EXPIRES, ""), params.get(SIGNATURE, "")
        if not hmac.compare_digest(self._sign(subject, expires).encode(), signature.encode()):
            return False
        # Signed, so it is a number this class wrote.
        return (time.time() if now is None else now) < int(expires)

    def _sign(self, subject: str, expires: str) -> str:
        digest = hmac.digest(self._key, f"{expires}\n{subject}".encode(), hashlib.sha256)
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

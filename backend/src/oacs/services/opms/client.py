"""Calls to the NANNAR openAPI v1.5. Read-only.

The API takes the password and key in the URL, over plain HTTP. So no URL may reach a log or an
error message: errors here name the operation, never the address.
"""

import http.client
import json
import logging
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from oacs.core.errors import AppError
from oacs.settings import Settings

logger = logging.getLogger(__name__)

# Per read, not for a whole file: downloads are slow and can take minutes.
TIMEOUT_SECONDS = 60
OK = 10000
KEY_ENDED = frozenset({10007, 10008})
NETWORK_ERROR = 10001
TOO_MANY_DAYS = 10005
# Seconds to wait before trying again after a network error.
RETRY_DELAYS = (2.0, 10.0)
MAX_DAYS = 7


class OpmsError(AppError):
    code = "opms_error"

    def __init__(self, message: str, opms_code: int | None = None, *, retry: bool = False) -> None:
        super().__init__(message)
        self.opms_code = opms_code
        # The same call may work in a moment.
        self.retry = retry or opms_code == NETWORK_ERROR


@dataclass(frozen=True, slots=True)
class AlarmPage:
    number: int  # from 1
    total: int  # in the whole window
    records: list[dict[str, Any]]


class OpmsClient:
    """Blocking: call it from a thread. Several threads can share one client and its key."""

    def __init__(self, settings: Settings) -> None:
        if not settings.opms_base_url:
            raise OpmsError("Set OACS_OPMS_BASE_URL")
        if not settings.opms_username or settings.opms_password is None:
            raise OpmsError("Set OACS_OPMS_USERNAME and OACS_OPMS_PASSWORD")
        if not settings.opms_base_url.lower().startswith("https://"):
            logger.warning("Calling OPMS over plain HTTP: its password and data are not encrypted")
        self._base = settings.opms_base_url.rstrip("/")
        self._username = settings.opms_username
        self._password = settings.opms_password.get_secret_value().strip()
        self._key: str | None = None
        self._key_lock = threading.Lock()

    def query(
        self, line_id: str, train_no: str, first: date, last: date, page: int, page_size: int
    ) -> AlarmPage:
        """One page of alarms. At most 7 days per request."""
        path = ("query", line_id, train_no.lower(), *_days(first, last), str(page), str(page_size))
        data = self._call(lambda key: self._query(*path, key))
        if not isinstance(data, dict) or not isinstance(data.get("list"), list):
            raise OpmsError("OPMS query: unexpected answer")
        return AlarmPage(number=page, total=int(data.get("total") or 0), records=data["list"])

    def download(self, line_id: str, train_no: str, fault_id: str, target: Path) -> None:
        """Save one alarm's zip file to ``target``."""
        path = ("download", line_id, train_no.lower(), fault_id)
        self._call(lambda key: self._download((*path, key), target))

    def download_range(
        self,
        line_id: str,
        train_no: str,
        first: date,
        last: date,
        page: int,
        page_size: int,
        target: Path,
    ) -> None:
        """Save one zip file with the files of a whole page of alarms: the same alarms that
        ``query`` lists for these arguments."""
        days = _days(first, last)
        path = ("download", line_id, train_no.lower(), *days, str(page), str(page_size))
        self._call(lambda key: self._download((*path, key), target))

    def _call[T](self, work: Callable[[str], T]) -> T:
        """Do the work, with a new key once if ours has ended, and again after network errors."""
        delays = iter(RETRY_DELAYS)
        renewed = False
        key = ""
        while True:
            try:
                key = self._get_key()
                return work(key)
            except OpmsError as error:
                if error.opms_code in KEY_ENDED and not renewed:
                    renewed = True
                    self._drop_key(key)
                    continue
                delay = next(delays, None) if error.retry else None
                if delay is None:
                    raise
            time.sleep(delay)

    def _query(self, *path: str) -> Any:
        with self._open("query", *path) as response:
            return _data("query", self._read(response))

    def _download(self, path: tuple[str, ...], target: Path) -> None:
        with self._open("download", *path) as response:
            try:
                with target.open("wb") as file:
                    shutil.copyfileobj(response, file)
            except (OSError, http.client.HTTPException) as error:
                name = type(error).__name__
                raise OpmsError(f"OPMS download stopped: {name}", retry=True) from None
        with target.open("rb") as file:
            start = file.read(1)
        if start == b"{":  # an error arrives as JSON, also with status 200
            _data("download", target.read_bytes())
            raise OpmsError("OPMS download: no file in the answer")

    def _get_key(self) -> str:
        with self._key_lock:
            if self._key is None:
                with self._open("getKey", "getKey", self._username, self._password) as response:
                    key = _data("getKey", self._read(response))
                if not isinstance(key, str) or not key:
                    raise OpmsError("OPMS getKey: no key in the answer")
                self._key = key
            return self._key

    def _drop_key(self, ended: str) -> None:
        """Forget this key, unless another thread has already replaced it."""
        with self._key_lock:
            if self._key == ended:
                self._key = None

    def _open(self, operation: str, *path: str) -> Any:
        url = "/".join((self._base, *(urllib.parse.quote(part, safe="") for part in path)))
        try:
            return urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS)  # noqa: S310 - from settings
        except urllib.error.HTTPError as error:
            raise OpmsError(
                f"OPMS {operation}: HTTP {error.code}", retry=error.code >= 500
            ) from None
        except (OSError, ValueError, http.client.HTTPException) as error:
            name = type(error).__name__
            raise OpmsError(f"OPMS {operation}: no answer ({name})", retry=True) from None

    @staticmethod
    def _read(response: Any) -> bytes:
        try:
            return bytes(response.read())
        except (OSError, http.client.HTTPException) as error:
            name = type(error).__name__
            raise OpmsError(f"OPMS stopped answering: {name}", retry=True) from None


def _days(first: date, last: date) -> tuple[str, str]:
    return f"{first:%Y%m%d}", f"{last:%Y%m%d}"


def _data(operation: str, body: bytes) -> Any:
    try:
        answer = json.loads(body)
        code = int(answer["code"])
    except (ValueError, KeyError, TypeError):
        raise OpmsError(f"OPMS {operation}: unreadable answer") from None
    if code != OK or not answer.get("success"):
        raise OpmsError(f"OPMS {operation}: error {code}", code)
    return answer.get("data")

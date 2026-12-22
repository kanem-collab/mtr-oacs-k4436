"""Calls to the NANNAR openAPI v1.5. Read-only.

The API takes the password and key in the URL, over plain HTTP. So no URL may reach a log or an
error message: errors here name the operation, never the address.
"""

import json
import shutil
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from oacs.core.errors import AppError
from oacs.settings import Settings

# Per read, not for a whole file: downloads are slow and can take minutes.
TIMEOUT_SECONDS = 60
OK = 10000
KEY_ENDED = frozenset({10007, 10008})
MAX_DAYS = 7


class OpmsError(AppError):
    code = "opms_error"

    def __init__(self, message: str, opms_code: int | None = None) -> None:
        super().__init__(message)
        self.opms_code = opms_code


@dataclass(frozen=True, slots=True)
class AlarmPage:
    total: int
    records: list[dict[str, Any]]


class OpmsClient:
    """Blocking: call it through ``asyncio.to_thread``."""

    def __init__(self, settings: Settings) -> None:
        if not settings.opms_username or settings.opms_password is None:
            raise OpmsError("Set OACS_OPMS_USERNAME and OACS_OPMS_PASSWORD")
        self._base = settings.opms_base_url.rstrip("/")
        self._username = settings.opms_username
        self._password = settings.opms_password.get_secret_value().strip()
        self._key: str | None = None

    def query(
        self, line_id: str, train_no: str, first: date, last: date, page: int, page_size: int
    ) -> AlarmPage:
        """One page of alarms. At most 7 days per request."""
        path = ("query", line_id, train_no.lower(), f"{first:%Y%m%d}", f"{last:%Y%m%d}")
        try:
            data = self._query(*path, str(page), str(page_size))
        except OpmsError as error:
            if error.opms_code not in KEY_ENDED:
                raise
            self._key = None  # get a new one, once
            data = self._query(*path, str(page), str(page_size))
        if not isinstance(data, dict) or not isinstance(data.get("list"), list):
            raise OpmsError("OPMS query: unexpected answer")
        return AlarmPage(total=int(data.get("total") or 0), records=data["list"])

    def download(self, line_id: str, train_no: str, fault_id: str, target: Path) -> None:
        """Save the alarm's zip file to ``target``."""
        path = ("download", line_id, train_no.lower(), fault_id)
        try:
            self._download(path, target)
        except OpmsError as error:
            if error.opms_code not in KEY_ENDED:
                raise
            self._key = None
            self._download(path, target)

    def _query(self, *path: str) -> Any:
        with self._open("query", *path, self._get_key()) as response:
            return _data("query", self._read(response))

    def _download(self, path: tuple[str, ...], target: Path) -> None:
        with self._open("download", *path, self._get_key()) as response:
            try:
                with target.open("wb") as file:
                    shutil.copyfileobj(response, file)
            except OSError as error:
                raise OpmsError(f"OPMS download stopped: {type(error).__name__}") from None
        with target.open("rb") as file:
            start = file.read(1)
        if start == b"{":  # an error arrives as JSON, also with status 200
            _data("download", target.read_bytes())
            raise OpmsError("OPMS download: no file in the answer")

    def _get_key(self) -> str:
        if self._key is None:
            with self._open("getKey", "getKey", self._username, self._password) as response:
                key = _data("getKey", self._read(response))
            if not isinstance(key, str) or not key:
                raise OpmsError("OPMS getKey: no key in the answer")
            self._key = key
        return self._key

    def _open(self, operation: str, *path: str) -> Any:
        url = "/".join((self._base, *(urllib.parse.quote(part, safe="") for part in path)))
        try:
            return urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS)  # noqa: S310 - from settings
        except urllib.error.HTTPError as error:
            raise OpmsError(f"OPMS {operation}: HTTP {error.code}") from None
        except (OSError, ValueError) as error:
            raise OpmsError(f"OPMS {operation}: no answer ({type(error).__name__})") from None

    @staticmethod
    def _read(response: Any) -> bytes:
        try:
            return bytes(response.read())
        except OSError as error:
            raise OpmsError(f"OPMS stopped answering: {type(error).__name__}") from None


def _data(operation: str, body: bytes) -> Any:
    try:
        answer = json.loads(body)
        code = int(answer["code"])
    except (ValueError, KeyError, TypeError):
        raise OpmsError(f"OPMS {operation}: unreadable answer") from None
    if code != OK or not answer.get("success"):
        raise OpmsError(f"OPMS {operation}: error {code}", code)
    return answer.get("data")

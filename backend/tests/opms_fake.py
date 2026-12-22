"""A stand-in for NANNAR's openAPI. Tests never call the real one."""

import io
import json
import zipfile
from datetime import date
from typing import Any

RAW: dict[str, Any] = {
    "date": 20261215, "faultId": 552392, "lineId": 68901, "carId": "T27",
    "faultTime": "2026-12-15 05:04:42.528", "faultItem": "MP1", "faultType": "燃弧时长",
    "faultValue": 41, "unit": "ms", "track": "上行", "faultSection": "南昌站-美孚站",
    "distanceFromLastStation": 3303, "speed": 80, "faultGrande": "三级告警（一般）",  # noqa: RUF001
    "state": "待确认",
}  # fmt: skip


def archive(*names: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        for name in names:
            start = b"\xff\xd8\xff" if name.endswith("jpg") else b"\0\0\0\x18ftyp"
            zipped.writestr(name, b"" if name.endswith("/") else start + name.encode())
    return buffer.getvalue()


def _day(raw: dict[str, Any]) -> date:
    return date.fromisoformat(raw["faultTime"][:10])


class FakeOpms:
    """Answers like the API; ``urlopen`` is replaced with it."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.files = archive("552392_left.jpg", "552392_left.mp4")
        self.ended_keys = 0
        self.network_errors = 0
        self.max_days = 7
        self.records = [RAW]

    def __call__(self, url: str, timeout: float) -> io.BytesIO:
        operation, *path = url.removeprefix("http://opms.test/").split("/")
        self.calls.append(operation)
        if operation == "getKey":
            assert path == ["user", "se%2Fcret"]
            return self._json("key")
        if self.ended_keys:
            self.ended_keys -= 1
            return self._error(10007)
        if self.network_errors:
            self.network_errors -= 1
            return self._error(10001)
        if operation == "download":
            return io.BytesIO(self.files)
        first, last = (date.fromisoformat(day) for day in path[2:4])
        if (last - first).days >= self.max_days:
            return self._error(10005)
        page, size = int(path[4]), int(path[5])
        found = [r for r in self.records if first <= _day(r) <= last]
        rows = found[(page - 1) * size : page * size]
        return self._json({"page": page, "total": len(found), "list": rows})

    def _error(self, code: int) -> io.BytesIO:
        return io.BytesIO(json.dumps({"code": code, "success": False, "data": []}).encode())

    def _json(self, data: Any) -> io.BytesIO:
        return io.BytesIO(json.dumps({"code": 10000, "success": True, "data": data}).encode())

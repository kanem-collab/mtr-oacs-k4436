"""A stand-in for NANNAR's openAPI. Tests never call the real one."""

import io
import json
import zipfile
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
            zipped.writestr(name, b"content of " + name.encode())
    return buffer.getvalue()


class FakeOpms:
    """Answers like the API; ``urlopen`` is replaced with it."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.files = archive("552392_left.jpg", "552392_left.mp4")
        self.ended_keys = 0
        self.records = [RAW]

    def __call__(self, url: str, timeout: float) -> io.BytesIO:
        operation, *path = url.removeprefix("http://opms.test/").split("/")
        self.calls.append(operation)
        if operation == "getKey":
            assert path == ["user", "se%2Fcret"]
            return self._json("key")
        if self.ended_keys:
            self.ended_keys -= 1
            return io.BytesIO(json.dumps({"code": 10007, "success": False}).encode())
        if operation == "download":
            return io.BytesIO(self.files)
        page, size = int(path[4]), int(path[5])
        rows = self.records[(page - 1) * size : page * size]
        return self._json({"page": page, "total": len(self.records), "list": rows})

    def _json(self, data: Any) -> io.BytesIO:
        return io.BytesIO(json.dumps({"code": 10000, "success": True, "data": data}).encode())

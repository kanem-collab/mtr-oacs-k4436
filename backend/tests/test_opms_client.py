"""The NANNAR API client."""

import http.client
import io
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pytest

from oacs.services.opms.client import OpmsClient, OpmsError
from oacs.settings import Settings
from tests.opms_fake import FakeOpms

DAY = date(2026, 12, 15)


def test_ended_key_is_renewed_once(opms: FakeOpms, opms_client: OpmsClient) -> None:
    opms.ended_keys = 1
    assert opms_client.query("tml2", "T27", DAY, DAY, 1, 10).total == 1
    assert opms.calls == ["getKey", "query", "getKey", "query"]
    opms.ended_keys = 2
    with pytest.raises(OpmsError, match="10007"):
        opms_client.query("tml2", "T27", DAY, DAY, 1, 10)


def test_network_errors_are_tried_again(opms: FakeOpms, opms_client: OpmsClient) -> None:
    opms.network_errors = 2
    assert opms_client.query("tml2", "T27", DAY, DAY, 1, 10).total == 1
    opms.network_errors = 3
    with pytest.raises(OpmsError, match="10001"):
        opms_client.query("tml2", "T27", DAY, DAY, 1, 10)


def test_download_that_breaks_off_starts_again(
    opms: FakeOpms, opms_client: OpmsClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class Broken(io.BytesIO):
        def read(self, *_: object) -> bytes:
            raise http.client.IncompleteRead(b"half")

    answers = [Broken()]

    def flaky(url: str, timeout: float) -> io.BytesIO:
        return answers.pop() if "download" in url and answers else opms(url, timeout)

    monkeypatch.setattr("urllib.request.urlopen", flaky)
    target = tmp_path / "week.zip"
    opms_client.download_range("tml2", "T27", DAY, DAY, 1, 10, target)
    assert target.read_bytes() == opms.files


def test_errors_never_show_the_address(
    opms_client: OpmsClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(url: str, timeout: float) -> None:
        raise urllib.error.URLError(f"cannot open {url}")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    monkeypatch.setattr("oacs.services.opms.client.RETRY_DELAYS", (0, 0))
    with pytest.raises(OpmsError) as caught:
        opms_client.query("tml2", "T27", DAY, DAY, 1, 10)
    assert "cret" not in caught.value.message
    assert caught.value.__suppress_context__


def test_the_address_must_be_set() -> None:
    settings = Settings(
        _env_file=None, opms_base_url="", opms_username="user", opms_password="se/cret"
    )
    with pytest.raises(OpmsError, match="OACS_OPMS_BASE_URL"):
        OpmsClient(settings)


def test_threads_share_one_key(opms: FakeOpms, opms_client: OpmsClient) -> None:
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: opms_client.query("tml2", "T27", DAY, DAY, 1, 10), range(16)))
    assert opms.calls.count("getKey") == 1


def test_a_key_another_thread_replaced_is_kept(opms: FakeOpms, opms_client: OpmsClient) -> None:
    opms_client.query("tml2", "T27", DAY, DAY, 1, 10)
    opms_client._drop_key("an older key")
    opms_client.query("tml2", "T27", DAY, DAY, 1, 10)
    assert opms.calls.count("getKey") == 1

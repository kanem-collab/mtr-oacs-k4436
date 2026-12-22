"""The NANNAR API client."""

import urllib.error
from datetime import date

import pytest

from oacs.services.opms.client import OpmsClient, OpmsError
from tests.opms_fake import FakeOpms

DAY = date(2026, 12, 15)


def test_ended_key_is_renewed_once(opms: FakeOpms, opms_client: OpmsClient) -> None:
    opms.ended_keys = 1
    assert opms_client.query("tml2", "T27", DAY, DAY, 1, 10).total == 1
    assert opms.calls == ["getKey", "query", "getKey", "query"]
    opms.ended_keys = 2
    with pytest.raises(OpmsError, match="10007"):
        opms_client.query("tml2", "T27", DAY, DAY, 1, 10)


def test_errors_never_show_the_address(
    opms_client: OpmsClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(url: str, timeout: float) -> None:
        raise urllib.error.URLError(f"cannot open {url}")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    with pytest.raises(OpmsError) as caught:
        opms_client.query("tml2", "T27", DAY, DAY, 1, 10)
    assert "cret" not in caught.value.message
    assert caught.value.__suppress_context__

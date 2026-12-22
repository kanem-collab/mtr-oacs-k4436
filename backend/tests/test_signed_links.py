"""Signed links: what they open, for how long, and that they cannot be altered."""

from datetime import timedelta
from urllib.parse import parse_qsl

import pytest

from oacs.core.signed_links import LinkSigner

LIFETIME = timedelta(minutes=5)
NOW = 1_800_000_010.0


def params(signer: LinkSigner, subject: str = "a", now: float = NOW) -> dict[str, str]:
    return dict(parse_qsl(signer.query(subject, LIFETIME, now=now)))


def test_opens_one_subject_until_it_expires() -> None:
    signer = LinkSigner("key")
    link = params(signer)
    expires = int(link["expires"])
    assert 300 <= expires - NOW <= 600
    assert signer.allows("a", link, now=NOW)
    assert signer.allows("a", link, now=expires - 1)
    assert not signer.allows("a", link, now=expires)
    assert not signer.allows("b", link, now=NOW)


def test_the_same_for_a_while_so_it_can_be_cached() -> None:
    signer = LinkSigner("key")
    assert params(signer) == params(signer, now=NOW + 200)
    assert params(signer) != params(signer, now=NOW + 300)


@pytest.mark.parametrize(
    "change",
    [
        {"expires": "9999999999"},
        {"expires": ""},
        {"expires": "soon"},
        {"signature": ""},
        {"signature": "é"},
    ],
)
def test_altered_links_do_not_open(change: dict[str, str]) -> None:
    signer = LinkSigner("key")
    assert not signer.allows("a", params(signer) | change, now=NOW)
    assert not signer.allows("a", {}, now=NOW)


def test_another_key_does_not_open_it() -> None:
    assert not LinkSigner("other").allows("a", params(LinkSigner("key")), now=NOW)
    assert not LinkSigner().allows("a", params(LinkSigner()), now=NOW)

import re

import pytest

from infrastructure.hmac_confirmation_challenge_provider import (
    HmacConfirmationChallengeProvider,
)

PEPPER = "a" * 32


def test_generate_returns_six_digit_code():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    code = provider.generate()

    assert re.fullmatch(r"\d{6}", code)


def test_generate_returns_string():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    assert isinstance(provider.generate(), str)


def test_digest_returns_sha256_hex_digest():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    digest = provider.digest("012345")

    assert re.fullmatch(r"[0-9a-f]{64}", digest)


def test_digest_is_deterministic():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    assert provider.digest("012345") == provider.digest("012345")


def test_different_peppers_produce_different_digests():
    first = HmacConfirmationChallengeProvider("a" * 32)
    second = HmacConfirmationChallengeProvider("b" * 32)

    assert first.digest("012345") != second.digest("012345")


def test_different_codes_produce_different_digests():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    assert provider.digest("012345") != provider.digest("012346")


@pytest.mark.parametrize("pepper", ["", "short", "a" * 31])
def test_constructor_rejects_missing_or_short_pepper(pepper: str):
    with pytest.raises(ValueError):
        HmacConfirmationChallengeProvider(pepper)


def test_constructor_accepts_pepper_with_32_bytes():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    assert provider.digest("012345")


def test_digest_preserves_leading_zeroes():
    provider = HmacConfirmationChallengeProvider(PEPPER)

    assert provider.digest("000123") != provider.digest("123")

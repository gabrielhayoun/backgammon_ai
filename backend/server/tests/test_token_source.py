"""The token source: the format of a bot token, its display prefix and its hash
(spec BG-49, U002, Q002, Q003)."""

import hashlib
import re
import secrets

import pytest

from backgammon_server.application.ports import SessionHasher, TokenSource
from backgammon_server.infrastructure.tokens import (
    DISPLAY_PREFIX_LENGTH,
    TOKEN_BYTES,
    TOKEN_PREFIX,
    RandomTokenSource,
    Sha256SessionHasher,
)

FORMAT = re.compile(r"bgb_[A-Za-z0-9_-]{43}")
"""A token: a recognisable prefix, then 256 bits in 43 URL-safe characters."""

BODY = "A" * 43


def test_a_token_is_a_recognisable_prefix_and_256_random_bits() -> None:
    source: TokenSource = RandomTokenSource()

    secret = source.new_token().secret

    assert FORMAT.fullmatch(secret)
    assert TOKEN_PREFIX == "bgb_"  # noqa: S105
    assert TOKEN_BYTES * 8 == 256


def test_a_token_draws_its_bits_from_the_secrets_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drawn: list[int] = []

    def token_urlsafe(nbytes: int) -> str:
        drawn.append(nbytes)
        return BODY

    monkeypatch.setattr(secrets, "token_urlsafe", token_urlsafe)

    assert RandomTokenSource().new_token().secret == f"bgb_{BODY}"
    assert drawn == [32]


def test_tokens_are_distinct() -> None:
    source = RandomTokenSource()

    made = [source.new_token() for _ in range(100)]

    assert len({token.secret for token in made}) == 100
    assert len({token.token_hash for token in made}) == 100
    assert len({token.prefix for token in made}) == 100


def test_the_display_prefix_is_the_start_of_the_token() -> None:
    token = RandomTokenSource().new_token()

    assert DISPLAY_PREFIX_LENGTH == 12
    assert token.prefix == token.secret[:12]
    assert token.prefix.startswith("bgb_")
    assert token.secret != token.prefix


def test_the_hash_is_the_sha256_of_the_whole_token_in_hexadecimal() -> None:
    source = RandomTokenSource()
    token = source.new_token()

    expected = hashlib.sha256(token.secret.encode("ascii")).hexdigest()

    assert token.token_hash == expected
    assert re.fullmatch(r"[0-9a-f]{64}", token.token_hash)
    assert source.fingerprint(token.secret) == token.token_hash
    assert token.secret not in token.token_hash


@pytest.mark.parametrize(
    "presented",
    [
        "",
        "bgb_",
        "Bearer bgb_" + BODY,
        "xyz_" + BODY,
        "BGB_" + BODY,
        "bgb_" + BODY[:-1],
        "bgb_" + BODY + "A",
        "bgb_" + BODY + "\n",
        " bgb_" + BODY,
        "bgb_" + "+" * 43,
        "bgb_" + "=" * 43,
        "bgb_" + "é" * 43,
        "bgb_" + "٣" * 43,
        "bgb_" + BODY + "A" * 1_000_000,
        BODY,
    ],
    ids=lambda presented: f"{presented[:12]!r}-{len(presented)}",
)
def test_what_cannot_be_a_token_gets_no_fingerprint(presented: str) -> None:
    assert RandomTokenSource().fingerprint(presented) is None


def test_the_fingerprint_of_a_well_formed_text_is_its_sha256() -> None:
    presented = f"bgb_{BODY}"

    fingerprint = RandomTokenSource().fingerprint(presented)

    assert fingerprint == hashlib.sha256(presented.encode("ascii")).hexdigest()


# --------------------------------------------------------------------- session ids


def test_a_session_id_is_hashed_with_sha256_in_lower_case_hexadecimal() -> None:
    session_id = secrets.token_urlsafe(32)

    digest = Sha256SessionHasher().fingerprint(session_id)

    assert digest == hashlib.sha256(session_id.encode()).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert session_id not in digest


def test_the_hasher_is_a_session_hasher_port_and_is_stable() -> None:
    hasher: SessionHasher = Sha256SessionHasher()

    assert hasher.fingerprint("abc") == hasher.fingerprint("abc")
    assert hasher.fingerprint("abc") != hasher.fingerprint("abd")
    assert hasher.fingerprint("abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


@pytest.mark.parametrize("junk", ["", "x" * 10_000, "é€😀", "a\x00b", "\ud800"])
def test_any_text_a_client_sends_hashes_and_nothing_fails_before_the_lookup(
    junk: str,
) -> None:
    assert len(Sha256SessionHasher().fingerprint(junk)) == 64

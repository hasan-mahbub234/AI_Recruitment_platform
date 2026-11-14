import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.utils.datetime import utcnow


def test_password_hash_is_argon2id_and_verifies():
    hashed = hash_password("correct-horse-battery")
    assert hashed.startswith("$argon2id$")
    assert "correct-horse-battery" not in hashed
    assert verify_password("correct-horse-battery", hashed) == (True, None)
    assert verify_password("wrong", hashed)[0] is False


def test_same_password_hashes_differently():
    # Random salt per hash: equal passwords don't produce equal hashes.
    assert hash_password("same-password") != hash_password("same-password")


def test_refresh_tokens_are_long_random_and_unique():
    tokens = {generate_refresh_token() for _ in range(100)}
    assert len(tokens) == 100
    assert all(len(t) == 64 for t in tokens)


def test_hash_token_is_deterministic_sha256_hex():
    assert hash_token("abc") == hash_token("abc")
    assert len(hash_token("abc")) == 64
    assert hash_token("abc") != hash_token("abd")


def test_access_token_round_trip():
    user_id = uuid.uuid4()
    token, expires_in = create_access_token(user_id)
    claims = decode_access_token(token)
    assert claims.user_id == user_id
    assert expires_in == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


def _payload(**overrides):
    now = utcnow()
    payload = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "jti": "x",
        "type": "access",
    }
    payload.update(overrides)
    return {k: v for k, v in payload.items() if v is not None}


def _sign(payload, key=None, alg="HS256"):
    return jwt.encode(payload, key or settings.SECRET_KEY, algorithm=alg)


@pytest.mark.parametrize(
    ("token_factory", "code"),
    [
        (lambda: _sign(_payload(exp=utcnow() - timedelta(seconds=1))), "token_expired"),
        (lambda: _sign(_payload(type="refresh")), "invalid_token"),
        (lambda: _sign(_payload(), key="another-secret-key-0123456789-abcdef"), "invalid_token"),
        (lambda: jwt.encode(_payload(), None, algorithm="none"), "invalid_token"),
        (lambda: _sign(_payload(jti=None)), "invalid_token"),
        (lambda: _sign(_payload(sub="not-a-uuid")), "invalid_token"),
        (lambda: "not.a.jwt", "invalid_token"),
    ],
    ids=["expired", "wrong-type", "wrong-key", "alg-none", "missing-jti", "bad-sub", "garbage"],
)
def test_bad_access_tokens_are_rejected(token_factory, code):
    with pytest.raises(UnauthorizedError) as exc:
        decode_access_token(token_factory())
    assert exc.value.code == code

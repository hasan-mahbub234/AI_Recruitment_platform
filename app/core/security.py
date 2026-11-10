"""Password hashing, JWT access tokens and refresh-token helpers.

Pure functions only: no database, no HTTP. That keeps them easy to unit-test and
reusable from anywhere (services, background jobs, scripts).
"""

import asyncio
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.utils.datetime import utcnow

# ----------------------------------------------------------------- passwords

# Argon2id with pwdlib's recommended parameters (64 MB memory, 3 iterations).
# Deliberately slow (~75 ms) and memory-hungry, so offline guessing of a leaked
# hash is expensive, especially on GPUs.
_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed: str) -> tuple[bool, str | None]:
    """Return (is_valid, new_hash_or_None).

    `new_hash` is set when the stored hash uses outdated parameters: the caller
    should save it, so hashes upgrade silently as users log in.
    """
    return _password_hash.verify_and_update(password, hashed)


# The async wrappers run the CPU-heavy hashing in a worker thread. Calling the sync
# versions directly inside an `async def` endpoint would block the event loop, and
# with it *every* other request, for the whole ~75 ms.
async def hash_password_async(password: str) -> str:
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, hashed: str) -> tuple[bool, str | None]:
    return await asyncio.to_thread(verify_password, password, hashed)


# Used when a login names an email that doesn't exist: we still run one verification
# so that "unknown email" and "wrong password" take the same time. Otherwise an
# attacker could tell registered emails apart just by measuring response times.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


async def burn_password_check(password: str) -> None:
    await verify_password_async(password, _DUMMY_HASH)


# ----------------------------------------------------------------- access tokens

ACCESS_TOKEN_TYPE = "access"


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    token_id: str  # `jti`: unique per token; lets us blacklist or trace one token later


def create_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    """Return (signed JWT, lifetime in seconds)."""
    now = utcnow()
    lifetime = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    claims = {
        "sub": str(user_id),  # subject: who the token is about
        "iat": now,  # issued at
        "exp": now + lifetime,  # expiry, checked by jwt.decode
        "jti": uuid.uuid4().hex,  # unique token id
        "type": ACCESS_TOKEN_TYPE,  # stops other kinds of tokens being used as access tokens
    }
    token = jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> AccessTokenClaims:
    """Verify signature, expiry and type. Raises UnauthorizedError on any problem."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            # An explicit allow-list. Never let the token's own header choose the
            # algorithm: that is how "alg": "none" and algorithm-confusion attacks work.
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "jti", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        # A distinct code tells the client "refresh and retry" rather than "log in".
        raise UnauthorizedError("Access token has expired.", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid access token.", code="invalid_token") from exc

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise UnauthorizedError("Invalid access token.", code="invalid_token")
    try:
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Invalid access token.", code="invalid_token") from exc
    return AccessTokenClaims(user_id=user_id, token_id=str(payload["jti"]))


# ----------------------------------------------------------------- refresh tokens


def generate_refresh_token() -> str:
    """48 random bytes → 64 URL-safe characters (384 bits: unguessable)."""
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """SHA-256 hex digest. Only this is stored in the database.

    A fast hash is fine here, unlike for passwords: the token is 384 random bits,
    so there is nothing to guess even with unlimited fast attempts.
    """
    return hashlib.sha256(token.encode()).hexdigest()

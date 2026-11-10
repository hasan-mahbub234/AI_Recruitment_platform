"""Authentication business logic: register, login, refresh (rotation), logout.

Services own the transaction: they decide when to commit or roll back.
"""

import logging
import uuid
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import (
    burn_password_check,
    create_access_token,
    generate_refresh_token,
    hash_password_async,
    hash_token,
    verify_password_async,
)
from app.modules.auth.models import RefreshToken
from app.modules.auth.repository import RefreshTokenRepository
from app.modules.auth.schemas import TokenPair
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate
from app.utils.datetime import utcnow

logger = logging.getLogger(__name__)

# Same message for "no such email" and "wrong password": never reveal which one.
_INVALID_CREDENTIALS = "Incorrect email or password."
_MAX_PASSWORD_LENGTH = 128


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

    # ------------------------------------------------------------ register

    async def register(self, data: UserCreate) -> User:
        if await self.users.get_by_email(data.email):
            raise ConflictError("An account with this email already exists.", code="email_taken")

        user = User(
            full_name=data.full_name,
            email=data.email,
            hashed_password=await hash_password_async(data.password.get_secret_value()),
        )
        try:
            await self.users.add(user)
            await self.session.commit()
        except IntegrityError as exc:
            # Two registrations for the same email at the same moment: both passed the
            # check above, and the DB's UNIQUE constraint stopped the second one.
            await self.session.rollback()
            raise ConflictError(
                "An account with this email already exists.", code="email_taken"
            ) from exc
        logger.info("User registered", extra={"user_id": str(user.id)})
        return user

    # ------------------------------------------------------------ login

    async def login(
        self, email: str, password: str, *, user_agent: str | None, ip: str | None
    ) -> TokenPair:
        if len(password) > _MAX_PASSWORD_LENGTH:
            # Login comes from a form, not a schema, so cap here: never hash huge input.
            raise UnauthorizedError(_INVALID_CREDENTIALS, code="invalid_credentials")

        user = await self.users.get_by_email(email.strip())
        if user is None:
            await burn_password_check(password)  # equal timing for unknown emails
            raise UnauthorizedError(_INVALID_CREDENTIALS, code="invalid_credentials")

        valid, upgraded_hash = await verify_password_async(password, user.hashed_password)
        if not valid:
            logger.info("Failed login", extra={"user_id": str(user.id)})
            raise UnauthorizedError(_INVALID_CREDENTIALS, code="invalid_credentials")
        if not user.is_active:
            # Only revealed to someone who knows the correct password.
            raise ForbiddenError("This account has been deactivated.", code="account_disabled")
        if upgraded_hash:
            user.hashed_password = upgraded_hash

        pair, _ = await self._issue_tokens(user.id, uuid.uuid4(), user_agent=user_agent, ip=ip)
        await self.session.commit()
        logger.info("User logged in", extra={"user_id": str(user.id)})
        return pair

    # ------------------------------------------------------------ refresh (rotation)

    async def refresh(self, raw_token: str, *, user_agent: str | None, ip: str | None) -> TokenPair:
        now = utcnow()
        token = await self.tokens.get_by_hash_for_update(hash_token(raw_token))
        if token is None:
            raise UnauthorizedError("Invalid refresh token.", code="invalid_refresh_token")

        # Plain values first: they stay readable even if the session rolls back.
        token_id, user_id, family_id = token.id, token.user_id, token.family_id

        if token.revoked_at is not None:
            # REUSE: this token was already rotated or revoked, yet someone presents it.
            # Either an attacker copied it or the real user is replaying an old one; we
            # can't tell which, so end that whole login session for everyone.
            await self.tokens.revoke_family(family_id, now)
            await self.session.commit()
            logger.warning(
                "Refresh token reuse detected; session revoked",
                extra={"user_id": str(user_id), "family_id": str(family_id)},
            )
            raise UnauthorizedError("Invalid refresh token.", code="invalid_refresh_token")

        if token.expires_at <= now:
            raise UnauthorizedError("Refresh token has expired.", code="invalid_refresh_token")

        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            await self.tokens.revoke_family(family_id, now)
            await self.session.commit()
            raise UnauthorizedError("Invalid refresh token.", code="invalid_refresh_token")

        pair, new_token_id = await self._issue_tokens(
            user_id, family_id, user_agent=user_agent, ip=ip
        )
        token.revoked_at = now
        token.replaced_by_id = new_token_id
        await self.session.commit()
        logger.info("Refresh token rotated", extra={"user_id": str(user_id), "old": str(token_id)})
        return pair

    # ------------------------------------------------------------ logout

    async def logout(self, raw_token: str) -> None:
        """End this device's session. Always succeeds, so it reveals nothing about
        whether the token was valid (and calling it twice is harmless)."""
        token = await self.tokens.get_by_hash_for_update(hash_token(raw_token))
        if token is not None:
            await self.tokens.revoke_family(token.family_id, utcnow())
        await self.session.commit()

    # ------------------------------------------------------------ helpers

    async def _issue_tokens(
        self,
        user_id: uuid.UUID,
        family_id: uuid.UUID,
        *,
        user_agent: str | None,
        ip: str | None,
    ) -> tuple[TokenPair, uuid.UUID]:
        raw_refresh = generate_refresh_token()
        row = RefreshToken(
            user_id=user_id,
            token_hash=hash_token(raw_refresh),  # only the hash is stored
            family_id=family_id,
            expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            user_agent=user_agent[:255] if user_agent else None,
            ip_address=ip[:45] if ip else None,
        )
        await self.tokens.add(row)
        access_token, expires_in = create_access_token(user_id)
        pair = TokenPair(
            access_token=access_token, refresh_token=raw_refresh, expires_in=expires_in
        )
        return pair, row.id

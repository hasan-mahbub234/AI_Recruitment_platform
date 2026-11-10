"""Business logic for a user managing their own account."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError
from app.core.security import hash_password_async, verify_password_async
from app.modules.auth.repository import RefreshTokenRepository
from app.modules.users.models import User
from app.modules.users.schemas import UserPasswordUpdate, UserUpdate
from app.utils.datetime import utcnow

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tokens = RefreshTokenRepository(session)

    async def update_me(self, user: User, data: UserUpdate) -> User:
        # exclude_unset: apply only the fields the client actually sent.
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(user, field, value)
        await self.session.commit()
        return user

    async def change_password(self, user: User, data: UserPasswordUpdate) -> None:
        valid, _ = await verify_password_async(
            data.current_password.get_secret_value(), user.hashed_password
        )
        if not valid:
            # 400, not 401: the caller *is* authenticated; this field is just wrong.
            raise BadRequestError("Current password is incorrect.", code="invalid_password")

        user.hashed_password = await hash_password_async(data.new_password.get_secret_value())
        # Log out every device: if the password changed because it leaked, any
        # session the attacker opened must end too.
        await self.tokens.revoke_all_for_user(user.id, utcnow())
        await self.session.commit()
        logger.info("Password changed; all sessions revoked", extra={"user_id": str(user.id)})

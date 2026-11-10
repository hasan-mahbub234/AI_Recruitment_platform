"""Database access for users. Queries only: no business rules, never commits."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        # Emails are stored lowercase (schemas normalize them), so lowercase the
        # lookup too; this also covers callers that didn't go through a schema.
        result = await self.session.execute(select(User).where(User.email == email.lower()))
        return result.scalar_one_or_none()

    async def add(self, user: User) -> User:
        """Stage a new user and flush.

        `flush` sends the INSERT inside the current transaction without committing:
        a duplicate email raises IntegrityError *here*, where the service can handle
        it, and DB defaults (`created_at`) come back via RETURNING.
        """
        self.session.add(user)
        await self.session.flush()
        return user

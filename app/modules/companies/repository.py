"""Database access for companies and memberships. Queries only: never commits.

Every query on company-owned data takes a `company_id`, which is the tenant boundary.
"""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.common.enums import CompanyRole, MembershipStatus
from app.modules.companies.models import Company, CompanyMembership


class CompanyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ---------------------------------------------------------- companies

    async def get_by_id(self, company_id: uuid.UUID) -> Company | None:
        return await self.session.get(Company, company_id)

    async def taken_slugs(self, base: str) -> set[str]:
        """`base` itself plus every `base-<suffix>` already in use."""
        result = await self.session.execute(
            select(Company.slug).where(or_(Company.slug == base, Company.slug.like(f"{base}-%")))
        )
        return set(result.scalars())

    async def add(self, company: Company) -> Company:
        self.session.add(company)
        await self.session.flush()
        return company

    async def list_for_user(self, user_id: uuid.UUID) -> list[tuple[Company, CompanyRole]]:
        """Companies where the user has an *active* membership, with their role."""
        result = await self.session.execute(
            select(Company, CompanyMembership.role)
            .join(CompanyMembership, CompanyMembership.company_id == Company.id)
            .where(
                CompanyMembership.user_id == user_id,
                CompanyMembership.status == MembershipStatus.ACTIVE,
            )
            .order_by(Company.name)
        )
        return [(company, role) for company, role in result.all()]

    # ---------------------------------------------------------- memberships

    async def get_membership(
        self, company_id: uuid.UUID, user_id: uuid.UUID
    ) -> CompanyMembership | None:
        """One user's membership in one company, with `company` and `user` loaded.

        Loading them in the same query matters in async code: touching an unloaded
        relationship later would try a hidden query and fail (MissingGreenlet).
        """
        result = await self.session.execute(
            select(CompanyMembership)
            .options(joinedload(CompanyMembership.company), joinedload(CompanyMembership.user))
            .where(
                CompanyMembership.company_id == company_id,
                CompanyMembership.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_members(
        self, company_id: uuid.UUID, *, limit: int, offset: int
    ) -> tuple[list[CompanyMembership], int]:
        total = await self.session.scalar(
            select(func.count())
            .select_from(CompanyMembership)
            .where(CompanyMembership.company_id == company_id)
        )
        result = await self.session.execute(
            select(CompanyMembership)
            .options(selectinload(CompanyMembership.user))
            .where(CompanyMembership.company_id == company_id)
            .order_by(CompanyMembership.created_at, CompanyMembership.id)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars()), total or 0

    async def lock_active_owner_ids(self, company_id: uuid.UUID) -> list[uuid.UUID]:
        """User ids of the company's active owners, with their rows locked (FOR UPDATE).

        Prevents a race where two owners demote each other at the same moment: each
        would see "2 owners, fine", and the company would end up with none. With the
        lock, the second request waits and then sees the first one's change.
        """
        result = await self.session.execute(
            select(CompanyMembership.user_id)
            .where(
                CompanyMembership.company_id == company_id,
                CompanyMembership.role == CompanyRole.OWNER,
                CompanyMembership.status == MembershipStatus.ACTIVE,
            )
            .with_for_update()
        )
        return list(result.scalars())

    async def add_membership(self, membership: CompanyMembership) -> CompanyMembership:
        self.session.add(membership)
        await self.session.flush()
        return membership

    async def delete_membership(self, membership: CompanyMembership) -> None:
        await self.session.delete(membership)
        await self.session.flush()

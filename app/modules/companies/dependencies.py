"""Tenant isolation + permission check for every `/companies/{company_id}/...` endpoint."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.common.enums import CompanyRole, CompanyStatus, MembershipStatus
from app.common.permissions import Permission, has_permission
from app.core.dependencies import DbSession
from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.companies.models import Company, CompanyMembership
from app.modules.companies.repository import CompanyRepository
from app.modules.users.models import User


@dataclass(frozen=True, slots=True)
class CompanyContext:
    """Who is acting, in which company, with which membership. Passed to services."""

    user: User
    company: Company
    membership: CompanyMembership

    @property
    def role(self) -> CompanyRole:
        return self.membership.role

    def can(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)


def require_company_permission(
    permission: Permission,
) -> Callable[..., Awaitable[CompanyContext]]:
    """Build a dependency that admits only active members holding `permission`.

    - Not an active member (or no such company) → 404. A user from another company
      can't even learn that this company id exists.
    - Company suspended by the platform → 403.
    - Member without the permission → 403.

    The platform super admin gets no bypass here: they manage companies through
    /admin endpoints, not by reading a tenant's data.
    """

    async def dependency(company_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CompanyContext:
        membership = await CompanyRepository(db).get_membership(company_id, user.id)
        if membership is None or membership.status != MembershipStatus.ACTIVE:
            raise NotFoundError("Company not found.", code="not_found")
        if membership.company.status == CompanyStatus.SUSPENDED:
            raise ForbiddenError("This company has been suspended.", code="company_suspended")
        if not has_permission(membership.role, permission):
            raise ForbiddenError()
        return CompanyContext(user=user, company=membership.company, membership=membership)

    return dependency

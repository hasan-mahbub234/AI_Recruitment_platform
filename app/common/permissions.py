"""Role-based access control: the single source of truth for what each company role may do.

Endpoints ask for a *permission* ("members:manage"), never for a role ("is admin?").
Changing what a role can do is then a one-line edit here, not a hunt through routers.

Rules that depend on *who the target is* (e.g. only owners manage owners, the last
owner can't leave) are not permissions; they live in the company service.
"""

from enum import StrEnum
from types import MappingProxyType

from app.common.enums import CompanyRole


class Permission(StrEnum):
    COMPANY_READ = "company:read"
    COMPANY_UPDATE = "company:update"
    MEMBERS_READ = "members:read"
    MEMBERS_MANAGE = "members:manage"
    # Used from Milestone 2 (jobs); defined now so the role matrix is complete.
    JOBS_READ = "jobs:read"
    JOBS_MANAGE = "jobs:manage"


_ALL = frozenset(Permission)

# MappingProxyType + frozenset: read-only at runtime, so no code can grant a role
# extra permissions by accident (e.g. ROLE_PERMISSIONS[role].add(...)).
ROLE_PERMISSIONS: MappingProxyType[CompanyRole, frozenset[Permission]] = MappingProxyType(
    {
        CompanyRole.OWNER: _ALL,
        CompanyRole.ADMIN: _ALL,  # differs from owner only in service rules (managing owners)
        CompanyRole.RECRUITER: frozenset(
            {
                Permission.COMPANY_READ,
                Permission.MEMBERS_READ,
                Permission.JOBS_READ,
                Permission.JOBS_MANAGE,
            }
        ),
        CompanyRole.HIRING_MANAGER: frozenset(
            {Permission.COMPANY_READ, Permission.MEMBERS_READ, Permission.JOBS_READ}
        ),
        CompanyRole.INTERVIEWER: frozenset({Permission.COMPANY_READ, Permission.JOBS_READ}),
    }
)

# Fail at import time if a new role is added to the enum but forgotten here.
assert set(ROLE_PERMISSIONS) == set(CompanyRole), "every CompanyRole needs a permission set"


def has_permission(role: CompanyRole, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())

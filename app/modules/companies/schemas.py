"""API shapes for companies and their members.

Business rules (who may grant which role, last-owner protection, ...) are *not*
here: they depend on who is asking, which only the service knows (Step 5).
Schemas check the shape of one request in isolation.
"""

import uuid
from datetime import datetime
from typing import ClassVar, Literal

from app.common.enums import CompanyRole, CompanyStatus, MembershipStatus
from app.common.schemas import (
    CompanyName,
    NormalizedEmail,
    PatchModel,
    RequestModel,
    ResponseModel,
    Slug,
    WebsiteUrl,
)
from app.modules.users.schemas import UserSummary

# ---------------------------------------------------------------- companies


class CompanyCreate(RequestModel):
    """POST /companies. The creator automatically becomes the owner (Step 5)."""

    model_config = RequestModel.model_config | {
        "json_schema_extra": {
            "examples": [
                {"name": "Acme Inc", "email": "hr@acme.example", "website": "https://acme.example"}
            ]
        }
    }

    name: CompanyName
    email: NormalizedEmail
    website: WebsiteUrl | None = None
    # Optional: generated from `name` when omitted (see app/utils/slug.py).
    slug: Slug | None = None


class CompanyUpdate(PatchModel):
    """PATCH /companies/{id}.

    `slug` is not editable: it is used in links and integrations, so it must stay
    stable. `status` is not editable here either: suspending a company is a
    platform-admin action with its own endpoint (CompanyStatusUpdate).
    """

    non_nullable_fields: ClassVar[tuple[str, ...]] = ("name", "email")

    name: CompanyName | None = None
    email: NormalizedEmail | None = None
    website: WebsiteUrl | None = None  # null is allowed here: it clears the website


class CompanyStatusUpdate(RequestModel):
    """PATCH /admin/companies/{id}/status (platform super admin only)."""

    status: CompanyStatus


class CompanyResponse(ResponseModel):
    id: uuid.UUID
    name: str
    slug: str
    email: str
    website: str | None
    status: CompanyStatus
    created_at: datetime


class MyCompanyResponse(CompanyResponse):
    """One entry of GET /companies: a company I belong to, plus my role in it."""

    my_role: CompanyRole


# ---------------------------------------------------------------- members


class MembershipCreate(RequestModel):
    """POST /companies/{id}/members: add an existing user by email.

    Choosing `owner` passes this schema; whether *the caller* may grant it is a
    business rule checked in the service.
    """

    email: NormalizedEmail
    role: CompanyRole


class MembershipUpdate(PatchModel):
    """PATCH /companies/{id}/members/{user_id}: change role and/or status.

    `invited` can't be set by hand: only the invitation flow puts a member in that
    state. Admins can suspend a member or reactivate one.
    """

    non_nullable_fields: ClassVar[tuple[str, ...]] = ("role", "status")

    role: CompanyRole | None = None
    status: Literal[MembershipStatus.ACTIVE, MembershipStatus.SUSPENDED] | None = None


class MemberResponse(ResponseModel):
    """One member of a company. Built from a CompanyMembership row with its `user` loaded."""

    user: UserSummary
    role: CompanyRole
    status: MembershipStatus
    joined_at: datetime | None

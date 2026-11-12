"""HTTP layer for companies and members, plus the super admin's company endpoint."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.common.pagination import Page, PageParamsDep
from app.common.permissions import Permission
from app.core.dependencies import DbSession
from app.modules.auth.dependencies import CurrentSuperuser, CurrentUser
from app.modules.companies.dependencies import CompanyContext, require_company_permission
from app.modules.companies.schemas import (
    CompanyCreate,
    CompanyResponse,
    CompanyStatusUpdate,
    CompanyUpdate,
    MemberResponse,
    MembershipCreate,
    MembershipUpdate,
    MyCompanyResponse,
)
from app.modules.companies.service import CompanyService

router = APIRouter(prefix="/companies", tags=["Companies"])
admin_router = APIRouter(prefix="/admin/companies", tags=["Platform admin"])


def get_company_service(db: DbSession) -> CompanyService:
    return CompanyService(db)


ServiceDep = Annotated[CompanyService, Depends(get_company_service)]


# One alias per permission: `ctx: CanUpdateCompany` reads as the rule it enforces.
CanReadCompany = Annotated[
    CompanyContext, Depends(require_company_permission(Permission.COMPANY_READ))
]
CanUpdateCompany = Annotated[
    CompanyContext, Depends(require_company_permission(Permission.COMPANY_UPDATE))
]
CanReadMembers = Annotated[
    CompanyContext, Depends(require_company_permission(Permission.MEMBERS_READ))
]
CanManageMembers = Annotated[
    CompanyContext, Depends(require_company_permission(Permission.MEMBERS_MANAGE))
]


# ---------------------------------------------------------------- companies


@router.get("", response_model=list[MyCompanyResponse])
async def list_my_companies(user: CurrentUser, service: ServiceDep):
    return await service.list_my_companies(user)


@router.post("", response_model=MyCompanyResponse, status_code=status.HTTP_201_CREATED)
async def create_company(data: CompanyCreate, user: CurrentUser, service: ServiceDep):
    return await service.create_company(user, data)


@router.get("/{company_id}", response_model=MyCompanyResponse)
async def get_company(ctx: CanReadCompany):
    return MyCompanyResponse(
        **CompanyResponse.model_validate(ctx.company).model_dump(), my_role=ctx.role
    )


@router.patch("/{company_id}", response_model=MyCompanyResponse)
async def update_company(data: CompanyUpdate, ctx: CanUpdateCompany, service: ServiceDep):
    return await service.update_company(ctx, data)


# ---------------------------------------------------------------- members


@router.get("/{company_id}/members", response_model=Page[MemberResponse])
async def list_members(ctx: CanReadMembers, page: PageParamsDep, service: ServiceDep):
    return await service.list_members(ctx, page)


@router.post(
    "/{company_id}/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED
)
async def add_member(data: MembershipCreate, ctx: CanManageMembers, service: ServiceDep):
    return await service.add_member(ctx, data)


@router.patch("/{company_id}/members/{user_id}", response_model=MemberResponse)
async def update_member(
    user_id: uuid.UUID,
    data: MembershipUpdate,
    ctx: CanManageMembers,
    service: ServiceDep,
):
    return await service.update_member(ctx, user_id, data)


@router.delete("/{company_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user_id: uuid.UUID,
    # Any active member may call this to *leave*; removing someone else needs
    # members:manage, which the service checks.
    ctx: CanReadCompany,
    service: ServiceDep,
) -> None:
    await service.remove_member(ctx, user_id)


# ---------------------------------------------------------------- platform admin


@admin_router.patch("/{company_id}/status", response_model=CompanyResponse)
async def set_company_status(
    company_id: uuid.UUID,
    data: CompanyStatusUpdate,
    _: CurrentSuperuser,
    service: ServiceDep,
):
    return await service.set_company_status(company_id, data.status)

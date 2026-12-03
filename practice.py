import logging
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import CompanyRole, CompanyStatus, MembershipStatus
from app.common.pagination import Page, PageParams
from app.common.permissions import Permission
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.companies.dependencies import CompanyContext
from app.modules.companies.models import Company, CompanyMembership
from app.modules.companies.repository import CompanyRepository
from app.modules.companies.schemas import (
    CompanyCreate,
    CompanyResponse,
    CompanyUpdate,
    MemberResponse,
    MembershipCreate,
    MembershipUpdate,
    MyCompanyResponse,
)
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.utils.datetime import utcnow
from app.utils.slug import slugify

logger = logging.getLogger(__name__)

# Maps DB unique constraints to client-facing messages (constraint names come from
# the naming convention in app/database/base.py).
_UNIQUE_MESSAGES = {
    "uq_companies_name": ("company_name_taken", "A company with this name already exists."),
    "uq_companies_email": ("company_email_taken", "A company with this email already exists."),
    "uq_companies_slug": ("company_slug_taken", "This slug is already in use."),
    "uq_company_memberships_user_id_company_id": (
        "already_member",
        "This user is already a member of the company.",
    ),
}

def _conflict_from(exc: IntegrityError) -> ConflictError:
    text = str(exc.orig)
    for constraint, (code, message) in _UNIQUE_MESSAGES.items():
        if constraint in text:
            return ConflictError(message, code=code)
    return ConflictError

def _my_company(company: Company, role: CompanyRole) -> MyCompanyResponse:
    return MyCompanyResponse(**CompanyResponse.model_validate(company).model_dump(), my_role=role)


class CompanyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.companies = CompanyRepository(session)
        self.users = UserRepository(session)


    async def list_my_companies(self, user: User) -> list[MyCompanyResponse]:
        rows = await self.companies.list_for_user(user.id) 
        return [_my_company(company, role) for company, role in rows]

    async def create_company(self, user: User, data: CompanyCreate) -> MyCompanyResponse:
        slug = data.slug or await self._free_slug(slugify(data.name))
        company = Company(name = data.name, email = data.email, website = data.website, slug = data.slug)

        try:
            await self.companies.add(company)
            await self.companies.add_membership(CompanyMembership(
                user_id = user.id,
                company_id = company.id,
                role = CompanyRole.OWNER,
                status = MembershipStatus.ACTIVE,
                joined_at = utcnow()
            ))

            await self.session.commit()

        except IntegrityError as exc:
            await self.session.rollback()
            raise _conflict_from(exc) from exc
        logger.info('Company Created', extra={'company_id': str(company.id)})
        return _my_company(company, CompanyRole.OWNER)

    async def update_company(self, ctx: CompanyContext, data: CompanyUpdate) -> MyCompanyResponse:
        company = ctx.company
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(company, field, value)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise _conflict_from(exc) from exc
        return _my_company(company, ctx.role)

    async def set_company_status(self, company_id: uuid.UUID, status: CompanyStatus) -> Company:
        company = await self.companies.get_by_id(company_id)
        if company is None:
            raise NotFoundError('Company not found.')
        company.status = status
        await self.session.commit()
        logger.warning('Company status changed', extra={'company_id': str(company_id), 'status': status})
        return company

    async def list_members(self, ctx: CompanyContext, page: PageParams) -> Page[MemberResponse]:
        rows, total = await self.companies.list_members(
            ctx.company.id, limit=page.limit, offset=page.offset
        )

        return Page[MemberResponse](
            items= [MemberResponse.model_validate(m) for m in rows],
            total=total,
            limit=page.limit,
            offset=page.offset,
        )

    async def add_member(self, ctx: CompanyContext, data: MembershipCreate) -> MemberResponse:
        if data.role == CompanyRole.OWNER:
            self._require_owner(ctx, 'Only an owner can add another owner.')

        target = await self.users.get_by_email(data.email)
        if target is None:
            raise NotFoundError('No user with this email address.', code='user_not_found')
        company_id, target_id = ctx.company.id, target.id
        try:
            await self.companies.add_membership(
                CompanyMembership(
                    user_id = target_id,
                    company_id = company_id,
                    role= data.role, 
                    status = MembershipStatus.ACTIVE,
                    joined_at = utcnow()
                )
            )
            await self.session.commit()

        except IntegrityError as exc:
            await self.session.rollback()
            raise _conflict_from(exc) from exc
        return await self._member(company_id, target_id)






"""Race conditions. These need real commits on separate DB connections, so they
don't use the rolled-back `db_session`; they clean up their own rows instead."""

import asyncio
import uuid

import httpx
import pytest
from sqlalchemy import text

from app.common.enums import CompanyRole
from app.core.exceptions import ConflictError
from app.database.session import AsyncSessionLocal, engine
from app.main import create_app
from app.modules.companies.dependencies import CompanyContext
from app.modules.companies.models import Company, CompanyMembership
from app.modules.companies.repository import CompanyRepository
from app.modules.companies.schemas import MembershipUpdate
from app.modules.companies.service import CompanyService
from app.modules.users.models import User
from tests.conftest import PASSWORD

pytestmark = pytest.mark.committed


@pytest.fixture
async def domain():
    """A unique email domain per test; everything created under it is deleted after."""
    d = f"race-{uuid.uuid4().hex[:8]}.example.com"
    yield d
    async with AsyncSessionLocal() as s:
        await s.execute(text("delete from companies where email like :d"), {"d": f"%@{d}"})
        await s.execute(text("delete from users where email like :d"), {"d": f"%@{d}"})
        await s.commit()
    await engine.dispose()


async def test_simultaneous_refresh_with_same_token_has_one_winner(domain):
    app = create_app()  # real get_db: every request gets its own connection
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:
        email = f"ann@{domain}"
        await c.post(
            "/auth/register", json={"full_name": "Ann", "email": email, "password": PASSWORD}
        )
        for _ in range(3):
            login = await c.post("/auth/login", data={"username": email, "password": PASSWORD})
            token = login.json()["refresh_token"]
            results = await asyncio.gather(
                *[c.post("/auth/refresh", json={"refresh_token": token}) for _ in range(2)]
            )
            assert sorted(r.status_code for r in results) == [200, 401]


async def test_owners_demoting_each_other_keep_one_owner(domain):
    async with AsyncSessionLocal() as s:
        a = User(full_name="A", email=f"a@{domain}", hashed_password="x")
        b = User(full_name="B", email=f"b@{domain}", hashed_password="x")
        company = Company(name=f"Race {domain}", slug=domain.split(".")[0], email=f"co@{domain}")
        s.add_all([a, b, company])
        await s.flush()
        s.add_all(
            [
                CompanyMembership(user_id=a.id, company_id=company.id, role=CompanyRole.OWNER),
                CompanyMembership(user_id=b.id, company_id=company.id, role=CompanyRole.OWNER),
            ]
        )
        await s.commit()
        a_id, b_id, company_id = a.id, b.id, company.id

    both_checked = asyncio.Barrier(2)

    async def demote(actor_id: uuid.UUID, target_id: uuid.UUID) -> str:
        async with AsyncSessionLocal() as s:
            # Like the request dependency: both see two owners before either writes.
            m = await CompanyRepository(s).get_membership(company_id, actor_id)
            ctx = CompanyContext(user=m.user, company=m.company, membership=m)
            await both_checked.wait()
            try:
                await CompanyService(s).update_member(
                    ctx, target_id, MembershipUpdate(role=CompanyRole.ADMIN)
                )
                return "ok"
            except ConflictError as exc:
                await s.rollback()
                return exc.code

    results = await asyncio.gather(demote(a_id, b_id), demote(b_id, a_id))
    assert sorted(results) == ["last_owner", "ok"]

    async with AsyncSessionLocal() as s:
        owners = await s.scalar(
            text(
                "select count(*) from company_memberships "
                "where company_id = :c and role = 'owner' and status = 'active'"
            ),
            {"c": company_id},
        )
    assert owners == 1

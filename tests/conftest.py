"""Shared test fixtures.

Safety first: the test run points DATABASE_URL at TEST_DATABASE_URL *before* any
app module is imported, so no code path can touch the development database.

Isolation: every test runs inside one outer transaction that is rolled back at the
end. Service `commit()` calls become SAVEPOINT releases inside it
(`join_transaction_mode="create_savepoint"`), so services behave normally and
nothing is ever really written.
"""

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import urlparse

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- 1. point at the test DB

_env = {**dotenv_values(ROOT / ".env"), **os.environ}
TEST_DATABASE_URL = _env.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("Set TEST_DATABASE_URL (a separate database) before running tests.")
if TEST_DATABASE_URL == _env.get("DATABASE_URL") or not urlparse(TEST_DATABASE_URL).path.endswith(
    "_test"
):
    raise RuntimeError("TEST_DATABASE_URL must be a separate database whose name ends in '_test'.")

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["DEBUG_MODE"] = "False"  # no SQL echo; production-like error handling
os.environ.setdefault("LOG_LEVEL", "WARNING")

# App imports only after the environment is set.
import httpx  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core.dependencies import get_db  # noqa: E402
from app.main import create_app  # noqa: E402

# ---------------------------------------------------------------- 2. schema via migrations


def alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    """Build the test schema with the real migrations (not create_all).

    This way every test run also proves the migrations work on an empty database.
    Runs synchronously, before any event loop exists (Alembic's env.py uses asyncio.run).
    """
    command.upgrade(alembic_config(), "head")
    yield


# ---------------------------------------------------------------- 3. per-test isolation


@pytest.fixture(scope="session")
async def engine():
    # NullPool: no connections kept between tests, so nothing leaks across them.
    eng = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    yield eng
    await eng.dispose()


@pytest.fixture
async def db_session(engine) -> AsyncIterator[AsyncSession]:
    async with engine.connect() as connection:
        outer = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()  # throw away everything the test did


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client calling the app in-process; all requests share the test's session."""
    app = create_app()

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:
        yield c


# ---------------------------------------------------------------- 4. helpers

PASSWORD = "correct-horse-battery"


class Api:
    """Small helpers so tests read like the business scenario they check."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.c = client

    async def register(self, name: str, password: str = PASSWORD) -> dict:
        email = f"{name}-{uuid.uuid4().hex[:6]}@example.com"
        r = await self.c.post(
            "/auth/register", json={"full_name": name.title(), "email": email, "password": password}
        )
        assert r.status_code == 201, r.text
        return r.json()

    async def login(self, email: str, password: str = PASSWORD) -> dict:
        r = await self.c.post("/auth/login", data={"username": email, "password": password})
        assert r.status_code == 200, r.text
        return r.json()

    async def user(self, name: str) -> "TestUser":
        info = await self.register(name)
        tokens = await self.login(info["email"])
        return TestUser(info["id"], info["email"], tokens)

    async def company(self, owner: "TestUser", name: str | None = None) -> dict:
        name = name or f"Company {uuid.uuid4().hex[:6]}"
        email = f"hr-{uuid.uuid4().hex[:6]}@example.com"
        r = await self.c.post(
            "/companies", json={"name": name, "email": email}, headers=owner.headers
        )
        assert r.status_code == 201, r.text
        return r.json()

    async def add_member(self, company_id: str, actor: "TestUser", member: "TestUser", role: str):
        r = await self.c.post(
            f"/companies/{company_id}/members",
            json={"email": member.email, "role": role},
            headers=actor.headers,
        )
        assert r.status_code == 201, r.text
        return r.json()


class TestUser:
    __test__ = False  # not a test class, despite the name

    def __init__(self, id: str, email: str, tokens: dict) -> None:
        self.id, self.email, self.tokens = id, email, tokens

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens['access_token']}"}


@pytest.fixture
def api(client: httpx.AsyncClient) -> Api:
    return Api(client)


def assert_error(response: httpx.Response, status: int, code: str | None = None) -> dict:
    """Every error must use the standard shape from app/core/exceptions.py."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert {"code", "message", "details", "request_id"} <= set(body["error"])
    if code:
        assert body["error"]["code"] == code, body
    return body["error"]

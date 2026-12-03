# Checkpoint: Step 6, Tests

**Commits:** `4ec0cbb` (migration fix) + `f191f72` (tests) · also yours: `4b86112` · **Run:** `.venv/bin/pytest` (134 tests) · **Next:** Step 7, Docker, docs and close-out

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `app/modules/companies/dependencies.py` | updated (yours, `4b86112`) | `require_company_permission()`: `NotFoundError(..., code="not_found")` |
| 2 | `migrations/versions/215e8952f496_…py` | updated | new `_rename_constraint_if_exists()`; `upgrade()` step 1 + FK drop and `downgrade()` step 1 use it |
| 3 | `pyproject.toml` | updated | `[tool.ruff]` excludes `practice.py`; new `[tool.pytest.ini_options]` and `[tool.coverage.*]` |
| 4 | `.env` (not in git) | updated | added `TEST_DATABASE_URL` → new database `interview_test` |
| 5 | `tests/__init__.py`, `tests/unit/__init__.py`, `tests/integration/__init__.py` | new | |
| 6 | `tests/conftest.py` | updated | whole file written (was empty) |
| 7 | `tests/unit/test_security.py` | new | |
| 8 | `tests/unit/test_permissions.py` | new | |
| 9 | `tests/unit/test_slug.py` | new | |
| 10 | `tests/unit/test_schemas.py` | new | |
| 11 | `tests/integration/test_platform.py` | new | |
| 12 | `tests/integration/test_auth.py` | new | |
| 13 | `tests/integration/test_users.py` | new | |
| 14 | `tests/integration/test_companies.py` | new | |
| 15 | `tests/integration/test_concurrency.py` | new | |

---

## History

### Step 5: Companies, RBAC and tenant isolation (`d937fd7`)

| # | File | Status | Where the change is |
|

### Step 4: Security, auth and users (`87b706e`)

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `app/utils/datetime.py` | new | |
| 2 | `app/core/security.py` | new | |
| 3 | `app/modules/users/repository.py` | new | |
| 4 | `app/modules/auth/repository.py` | new | |
| 5 | `app/modules/auth/service.py` | new | |
| 6 | `app/modules/auth/dependencies.py` | new | |
| 7 | `app/modules/auth/router.py` | new | |
| 8 | `app/modules/users/service.py` | new | |
| 9 | `app/modules/users/router.py` | new | |
| 10 | `app/main.py` | updated | imports: `import app.database.init_db` + auth/users routers; `build_api_router()`: includes them |

### Step 3: Schemas (`719f25e`)

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `app/common/schemas.py` | new | |
| 2 | `app/utils/slug.py` | new | |
| 3 | `app/modules/users/schemas.py` | updated | whole file rewritten: `company_id` removed, `UserSummary` added, `UserWithCompanyResponse` removed |
| 4 | `app/modules/companies/schemas.py` | updated | whole file rewritten: added `slug`/`status`, membership schemas, `MyCompanyResponse` |
| 5 | `app/modules/auth/schemas.py` | new | |

### Step 2: Data model and migration (`69db0ae`)

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `app/common/enums.py` | new | |
| 2 | `app/database/base.py` | updated | `NAMING_CONVENTION["uq"]` uses all columns; `TimestampMixin.__mapper_args__` eager defaults; new `enum_column()` |
| 3 | `app/modules/users/models.py` | updated | `User`: removed `company_id`; added flags, timestamps, `memberships` |
| 4 | `app/modules/companies/models.py` | updated | `Company`: added `slug`, `status`, timestamps; new class `CompanyMembership` |
| 5 | `app/modules/auth/models.py` | new | |
| 6 | `app/database/init_db.py` | updated | imports + `__all__`: added `CompanyMembership`, `RefreshToken` |
| 7 | `migrations/versions/215e8952f496_…py` | new | |

### Step 1 fix, yours (`806c786`)

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `app/core/dependencies.py` | updated | `get_db()`: catches `BaseException` + `finally` rollback |
| 2 | `app/common/responses.py` | updated | import spacing |

### Step 1: Core infrastructure (`73e79fb`)

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `pyproject.toml` | new | |
| 2 | `app/core/config.py` | updated | `Settings`: typed fields, renamed keys, production validator |
| 3 | `.env.example` | updated | new and renamed keys |
| 4 | `app/common/responses.py` | new | |
| 5 | `app/core/logging.py` | new | |
| 6 | `app/core/exceptions.py` | new | |
| 7 | `app/core/middleware.py` | new | |
| 8 | `app/core/dependencies.py` | updated | `get_db()` rollback + `DbSession` alias |
| 9 | `app/database/base.py` | updated | `NAMING_CONVENTION` + `TimestampMixin` |
| 10 | `app/common/pagination.py` | new | |
| 11 | `app/database/init_db.py` | updated | `__all__` keeps model imports |
| 12 | `migrations/env.py` | updated | restored `import app.database.init_db` |
| 13 | `app/main.py` | updated | `create_app()`: logging, handlers, middleware, `/api/v1` router, health check |

### Step 0: Repo hygiene (`ab6c2d5`)

| # | File | Status | Where the change is |
|---|---|---|---|
| 1 | `.gitignore` | updated | was empty; now ignores `.env`, `.venv`, caches, `storage/*` |
| 2 | `.dockerignore` | new | |
| 3 | `docker-compose.yml` | new | moved from old `Dockerfile`; password read from env |
| 4 | `Dockerfile` | updated | replaced with a real API image |
| 5 | `requirements.txt` | updated | added `pwdlib[argon2]`, `ruff` |
| 6 | `CLAUDE.md` | new | |

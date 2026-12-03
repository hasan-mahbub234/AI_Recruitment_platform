# Milestone 1: Backend Foundation, the full plan

> Product spec: `doc/project_plan.txt` · Learning roadmap: `doc/AI_Engineering_Roadmap_Reordered.txt`
> Roadmap position: **Level 0 (Software Engineering Fundamentals)**, applied to the real project.
> Detailed notes for each finished step: `checkpoint.md`.

## Progress

| Step | Name | Status | Commit |
|---|---|---|---|
| 0 | Repo hygiene | ✅ Done | `ab6c2d5` |
| 1 | Core infrastructure | ✅ Done | `73e79fb` (+ your `get_db` fix `806c786`) |
| 2 | Data model and second migration | ✅ Done | `69db0ae` |
| 3 | Schemas | ✅ Done | `719f25e` |
| 4 | Security, auth and users | ✅ Done | `87b706e` |
| 5 | Companies, RBAC and tenant isolation | ✅ Done | `d937fd7` |
| 6 | Tests | ✅ Done | `4ec0cbb`, `f191f72` (134 tests, 95% coverage) |
| 7 | Docker, docs and close-out | ⏭ Next | — |

---

## 1. Why this milestone exists

AI Interview Tracker is a **multi-tenant SaaS**: many companies share one deployment, and each company must only ever see its own data. Every later feature depends on three questions this milestone answers:

| Question | Concept | Where it's solved |
|---|---|---|
| Who are you? | **Authentication** | Step 4 (passwords, JWT access tokens, refresh tokens) |
| What are you allowed to do? | **Authorization** | Step 5 (roles → permissions) |
| Which company's data can you touch? | **Tenant isolation** | Step 5 (membership check on every company resource) |

This covers every later AI feature (job analysis, assessment generation, RAG over resumes, the recruitment agent). Each one runs *on behalf of a user inside a company*. If this layer is weak, an AI feature can leak one company's resumes to another company. That's why the foundation is built properly before any AI.

### Starting state (what was wrong)
- `users.company_id` tied each user to exactly one company. The spec wants a `CompanyMembership` table, so one user can belong to several companies with a different role in each.
- No password hashing library, no auth, and no repositories, services, routers or tests. Most files were empty.
- `Dockerfile` actually contained docker-compose YAML.
- `.gitignore` was empty while `.env` held real database credentials, and the project wasn't a git repo.
- `ACCESS_TOKEN_EXP` was a string, `main.py` used `print`, and the DB health check returned raw exception text to clients.

---

## 2. How we work (learning workflow)

**Step by step: I build one step, then stop, and you review it before the next step starts.** Each step builds on the one before (tables → schemas → auth → permissions → tests). Reviewing all seven at once would mean holding about 40 files in your head, and a misunderstanding in Step 2 would carry into Steps 4 and 5.

### At every checkpoint you get (in `checkpoint.md`)
1. **Reading order:** files in dependency order, so nothing is used before it's explained:
   `enums → models → migration → schemas → security → repository → service → dependencies → router → tests`
2. **Request trace:** one example request followed through each layer.
3. **The reason for each change:** the business problem, the security risk, and the failure handling.
4. **Self-check questions:** interview-style, to answer without help (practice for Level 15).
5. **A small exercise:** you write a little code yourself, then I review it.

### How the build order stays visible
- **One git commit per step, in build order.** `git log --oneline --reverse` shows the sequence. `git show <hash>` shows exactly what one step changed.
- **`docs/learning-log.md`** (you write it): what you learned and anything the AI got wrong. It feeds the Level 0 capstone item "document one AI failure" and your Level 15 case study.

### Layering rules used in every step
| Layer | File | Responsibility | Never does |
|---|---|---|---|
| Router | `router.py` | HTTP: parse the request, call the service, shape the response | business rules, SQL |
| Service | `service.py` | Business rules, permissions logic, **owns the transaction** (commit/rollback) | know about HTTP |
| Repository | `repository.py` | Database queries | commit, business rules |
| Model | `models.py` | Table definitions | logic |
| Schema | `schemas.py` | API input/output shapes and validation | DB access |

Services raise `AppError` subclasses (`NotFoundError`, `ConflictError`, …) instead of HTTP exceptions. That way the same service can later be called from a Celery worker or an **AI agent tool** (Level 5) without changes.

---

## 3. The seven steps

### Step 0: Repo hygiene ✅ (checkpoint 0)
**Goal:** a safe, reproducible repository before writing features.

- `git init`, plus a `.gitignore` covering `.venv/`, `.env`, `.env.*` (except `.env.example`), caches, coverage files and `storage/*` (except `.gitkeep`).
- `.dockerignore`, so `.env`, `.venv`, `.git`, tests and docs are never copied into the image.
- Moved the old `Dockerfile` content (a Postgres service) into `docker-compose.yml`. The Postgres credentials now come from `.env` (`POSTGRES_USER`, `POSTGRES_PASSWORD`) instead of being hardcoded.
- Wrote a real `Dockerfile`:
  - `python:3.14-slim`, matching `.venv`.
  - Dependencies are installed before the code is copied, for layer caching.
  - Runs as a non-root `appuser` and starts `uvicorn app.main:app`.
- `requirements.txt`: added `pwdlib[argon2]` (password hashing) and `ruff` (lint and format).
- `CLAUDE.md`: project rules for any coding agent (roadmap M0.6, "CLAUDE.md as project memory").
- Baseline commit.

### Step 1: Core infrastructure ✅
**Goal:** shared plumbing every module will use: config, errors, logging, pagination, timestamps, API prefix.

- **`app/core/config.py`:**
  - Typed settings via `SettingsConfigDict`. Unknown `.env` keys are ignored (the file is shared with compose).
  - `SECRET_KEY` (renamed from `SECURITY_KEY`, at least 32 characters).
  - `ACCESS_TOKEN_EXPIRE_MINUTES: int`, `REFRESH_TOKEN_EXPIRE_DAYS: int`, `TEST_DATABASE_URL`, `CORS_ORIGINS`, `LOG_LEVEL`.
  - Config refuses to start with debug on in production.
- **`app/core/exceptions.py`:** the `AppError` base plus `BadRequestError` (400), `UnauthorizedError` (401), `ForbiddenError` (403), `NotFoundError` (404), `ConflictError` (409) and `ServiceUnavailableError` (503). Handlers give **one JSON error shape**:
  `{"error": {"code", "message", "details", "request_id"}}`
  Validation errors never echo the rejected input, which could be a password.
- **`app/common/responses.py`:** the `ErrorBody`, `ErrorResponse` and `MessageResponse` models.
- **`app/core/logging.py`:** logging config. Logs are readable in dev and JSON in production, and every line carries `request_id`.
- **`app/core/middleware.py`:** `RequestContextMiddleware` assigns or validates `X-Request-ID`, logs one line per request, and turns unexpected exceptions into a generic JSON 500 that keeps the request ID.
- **`app/database/base.py`:** a constraint naming convention, plus `TimestampMixin` (`created_at` and `updated_at` set by the DB clock).
- **`app/common/pagination.py`:** `PageParams` (limit 1–100, offset ≥ 0), `PageParamsDep`, and a generic `Page[T]`.
- **`app/core/dependencies.py`:** `get_db` rolls back on error, plus a `DbSession` type alias.
- **`app/main.py`:** an app factory that sets up logging, error handlers, CORS and the middleware. Business endpoints go under the `/api/v1` router. Health checks stay at the root, and the DB check returns a generic 503.
- **`pyproject.toml`:** project ruff configuration.
- **`migrations/env.py` and `app/database/init_db.py`:** restored the model-registration imports that `ruff --fix` had deleted.

### Step 2: Data model and second migration ✅ (checkpoint 1)
**Goal:** the database shape for users, companies, memberships and sessions.

- **`app/common/enums.py`:**
  - `CompanyRole`: `owner`, `admin`, `recruiter`, `hiring_manager`, `interviewer`
  - `MembershipStatus`: `active`, `invited`, `suspended`
  - `CompanyStatus`: `active`, `suspended`
- **`app/modules/users/models.py`** (the one canonical User):
  - **Remove `company_id`.**
  - Add `is_active` (account can log in), `is_superuser` (Platform Super Admin), `is_email_verified`, timestamps, and a `memberships` relationship.
- **`app/modules/companies/models.py`:**
  - `Company`: add `slug` (unique, URL-friendly), `status`, timestamps and a `memberships` relationship.
  - **New `CompanyMembership`:**
    - columns: `id`, `user_id`, `company_id`, `role`, `status`, `joined_at` and timestamps
    - `UniqueConstraint(user_id, company_id)`: one membership per user per company
    - both FKs `ondelete="CASCADE"`
    - an index on `company_id`, because member lists are queried by company
- **`app/modules/auth/models.py`**, new `RefreshToken`:
  - `id`, `user_id`
  - `token_hash`: SHA-256. **The raw token is never stored**, so a DB leak can't be used to log in.
  - `family_id`: links all rotations of one login session.
  - `expires_at`, `revoked_at`, `replaced_by_id`
  - `user_agent`, `ip`, timestamps
- **`app/database/init_db.py`:** register the new models.
- **New migration** (the applied `ed10d4ae68bc` is never edited):
  1. Rename the existing unique constraints to the naming convention, in place.
  2. Add the new columns to `users` and `companies` with server defaults (existing rows stay valid). Backfill `companies.slug` from the name.
  3. Create `company_memberships` and `refresh_tokens`.
  4. **Data migration:** copy each existing `users.company_id` link into `company_memberships` as role `admin`, so no relationship is lost.
  5. Drop `users.company_id`.
  6. Write a working `downgrade()` that reverses everything, including copying memberships back into `users.company_id`.
- **Verify:** `alembic upgrade head`, then `downgrade -1`, then `upgrade head`. `alembic check` reports no drift.
- **Additions made while building (details in `checkpoint.md`):**
  - Enums are stored as `VARCHAR` + `CHECK` constraint (helper `enum_column()` in `base.py`), not native Postgres `ENUM` types.
  - `TimestampMixin` sets `eager_defaults=True`, so DB-set timestamps can be read safely in async code.
  - The unique-constraint naming now includes *all* columns (`column_0_N_name`).
  - `joined_at` is nullable: it stays NULL while a membership is only `invited`.
  - Primary keys were renamed to `pk_<table>` too.
  - The migration was hand-written from the autogenerate draft, which had four defects.

### Step 3: Schemas ✅
**Goal:** the API contract. These are the only shapes clients send and receive.

- **`users/schemas.py`:**
  - Drop `company_id`.
  - `UserCreate` (password 8–128 characters).
  - `UserUpdate`: name only. Changing email needs a verification flow later.
  - `UserPasswordUpdate`.
  - `UserResponse`: **never** includes `hashed_password`.
- **`companies/schemas.py`:**
  - `CompanyCreate`: slug is optional and generated from the name.
  - `CompanyUpdate`, `CompanyResponse`.
  - `MembershipCreate` (email and role) and `MembershipUpdate` (role and/or status).
  - `MemberResponse` (a user summary plus role and status).
  - `MyCompanyResponse` (a company plus *my* role).
- **`auth/schemas.py`:**
  - `TokenPair`: `access_token`, `refresh_token`, `token_type="bearer"`, `expires_in`.
  - `RefreshRequest`.
- **Additions made while building (details in `checkpoint.md`):**
  - `app/common/schemas.py`: base models `RequestModel` (`extra="forbid"`), `ResponseModel` and `PatchModel` (non-empty body, null rules), plus the reusable types `NormalizedEmail`, `Password` (`SecretStr`), `PersonName`, `CompanyName`, `WebsiteUrl` and `Slug`.
  - `app/utils/slug.py`: `slugify()`.
  - `UserSummary` (for member lists) and `CompanyStatusUpdate` (super admin).
  - `MembershipUpdate.status` accepts only `active`/`suspended`.
  - The old `UserWithCompanyResponse` was removed.

### Step 4: Security, auth and users ✅ (checkpoint 2)
**Goal:** users can register, log in, stay logged in safely, and log out.

- **`app/core/security.py`:**
  - `hash_password` and `verify_password`: Argon2 via pwdlib.
  - `create_access_token`: a short-lived (15 min) JWT with claims `sub` (user id), `exp`, `iat`, `jti` and `type="access"`.
  - `decode_access_token`: checks the signature, expiry and `type`.
  - `generate_refresh_token` (`secrets.token_urlsafe`) and `hash_token` (SHA-256).
- **`users/repository.py`:** `get_by_id`, `get_by_email` (case-insensitive), `create`.
- **`auth/repository.py`:** create, get-by-hash and revoke a refresh token, plus `revoke_family` and `revoke_all_for_user`.
- **`auth/service.py`:**
  - `register`: a duplicate email returns 409. The email is normalized to lowercase.
  - `login`: **the same 401 for an unknown email or a wrong password**, so attackers can't discover which emails have accounts. Inactive users are rejected.
  - `refresh` (**rotation**): each refresh token works once and returns a new pair. **If a token that was already used is presented again, the whole family is revoked.** That signals theft, because either the attacker or the real user is replaying it.
  - `logout`: revokes the presented refresh token.
- **`auth/dependencies.py`:**
  - `get_current_user`: Bearer token → decode → load the user → must be active.
  - `get_current_superuser`.
- **`auth/router.py`:**
  - `POST /api/v1/auth/register`
  - `POST /api/v1/auth/login`: an OAuth2 password form, so Swagger's Authorize button works.
  - `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`
- **`users/service.py` and `users/router.py`:**
  - `GET /api/v1/users/me`, `PATCH /api/v1/users/me`
  - `POST /api/v1/users/me/password`: checks the current password and **revokes all refresh tokens**, logging out every device.
- **Deferred** to the email/notifications work: forgot password, reset password and email verification. These need an email sender and token tables.
- **Additions made while building:**
  - Password hashing runs in a worker thread (`hash_password_async` / `verify_password_async`).
  - A dummy hash check for unknown emails gives equal response times.
  - Refresh tokens are locked with `SELECT … FOR UPDATE`.
  - `app/utils/datetime.py` provides `utcnow()`.
  - `main.py` imports `app.database.init_db`, so every model is registered at startup.
- **Known limits, for later milestones:**
  - No login rate limiting yet (Redis, Milestone 8).
  - An access token stays valid until it expires (at most 15 minutes) after logout or a password change.
  - Refresh sessions slide: each refresh issues a new 7-day expiry.

### Step 5: Companies, RBAC and tenant isolation ✅ (checkpoint 3)
**Goal:** companies, their members, role-based permissions and a hard tenant boundary.

- **`app/common/permissions.py`:**
  - A `Permission` enum: `company:read`, `company:update`, `members:read`, `members:manage`, plus `jobs:*` placeholders for Milestone 2.
  - `ROLE_PERMISSIONS: dict[CompanyRole, frozenset[Permission]]`, **the single source of truth** for what each role can do.
- **`require_company_permission(perm)`**, a dependency that loads the caller's **active** membership for `{company_id}`:
  - Not a member → **404**, so other tenants can't learn the company exists.
  - Member without the permission → **403**.
  - Company suspended → blocked.
  - Otherwise it returns a `CompanyContext(user, company, membership)`.
- **`companies/repository.py`:** every tenant query takes `company_id`. Functions: `list_for_user`, `get_membership`, `list_members` (paginated), `count_active_owners`.
- **`companies/service.py` business rules:**
  - Creating a company makes the creator `owner` **in the same transaction**, so a company can never exist without an owner.
  - Only an owner can grant or remove the `owner` role. An admin can't change or remove an owner.
  - The **last active owner** can't be removed or demoted (409).
  - Adding a member: the user must already exist. Email invitations come later with `CompanyInvitation`. A duplicate membership returns 409.
  - A member can leave a company (`DELETE` on their own membership), subject to the last-owner rule.
- **`companies/router.py`:**
  - `GET /companies` (my companies plus my role), `POST /companies`
  - `GET /companies/{id}`, `PATCH /companies/{id}`
  - `POST /companies/{id}/members`, `GET /companies/{id}/members`
  - `PATCH /companies/{id}/members/{user_id}`, `DELETE /companies/{id}/members/{user_id}`
- **Super admin:** `PATCH /api/v1/admin/companies/{id}/status` (suspend or activate).

### Step 6: Tests ✅ (checkpoint 4)
**Goal:** prove that the rules hold, automatically, on every change.

- **`tests/conftest.py`:**
  - A separate Postgres test database (`TEST_DATABASE_URL`, e.g. `interview_test`), with tables created once per session.
  - **Each test runs in a transaction that's rolled back**, so tests can't affect each other.
  - `get_db` is overridden. Tests call the app through `httpx.AsyncClient(transport=ASGITransport(app))`.
  - Factories for users and companies, and an `auth_headers` helper.
- **`tests/unit/`:** password hashing, JWT encode/decode/expiry/wrong type, the `ROLE_PERMISSIONS` matrix, slug generation.
- **`tests/integration/`:**
  - Register → login → `/me`. A duplicate email returns 409, and a wrong password returns 401.
  - Refresh rotation. **Reusing an old refresh token revokes the family.**
  - Logout.
  - Creating a company makes you owner.
  - **Tenant isolation:** user B gets 404 on every endpoint of company A.
  - Role matrix: an interviewer can't manage members (403).
  - Last-owner protection, and an admin can't demote an owner.
  - A suspended company is blocked.
  - Error responses keep the same shape.
- **pytest config in `pyproject.toml`:** `asyncio_mode = "auto"`, with coverage on `app/`.

### Step 7: Docker, docs and close-out ⏭ (checkpoint 5)
**Goal:** anyone can clone, run, test and understand the project.

- **`docker-compose.yml`:**
  - `postgres` with a healthcheck.
  - `api` built from the Dockerfile, using `env_file: .env` and `depends_on: condition: service_healthy`.
  - An entrypoint that runs `alembic upgrade head` before starting uvicorn.
- **`README.md`:** what the project is, local and Docker setup, environment variables, migrations, tests, an API overview, and a link to `/docs`.
- **`docs/architecture/milestone-1.md`:** ERD (mermaid), auth flow, refresh-rotation diagram, RBAC matrix, tenant-isolation strategy, and the decisions with their reasons.
- **`docs/ai-assist-log.md`:** the AI-failure log for the Level 0 capstone. Two entries come from Step 1.
- **Optional**, after I check with you: deploy to a public URL (Render, Fly.io or Railway). The Level 0 capstone requires this.

---

## 4. Existing pieces we reuse
- `app/database/session.py`: the async engine and `AsyncSessionLocal`.
- `app/core/dependencies.py`: `get_db` and `DbSession`.
- `migrations/env.py`: already async. It imports `app.database.init_db` to see all models.
- The existing `users/schemas.py` and `companies/schemas.py` get extended, not rewritten.

## 5. Verification (end of the milestone)
1. `docker compose up -d postgres` → `alembic upgrade head` on a fresh DB → `alembic downgrade -1` → `alembic upgrade head`.
2. `pytest --cov=app` passes, and `ruff check .` is clean.
3. A manual run through Swagger at `http://localhost:8000/docs`:
   1. Register users A, B and C.
   2. A creates a company and adds B as interviewer.
   3. B gets 403 on member management.
   4. C gets 404 on A's company.
   5. Reusing an old refresh token returns 401 and ends the session.
4. `docker compose up --build`: the whole stack runs, and `/health` and `/health/database` return 200.
5. Git: one commit per step, with a clear message.

## 6. What comes after (not in this milestone)
**Milestone 2, recruitment foundation:**
- jobs and job requirements
- documents and resume parsing
- candidates and applications

**Milestone 3, first AI integration (Roadmap Level 2):** job-description analysis with structured outputs, retries and usage tracking.

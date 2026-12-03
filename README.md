# AI Interview Tracker

AI Interview Tracker is a multi-tenant recruitment SaaS platform for companies that manage jobs, candidates, assessments, interviews, and hiring decisions. The project is being built in roadmap order: it starts with a production-style Python/FastAPI backend, strong multi-tenant boundaries, and tested authentication and authorization before AI features are introduced.

> Current milestone: **Milestone 1 - Backend Foundation**
> The FastAPI application currently implements authentication, user accounts, companies, memberships, RBAC, tenant isolation, migrations, health checks, Docker support, and an integration-tested foundation.

## What Is Implemented

- User registration and login
- JWT access tokens with configurable lifetime
- Rotating refresh tokens with device/family theft detection
- Logout and password change flows
- Platform super-admin account support
- Company workspaces with unique slugs and status
- Company membership across multiple organizations
- Company roles:
  - Owner
  - Admin
  - Recruiter
  - Hiring Manager
  - Interviewer
- Centralized role-to-permission mapping
- Tenant isolation and non-leaking 404 responses
- Platform-admin company suspension
- Member listing and pagination
- Member invitation, role updates, removal, and leave-company flows
- Consistent JSON error responses with request IDs
- PostgreSQL health checks and structured application logging
- Migration-based database setup
- Docker and Docker Compose support

AI interview generation, resume parsing, candidate workflows, assessments, interviews, monitoring, RAG, agents, and analytics are planned product modules. Their source directories exist in the repository, but they are not yet exposed as implemented API features unless they appear in the route list below.

## Technology Stack

| Area | Technology |
|---|---|
| API | FastAPI |
| Server | Uvicorn |
| Language | Python 3.12+ |
| Database | PostgreSQL 17 |
| Async ORM | SQLAlchemy 2.1 with asyncpg |
| Validation | Pydantic 2 |
| Migrations | Alembic |
| Authentication | PyJWT, pwdlib/Argon2id |
| Background tooling | Celery and Redis dependencies prepared for later milestones |
| Testing | pytest, pytest-asyncio, HTTPX |
| Linting | Ruff |
| Containers | Docker and Docker Compose |

## API Overview

The versioned API is mounted at `/api/v1`. FastAPI provides interactive documentation at:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

### Health

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Application health |
| `GET` | `/health/database` | PostgreSQL connectivity |

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/auth/register` | Register a user |
| `POST` | `/api/v1/auth/login` | Obtain access and refresh tokens |
| `POST` | `/api/v1/auth/refresh` | Rotate a refresh token |
| `POST` | `/api/v1/auth/logout` | Revoke a refresh-token family |
| `GET` | `/api/v1/auth/me` | Get the authenticated user |

The login endpoint uses OAuth2 form data:

```bash
curl -X POST "http://localhost:8000/api/v1/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=recruiter@example.com&password=correct-horse-battery"
```

Use the returned access token as a bearer token:

```bash
curl "http://localhost:8000/api/v1/users/me" \
  -H "Authorization: Bearer <access-token>"
```

### User Account

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/users/me` | Read the current user |
| `PATCH` | `/api/v1/users/me` | Update profile fields |
| `POST` | `/api/v1/users/me/password` | Change password |

### Companies and Members

| Method | Endpoint | Permission/behavior |
|---|---|---|
| `GET` | `/api/v1/companies` | List the user's companies |
| `POST` | `/api/v1/companies` | Create a company and become owner |
| `GET` | `/api/v1/companies/{company_id}` | Read company with active membership |
| `PATCH` | `/api/v1/companies/{company_id}` | Update company |
| `GET` | `/api/v1/companies/{company_id}/members` | Read members |
| `POST` | `/api/v1/companies/{company_id}/members` | Add a member |
| `PATCH` | `/api/v1/companies/{company_id}/members/{user_id}` | Change a member's role/status |
| `DELETE` | `/api/v1/companies/{company_id}/members/{user_id}` | Remove another member or leave |
| `PATCH` | `/api/v1/admin/companies/{company_id}/status` | Suspend or activate a company; super-admin only |

Member lists support `limit` and `offset` query parameters. Limits are constrained to `1-100`.

## Error Response Shape

Application errors use one JSON structure:

```json
{
  "error": {
    "code": "not_found",
    "message": "The requested resource was not found.",
    "details": null,
    "request_id": "..."
  }
}
```

Validation errors use `422` with `code: "validation_error"` and a sanitized list of field locations and messages. Passwords and rejected request values are not echoed in validation responses.

## Project Structure

```text
app/
├── main.py                 # App factory and versioned router assembly
├── core/                   # Config, security, dependencies, logging, middleware
├── common/                 # Enums, permissions, pagination, shared responses
├── database/               # SQLAlchemy base, engine, session, model registration
├── modules/
│   ├── auth/               # Registration, login, refresh, logout
│   ├── users/              # Current-user and account operations
│   ├── companies/          # Tenant workspaces, memberships, RBAC
│   ├── jobs/               # Planned job-management module
│   ├── documents/          # Planned document and resume module
│   ├── candidates/         # Planned candidate module
│   ├── assessments/        # Planned assessment module
│   └── interviews/         # Planned interview module
└── utils/                  # Slugs, dates, file-validation helpers

migrations/                 # Alembic environment and versioned migrations
tests/
├── unit/                   # Security, schemas, permissions, utilities
└── integration/            # HTTP flows and database behavior
```

The backend follows three layers:

1. **Router** - HTTP parsing and response shaping
2. **Service** - business rules and transaction commit/rollback
3. **Repository** - SQLAlchemy queries without commits

Company-owned resources must always be isolated by `company_id` and membership. This is the same rule applied by services and authorization dependencies throughout the tenant boundary.

## Multi-Tenancy and Authorization

Every company membership has a role. Authorization is resolved from a central matrix in `app/common/permissions.py`; HTTP routers request permissions rather than embedding role checks.

The company dependency enforces the tenant boundary in this order:

1. The company and active membership must exist
2. A suspended company is denied
3. The membership role must have the requested permission

If a user has no active membership in a company, the API returns `404`, preventing that user from learning whether the company exists. Members with an active membership but insufficient permission receive `403`.

Platform super-admin users have a separate company-status endpoint and do not receive automatic bypass access to tenant resources.

## Security Model

- Passwords use Argon2id and are hashed off the async event loop
- Access tokens are short-lived signed JWTs
- Refresh tokens are random 384-bit values
- Only SHA-256 refresh-token hashes are stored
- Refresh-token families rotate in place
- Reusing a rotated refresh token revokes the whole device family
- Logout is idempotent
- Deactivated users lose both access and refresh access
- Request validation never exposes password or password-hash values
- The database health endpoint hides connection details
- Request IDs are generated or safely accepted and included in logs and responses

## Local Setup

### Prerequisites

- Python 3.12 or newer
- Docker with Compose
- PostgreSQL 17 when running database services outside Docker

### 1. Clone and create the environment

```bash
git clone https://github.com/hasan-mahbub234/AI_Recruitment_platform.git
cd AI_Recruitment_platform

python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Python 3.14 is also suitable for the current Docker image, but Python 3.12+ is the declared support floor.

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and provide real values for the application and database:

```dotenv
APPLICATION_NAME='AI_INTERVIEW'
ENVIRONMENT='DEVELOPMENT'
DEBUG_MODE=True
LOG_LEVEL='INFO'
CORS_ORIGINS='[]'

DATABASE_URL='postgresql+asyncpg://postgres:change-me@localhost:5432/interview_db'
TEST_DATABASE_URL='postgresql+asyncpg://postgres:change-me@localhost:5432/interview_test'

SECRET_KEY='<at-least-32-random-characters>'
JWT_ALGORITHM='HS256'
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

LOCAL_STORAGE='storage'

POSTGRES_USER='postgres'
POSTGRES_PASSWORD='change-me'
```

Generate a strong application secret with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

The test database must be separate from `DATABASE_URL`, and its database name must end in `_test`. Test startup refuses to run when this safety boundary is violated.

### 3. Start PostgreSQL

```bash
docker compose up -d postgres
```

PostgreSQL binds only to `127.0.0.1:5432` on the host.

Create the application and test databases before migrations:

```bash
docker compose exec postgres psql -U postgres -c 'CREATE DATABASE interview_db;'
docker compose exec postgres psql -U postgres -c 'CREATE DATABASE interview_test;'
```

### 4. Apply migrations

```bash
.venv/bin/alembic upgrade head
```

To create a migration after modifying SQLAlchemy models:

```bash
.venv/bin/alembic revision --autogenerate -m "describe the change"
```

Never edit an already-applied migration; add a new migration instead.

### 5. Run the API

```bash
.venv/bin/uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`.

## Docker

Build and run the API image:

```bash
docker build -t ai-interview-api .
docker run --rm \
  --env-file .env \
  -p 8000:8000 \
  ai-interview-api
```

The container runs as a non-root user. At present, Compose starts PostgreSQL only; the API can run locally or be started as an additional container after the database is initialized.

## Testing

Run the complete test suite:

```bash
.venv/bin/pytest
```

Run focused tests:

```bash
.venv/bin/pytest tests/unit
.venv/bin/pytest tests/integration/test_auth.py
.venv/bin/pytest tests/integration/test_companies.py
```

Run coverage:

```bash
.venv/bin/pytest --cov=app --cov-report=term-missing
```

The test suite migrates the dedicated test database and wraps each test in a rollback or savepoint. Service commits therefore behave as normal while tests leave no application data behind.

The test suite covers:

- Password and JWT security
- Registration and login
- Refresh-token rotation and reuse detection
- Logout and password changes
- User profile updates
- Company creation and tenant isolation
- Company-role permissions
- Member management
- Pagination
- Concurrent refresh and owner-protection behavior
- Health endpoints and error response shapes
- Migration/model drift

## Code Quality

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/ruff format .
```

Ruff formatting and lint settings are defined in `pyproject.toml`.

## Roadmap and Planned Modules

The product blueprint is documented in `doc/project_plan.txt`, and the learning sequence is documented in `doc/AI_Engineering_Roadmap_Reordered.txt`.

Planned capabilities include:

- Job descriptions and structured requirement extraction
- Resume parsing and candidate profiles
- Role-specific assessment generation
- Candidate invitations and timed attempts
- Objective and human-reviewed written-answer evaluation
- Structured interview scheduling and feedback
- Consent-based interview monitoring
- Evidence-backed hiring reports
- RAG over recruitment documents
- Recruitment agents and multimodal interview features

AI features are intentionally added only after the matching roadmap level. This milestone establishes the backend, data model, authentication, authorization, tenant isolation, testing, containerization, and operational conventions that later AI workflows will use.

## Development Conventions

- API routes live under `/api/v1`
- Repositories only query; they do not commit
- Services own business rules and transactions
- Routers contain HTTP concerns only
- The canonical user model is `app/modules/users/models.py`
- Users connect to companies only through `CompanyMembership`
- Every company-owned resource must filter by `company_id`
- The permission matrix lives only in `app/common/permissions.py`
- Raise `AppError` subclasses instead of raw HTTP exceptions
- Never expose password hashes, refresh-token values, or internal database errors



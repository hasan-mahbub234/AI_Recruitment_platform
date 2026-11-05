# AI Interview Tracker — project instructions

Multi-tenant AI recruitment SaaS (FastAPI + async SQLAlchemy + PostgreSQL).
Product spec: `doc/project_plan.txt`. Learning roadmap: `doc/AI_Engineering_Roadmap_Reordered.txt`.
Features are built only after the matching roadmap level — don't add AI features ahead of the current milestone.

## Commands
- Run API: `.venv/bin/uvicorn app.main:app --reload`
- DB (local): `docker compose up -d postgres`
- Migrations: `.venv/bin/alembic upgrade head` / `.venv/bin/alembic revision --autogenerate -m "msg"`
- Tests: `.venv/bin/pytest`
- Lint: `.venv/bin/ruff check .` / `.venv/bin/ruff format .`
- Install deps: `uv pip install --python .venv/bin/python -r requirements.txt`

## Architecture rules
- Module layout: `app/modules/<domain>/{models,schemas,repository,service,router}.py`.
- **Repository**: queries only, never commits. **Service**: business rules + transaction (commit/rollback). **Router**: HTTP only.
- One canonical `User` model in `app/modules/users/models.py`. Users ↔ companies only via `CompanyMembership`.
- Every company-owned resource is queried with its `company_id` (tenant boundary enforced server-side).
- Non-members get 404 on a company's resources (don't leak existence); members lacking permission get 403.
- Role → permission mapping lives only in `app/common/permissions.py`.
- Raise `AppError` subclasses from `app/core/exceptions.py`; never return raw exception text to clients.
- Never expose password hashes, raw refresh tokens, correct answers, or private prompts in responses.
- Never edit an applied migration; add a new one.
- API routes are under `/api/v1`.

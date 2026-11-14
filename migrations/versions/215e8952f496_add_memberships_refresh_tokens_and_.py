"""add memberships, refresh tokens and audit columns

Moves user↔company access from `users.company_id` to a `company_memberships`
table, adds refresh-token storage, account/company status columns, timestamps, and
renames existing constraints to the project's naming convention.

Hand-reviewed and rewritten from the autogenerate draft, which would have:
  - failed on non-empty tables (NOT NULL `slug` with no value for existing rows),
  - silently lost every user→company link (dropped `users.company_id` without copying),
  - dropped and re-created unique constraints instead of renaming them,
  - had a downgrade that did not restore company links.

Enum values are written out literally here on purpose: a migration is a snapshot
of history and must not change when `app/common/enums.py` changes later.

Revision ID: 215e8952f496
Revises: ed10d4ae68bc
Create Date: 2026-11-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "215e8952f496"
down_revision: str | Sequence[str] | None = "ed10d4ae68bc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, old auto-generated name, new conventional name)
CONSTRAINT_RENAMES = [
    ("companies", "companies_pkey", "pk_companies"),
    ("companies", "companies_name_key", "uq_companies_name"),
    ("companies", "companies_email_key", "uq_companies_email"),
    ("users", "users_pkey", "pk_users"),
    ("users", "users_email_key", "uq_users_email"),
]

COMPANY_ROLES = ("owner", "admin", "recruiter", "hiring_manager", "interviewer")
MEMBERSHIP_STATUSES = ("active", "invited", "suspended")
COMPANY_STATUSES = ("active", "suspended")


def _rename_constraint_if_exists(table: str, old: str, new: str) -> None:
    """Rename only when `old` exists.

    Databases created before the naming convention existed have Postgres' default
    names (`companies_pkey`). Fresh databases already get conventional names from
    the first migration, because Alembic applies the target metadata's naming
    convention to *every* migration it runs. Both must work.

    Note: this conditional was added after the migration was first applied (found by
    the Step 6 test suite on an empty test DB; approved exception to the "never edit
    applied migrations" rule). On databases that already have the old names its
    behaviour is identical.
    """
    op.execute(
        f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_constraint
                       WHERE conname = '{old}' AND conrelid = '"{table}"'::regclass) THEN
                ALTER TABLE "{table}" RENAME CONSTRAINT "{old}" TO "{new}";
            END IF;
        END $$;
        """
    )


def _enum(values: tuple[str, ...], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    # 1. Rename existing constraints in place: instant, and uniqueness is never off.
    for table, old, new in CONSTRAINT_RENAMES:
        _rename_constraint_if_exists(table, old, new)

    # 2. companies: new columns. Existing rows get values from server defaults.
    op.add_column(
        "companies",
        sa.Column(
            "status",
            _enum(COMPANY_STATUSES, "company_status"),
            server_default="active",
            nullable=False,
        ),
    )
    for column in _timestamps():
        op.add_column("companies", column)

    #    slug: add as NULLable → backfill from name → then enforce NOT NULL + UNIQUE.
    #    Same-slug names (e.g. "Acme Inc" and "acme-inc") get "-2", "-3", ... suffixes.
    op.add_column("companies", sa.Column("slug", sa.String(length=160), nullable=True))
    op.execute(
        """
        WITH base AS (
            SELECT id,
                   COALESCE(
                       NULLIF(TRIM(BOTH '-' FROM LOWER(
                           REGEXP_REPLACE(LEFT(name, 150), '[^a-zA-Z0-9]+', '-', 'g')
                       )), ''),
                       'company'
                   ) AS slug
            FROM companies
        ),
        numbered AS (
            SELECT id, slug, ROW_NUMBER() OVER (PARTITION BY slug ORDER BY id) AS n
            FROM base
        )
        UPDATE companies AS c
        SET slug = CASE WHEN numbered.n = 1 THEN numbered.slug
                        ELSE numbered.slug || '-' || numbered.n END
        FROM numbered
        WHERE c.id = numbered.id
        """
    )
    op.alter_column("companies", "slug", nullable=False)
    op.create_unique_constraint("uq_companies_slug", "companies", ["slug"])

    # 3. users: account flags + timestamps (server defaults fill existing rows).
    op.add_column(
        "users", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False)
    )
    op.add_column(
        "users", sa.Column("is_superuser", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column(
        "users",
        sa.Column("is_email_verified", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    for column in _timestamps():
        op.add_column("users", column)

    # 4. New tables.
    op.create_table(
        "company_memberships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("role", _enum(COMPANY_ROLES, "company_role"), nullable=False),
        sa.Column(
            "status",
            _enum(MEMBERSHIP_STATUSES, "membership_status"),
            server_default="active",
            nullable=False,
        ),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_company_memberships"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_company_memberships_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name="fk_company_memberships_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "user_id", "company_id", name="uq_company_memberships_user_id_company_id"
        ),
    )
    op.create_index("ix_company_memberships_company_id", "company_memberships", ["company_id"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.Uuid(), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_refresh_tokens"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_refresh_tokens_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"],
            ["refresh_tokens.id"],
            name="fk_refresh_tokens_replaced_by_id_refresh_tokens",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    # 5. Data migration: keep every existing user→company link as a membership.
    #    Role "admin", not "owner": the old schema never recorded who owned a company,
    #    and guessing would hand ownership to an arbitrary user. A platform admin
    #    assigns owners for these legacy companies.
    op.execute(
        """
        INSERT INTO company_memberships (id, user_id, company_id, role, status, joined_at)
        SELECT gen_random_uuid(), id, company_id, 'admin', 'active', now()
        FROM users
        WHERE company_id IS NOT NULL
        """
    )

    # 6. Only now, with the data safely copied, remove the old column.
    #    The FK is "users_company_id_fkey" on old databases and
    #    "fk_users_company_id_companies" on fresh ones: normalize, then drop.
    _rename_constraint_if_exists("users", "users_company_id_fkey", "fk_users_company_id_companies")
    op.drop_constraint("fk_users_company_id_companies", "users", type_="foreignkey")
    op.drop_column("users", "company_id")


def downgrade() -> None:
    # 6 ↩ Restore users.company_id (original constraint name) and copy links back.
    #     Lossy by nature: the old schema allows one company per user, so a user with
    #     several memberships keeps only their earliest one.
    op.add_column("users", sa.Column("company_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("users_company_id_fkey", "users", "companies", ["company_id"], ["id"])
    op.execute(
        """
        UPDATE users AS u
        SET company_id = m.company_id
        FROM (
            SELECT DISTINCT ON (user_id) user_id, company_id
            FROM company_memberships
            ORDER BY user_id, created_at, id
        ) AS m
        WHERE u.id = m.user_id
        """
    )

    # 5 + 4 ↩ Drop the new tables (indexes go with them).
    op.drop_table("refresh_tokens")
    op.drop_table("company_memberships")

    # 3 ↩ users columns.
    for column in ("updated_at", "created_at", "is_email_verified", "is_superuser", "is_active"):
        op.drop_column("users", column)

    # 2 ↩ companies columns. Dropping `status` also drops its CHECK constraint.
    op.drop_constraint("uq_companies_slug", "companies", type_="unique")
    for column in ("slug", "updated_at", "created_at", "status"):
        op.drop_column("companies", column)

    # 1 ↩ Restore the original constraint names.
    for table, old, new in reversed(CONSTRAINT_RENAMES):
        _rename_constraint_if_exists(table, new, old)

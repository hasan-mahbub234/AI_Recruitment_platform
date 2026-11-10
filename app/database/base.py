from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar

from sqlalchemy import DateTime, Enum, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Deterministic constraint names, so future migrations can reference (and drop)
# constraints by a predictable name instead of whatever the database auto-generated.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    # column_0_N_name joins *all* columns, e.g. uq_company_memberships_user_id_company_id
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    """Adds `created_at` / `updated_at`, set by the database clock (one source of time).

    `eager_defaults=True` makes SQLAlchemy read DB-generated values back with
    `RETURNING` on INSERT *and* UPDATE. Without it, `updated_at` is expired after an
    update and lazily reloaded on access, which raises `MissingGreenlet` in async code.
    """

    __mapper_args__: ClassVar[dict[str, Any]] = {"eager_defaults": True}

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def enum_column(enum_cls: type[StrEnum], name: str, length: int = 32) -> Enum:
    """Store a StrEnum as VARCHAR + CHECK constraint (not a native Postgres ENUM type).

    - Values are stored lowercase as defined (`"owner"`), not the member names (`"OWNER"`).
    - The CHECK constraint still makes the database reject unknown values.
    - Adding a value later only means replacing a CHECK constraint, whereas a native
      ENUM needs `ALTER TYPE`, which is awkward inside migrations.
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        validate_strings=True,
        values_callable=lambda e: [member.value for member in e],
    )

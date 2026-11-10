import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Uuid, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.modules.companies.models import CompanyMembership


class User(TimestampMixin, Base):
    """The one canonical identity for a person on the platform.

    A user is *not* tied to one company. Company access comes only from
    `CompanyMembership` rows, so one person can work for several companies with a
    different role in each.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Stored lowercase (normalized by the service layer) so uniqueness is case-insensitive.
    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    hashed_password: Mapped[str] = mapped_column(String(250), nullable=False)

    # `default` sets the value on the Python object immediately; `server_default`
    # makes the database fill it for rows inserted outside the ORM (e.g. migrations).
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    is_superuser: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    is_email_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    memberships: Mapped[list["CompanyMembership"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,  # let the DB's ON DELETE CASCADE do the work
    )

    def __repr__(self) -> str:  # never include the password hash
        return f"<User id={self.id} email={self.email!r}>"

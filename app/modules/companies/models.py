import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.enums import CompanyRole, CompanyStatus, MembershipStatus
from app.database.base import Base, TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.modules.users.models import User


class Company(TimestampMixin, Base):
    """A tenant: one organization's workspace. All company-owned data hangs off this row."""

    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    # URL-friendly identifier ("acme-corp"), stable even if the display name changes.
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    website: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[CompanyStatus] = mapped_column(
        enum_column(CompanyStatus, "company_status"),
        nullable=False,
        default=CompanyStatus.ACTIVE,
        server_default=CompanyStatus.ACTIVE.value,
    )

    memberships: Mapped[list["CompanyMembership"]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Company id={self.id} slug={self.slug!r}>"


class CompanyMembership(TimestampMixin, Base):
    """Connects a user to a company with a role. This row *is* the tenant boundary:

    no active membership → no access to that company's data.
    """

    __tablename__ = "company_memberships"
    __table_args__ = (
        # One membership per (user, company). Also serves as the index for
        # "which companies does this user belong to?" (user_id is its first column).
        UniqueConstraint("user_id", "company_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # Indexed separately: "list the members of this company" filters by company_id alone.
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[CompanyRole] = mapped_column(
        enum_column(CompanyRole, "company_role"), nullable=False
    )
    status: Mapped[MembershipStatus] = mapped_column(
        enum_column(MembershipStatus, "membership_status"),
        nullable=False,
        default=MembershipStatus.ACTIVE,
        server_default=MembershipStatus.ACTIVE.value,
    )
    # When the user actually joined. NULL while the membership is only `invited`.
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="memberships")
    company: Mapped[Company] = relationship(back_populates="memberships")

    def __repr__(self) -> str:
        return (
            f"<CompanyMembership user={self.user_id} company={self.company_id} "
            f"role={self.role} status={self.status}>"
        )

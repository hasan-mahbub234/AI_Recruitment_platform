import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class RefreshToken(TimestampMixin, Base):
    """One issued refresh token (one "session" on one device).

    Security design:
    - Only a SHA-256 hash of the token is stored. A leaked database therefore
      contains nothing that can be used to log in.
    - Tokens rotate: each refresh marks the old token used (`revoked_at`,
      `replaced_by_id`) and issues a new one in the same `family_id`.
    - If an already-rotated token is presented again, someone copied it, so the whole
      family is revoked (theft detection, implemented in Step 4).
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # hex SHA-256 = 64 chars; unique so a lookup by hash finds exactly one row.
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # All tokens created from one login share a family; revoking it logs that device out.
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refresh_tokens.id", ondelete="SET NULL"), nullable=True
    )
    # Shown later in "active sessions" lists; never trusted for security decisions.
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)  # fits IPv6

    def __repr__(self) -> str:  # never include the hash
        return f"<RefreshToken id={self.id} user={self.user_id} family={self.family_id}>"

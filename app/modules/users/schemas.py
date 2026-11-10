"""API shapes for users. `hashed_password` appears in none of the response models."""

import uuid
from datetime import datetime
from typing import ClassVar

from pydantic import Field, model_validator

from app.common.schemas import (
    ExistingPassword,
    NormalizedEmail,
    Password,
    PatchModel,
    PersonName,
    RequestModel,
    ResponseModel,
)


class UserCreate(RequestModel):
    """Registration input (used by POST /auth/register)."""

    model_config = RequestModel.model_config | {
        "json_schema_extra": {
            "examples": [
                {
                    "full_name": "Ann Rahman",
                    "email": "ann@example.com",
                    "password": "a-long-passphrase",
                }
            ]
        }
    }

    full_name: PersonName
    email: NormalizedEmail
    password: Password


class UserUpdate(PatchModel):
    """PATCH /users/me. Only the name can change here.

    Email is deliberately absent: changing it needs a verification flow (prove you
    own the new address), otherwise an attacker with a stolen session could move the
    account to their own email and then reset the password. Sending `email` is
    rejected with 422 by `extra="forbid"`.
    """

    non_nullable_fields: ClassVar[tuple[str, ...]] = ("full_name",)

    full_name: PersonName | None = None


class UserPasswordUpdate(RequestModel):
    """POST /users/me/password."""

    current_password: ExistingPassword
    new_password: Password

    @model_validator(mode="after")
    def _new_differs(self) -> "UserPasswordUpdate":
        if self.current_password.get_secret_value() == self.new_password.get_secret_value():
            raise ValueError("The new password must be different from the current one.")
        return self


class UserSummary(ResponseModel):
    """Minimal public view of a user, e.g. inside a company's member list."""

    id: uuid.UUID
    full_name: str
    email: str


class UserResponse(UserSummary):
    """A user's view of their own account (GET /auth/me, GET /users/me)."""

    is_active: bool
    is_superuser: bool = Field(description="Platform super admin (not a company role).")
    is_email_verified: bool
    created_at: datetime

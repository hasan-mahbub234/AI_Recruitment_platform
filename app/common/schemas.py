"""Base models and reusable field types for API schemas.

Request models and response models have different jobs:

- **Requests** come from untrusted clients, so they are strict: unknown fields are
  rejected (`extra="forbid"`), and every value is validated and normalized.
- **Responses** are built from our ORM objects (`from_attributes=True`) and expose
  only the fields each schema lists, so nothing leaks by accident.
"""

from typing import Annotated, Any, ClassVar

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    SecretStr,
    StringConstraints,
    TypeAdapter,
    model_validator,
)


class RequestModel(BaseModel):
    """Base for request bodies.

    `extra="forbid"`: a client sending `{"full_name": "x", "is_superuser": true}`
    gets a clear 422 instead of the extra field being silently dropped. The field
    would be ignored either way, but rejecting it surfaces client bugs and probing.
    """

    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    """Base for response bodies: reads attributes from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class PatchModel(RequestModel):
    """Base for PATCH bodies: every field is optional, but the body can't be empty.

    Use `model_dump(exclude_unset=True)` in the service to get only the fields the
    client actually sent. That is how "not sent" is told apart from "sent as null".
    """

    # Fields that exist as NOT NULL columns: sending them as null is an error,
    # not a way to clear them. Subclasses list them here.
    non_nullable_fields: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def _check_patch(self) -> "PatchModel":
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update.")
        nulled = [
            f
            for f in self.non_nullable_fields
            if f in self.model_fields_set and getattr(self, f) is None
        ]
        if nulled:
            raise ValueError(f"These fields cannot be null: {', '.join(nulled)}.")
        return self


def _lower(value: str) -> str:
    return value.lower()


_http_url = TypeAdapter(HttpUrl)


def _validate_website(value: str) -> str:
    # Validate with HttpUrl's rules, but keep the field a plain `str` so its
    # declared type matches the value (and the DB column).
    text = str(_http_url.validate_python(value))
    if len(text) > 200:  # matches the DB column length
        raise ValueError("URL must be at most 200 characters.")
    return text


def _normalize_slug(value: Any) -> Any:
    # Runs *before* the pattern check: StringConstraints checks `pattern` against the
    # raw input, so "ACME-2" would be rejected if we relied on its `to_lower`.
    return value.strip().lower() if isinstance(value, str) else value


# Emails are compared case-insensitively: "Ann@X.com" and "ann@x.com" are one account.
# Lowercasing on input means the plain UNIQUE constraint in the DB is enough.
NormalizedEmail = Annotated[EmailStr, Field(max_length=200), AfterValidator(_lower)]

# SecretStr hides the value in repr/logs ("**********"), so a logged request model
# can't leak a password. The max length matters too: hashing a 10 MB "password"
# with Argon2 is slow, which an attacker could use to tie up the server.
Password = Annotated[SecretStr, Field(min_length=8, max_length=128)]

# For a password the user already has (login, "current password"): no minimum,
# because older accounts may predate the current rules; still capped for safety.
ExistingPassword = Annotated[SecretStr, Field(min_length=1, max_length=128)]

# Leading/trailing spaces are stripped, so "  " counts as empty and is rejected.
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]

# Only http(s) URLs are accepted, which rules out values like "javascript:alert(1)"
# that a frontend might later render as a clickable link.
WebsiteUrl = Annotated[
    str, AfterValidator(_validate_website), Field(json_schema_extra={"format": "uri"})
]

# Lowercase letters/digits in groups separated by single hyphens: "acme-inc-2".
Slug = Annotated[
    str,
    BeforeValidator(_normalize_slug),
    StringConstraints(min_length=1, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
]

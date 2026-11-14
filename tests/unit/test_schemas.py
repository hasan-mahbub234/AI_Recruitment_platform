import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.modules.auth.schemas import RefreshRequest
from app.modules.companies.schemas import (
    CompanyCreate,
    CompanyUpdate,
    MemberResponse,
    MembershipCreate,
    MembershipUpdate,
)
from app.modules.users.schemas import UserCreate, UserPasswordUpdate, UserResponse, UserUpdate

VALID_USER = {"full_name": "Ann", "email": "ann@example.com", "password": "long-enough"}


def test_user_create_normalizes_input():
    data = UserCreate(full_name="  Ann  ", email="Ann@Example.COM", password="long-enough")
    assert data.full_name == "Ann"
    assert data.email == "ann@example.com"
    assert "long-enough" not in repr(data)  # SecretStr hides it


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "short"},
        {"password": "x" * 129},
        {"full_name": "   "},
        {"email": "not-an-email"},
        {"is_superuser": True},  # mass assignment
    ],
    ids=["short-password", "long-password", "blank-name", "bad-email", "extra-field"],
)
def test_user_create_rejects(overrides):
    with pytest.raises(ValidationError):
        UserCreate.model_validate({**VALID_USER, **overrides})


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (UserUpdate, {}),
        (UserUpdate, {"full_name": None}),
        (UserUpdate, {"email": "x@example.com"}),
        (CompanyUpdate, {"name": None}),
        (CompanyUpdate, {"slug": "new-slug"}),
        (CompanyUpdate, {"status": "suspended"}),
        (MembershipUpdate, {"status": "invited"}),
        (MembershipUpdate, {"role": None}),
    ],
)
def test_patch_bodies_rejected(model, body):
    with pytest.raises(ValidationError):
        model.model_validate(body)


def test_patch_tracks_only_sent_fields():
    assert CompanyUpdate.model_validate({"website": None}).model_dump(exclude_unset=True) == {
        "website": None
    }


def test_new_password_must_differ():
    with pytest.raises(ValidationError):
        UserPasswordUpdate(current_password="same-password", new_password="same-password")


@pytest.mark.parametrize(("slug", "expected"), [("ACME-2", "acme-2"), (" acme ", "acme")])
def test_slug_is_normalized(slug, expected):
    data = CompanyCreate(name="A", email="a@example.com", slug=slug)
    assert data.slug == expected


@pytest.mark.parametrize("slug", ["Acme Inc!", "-acme", "acme--inc", "acme-"])
def test_bad_slugs_rejected(slug):
    with pytest.raises(ValidationError):
        CompanyCreate(name="A", email="a@example.com", slug=slug)


@pytest.mark.parametrize("url", ["javascript:alert(1)", "ftp://example.com", "not a url"])
def test_only_http_websites(url):
    with pytest.raises(ValidationError):
        CompanyCreate(name="A", email="a@example.com", website=url)


def test_membership_role_must_exist():
    with pytest.raises(ValidationError):
        MembershipCreate(email="b@example.com", role="king")


def test_refresh_token_length_capped():
    with pytest.raises(ValidationError):
        RefreshRequest(refresh_token="x" * 10_000)


def test_user_response_never_exposes_password_hash():
    user = SimpleNamespace(
        id=uuid.uuid4(),
        full_name="Ann",
        email="ann@example.com",
        hashed_password="$argon2id$SECRET",
        is_active=True,
        is_superuser=False,
        is_email_verified=False,
        created_at=datetime.now(UTC),
    )
    dumped = UserResponse.model_validate(user).model_dump_json()
    assert "SECRET" not in dumped and "hashed_password" not in dumped


def test_member_response_nests_user_summary():
    user = SimpleNamespace(id=uuid.uuid4(), full_name="Ann", email="ann@example.com")
    member = SimpleNamespace(user=user, role="owner", status="active", joined_at=None)
    assert set(MemberResponse.model_validate(member).user.model_dump()) == {
        "id",
        "full_name",
        "email",
    }

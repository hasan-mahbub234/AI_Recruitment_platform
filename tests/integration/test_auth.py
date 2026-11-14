import jwt
from sqlalchemy import select, text

from app.core.config import settings
from app.modules.auth.models import RefreshToken
from tests.conftest import PASSWORD, assert_error

# ------------------------------------------------------------------ register


async def test_register_returns_user_without_hash(api, client, db_session):
    user = await api.register("ann")
    assert user["email"].endswith("@example.com") and "hashed_password" not in user
    stored = await db_session.scalar(
        text("select hashed_password from users where id = :id"), {"id": user["id"]}
    )
    assert stored.startswith("$argon2id$") and PASSWORD not in stored


async def test_register_lowercases_email(client):
    r = await client.post(
        "/auth/register",
        json={"full_name": "Ann", "email": "Ann.Mixed@Example.COM", "password": PASSWORD},
    )
    assert r.json()["email"] == "ann.mixed@example.com"


async def test_duplicate_email_conflicts_case_insensitively(api, client):
    user = await api.register("ann")
    r = await client.post(
        "/auth/register",
        json={"full_name": "Other", "email": user["email"].upper(), "password": PASSWORD},
    )
    assert_error(r, 409, "email_taken")


# ------------------------------------------------------------------ login


async def test_login_returns_token_pair(api):
    user = await api.register("ann")
    tokens = await api.login(f"  {user['email'].upper()} ")
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


async def test_wrong_password_and_unknown_email_look_identical(api, client):
    user = await api.register("ann")
    wrong = await client.post(
        "/auth/login", data={"username": user["email"], "password": "wrong-password"}
    )
    unknown = await client.post(
        "/auth/login", data={"username": "nobody@example.com", "password": "wrong-password"}
    )
    e1 = assert_error(wrong, 401, "invalid_credentials")
    e2 = assert_error(unknown, 401, "invalid_credentials")
    assert e1["message"] == e2["message"]


async def test_huge_password_rejected_without_hashing(api, client):
    user = await api.register("ann")
    r = await client.post("/auth/login", data={"username": user["email"], "password": "x" * 10_000})
    assert_error(r, 401, "invalid_credentials")


async def test_deactivated_user_cannot_log_in_or_use_tokens(api, client, db_session):
    ann = await api.user("ann")
    await db_session.execute(
        text("update users set is_active = false where id = :id"), {"id": ann.id}
    )
    assert_error(await client.get("/auth/me", headers=ann.headers), 401, "invalid_token")
    r = await client.post("/auth/refresh", json={"refresh_token": ann.tokens["refresh_token"]})
    assert_error(r, 401, "invalid_refresh_token")
    r = await client.post("/auth/login", data={"username": ann.email, "password": PASSWORD})
    assert_error(r, 403, "account_disabled")


# ------------------------------------------------------------------ access tokens


async def test_me_requires_token(client):
    r = await client.get("/auth/me")
    assert_error(r, 401, "not_authenticated")
    assert r.headers["www-authenticate"] == "Bearer"


async def test_me_with_token(api, client):
    ann = await api.user("ann")
    r = await client.get("/auth/me", headers=ann.headers)
    assert r.status_code == 200 and r.json()["id"] == ann.id


async def test_tampered_and_forged_tokens_rejected(api, client):
    ann = await api.user("ann")
    token = ann.tokens["access_token"]
    head, body, sig = token.split(".")
    claims = jwt.decode(token, options={"verify_signature": False})
    for bad in (
        f"{head}.{body}.{sig[:-4]}AAAA",
        jwt.encode(claims, None, algorithm="none"),
        jwt.encode(claims, "attacker-guess-0123456789-abcdefghij", algorithm="HS256"),
    ):
        r = await client.get("/auth/me", headers={"Authorization": f"Bearer {bad}"})
        assert_error(r, 401)


# ------------------------------------------------------------------ refresh rotation


async def test_refresh_rotates_and_stores_only_hashes(api, client, db_session):
    ann = await api.user("ann")
    first = ann.tokens["refresh_token"]
    r = await client.post("/auth/refresh", json={"refresh_token": first})
    assert r.status_code == 200
    second = r.json()["refresh_token"]
    assert second != first

    rows = (
        await db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == ann.id))
    ).all()
    # Don't sort by created_at: inside one test everything is one transaction, and
    # Postgres now() is the transaction's start time, so both rows share a timestamp.
    old = next(row for row in rows if row.revoked_at is not None)
    new = next(row for row in rows if row.revoked_at is None)
    assert len(rows) == 2 and old.replaced_by_id == new.id
    assert all(first not in row.token_hash and second not in row.token_hash for row in rows)


async def test_reusing_a_rotated_token_revokes_the_whole_family(api, client):
    ann = await api.user("ann")
    old = ann.tokens["refresh_token"]
    new = (await client.post("/auth/refresh", json={"refresh_token": old})).json()["refresh_token"]

    assert_error(await client.post("/auth/refresh", json={"refresh_token": old}), 401)
    # The attacker's replay killed the legitimate newest token too.
    assert_error(await client.post("/auth/refresh", json={"refresh_token": new}), 401)


async def test_reuse_only_ends_that_device(api, client):
    ann = await api.user("ann")
    laptop = ann.tokens["refresh_token"]
    phone = (await api.login(ann.email))["refresh_token"]
    await client.post("/auth/refresh", json={"refresh_token": laptop})
    await client.post("/auth/refresh", json={"refresh_token": laptop})  # reuse on laptop
    r = await client.post("/auth/refresh", json={"refresh_token": phone})
    assert r.status_code == 200  # other device's session survives


async def test_unknown_refresh_token(client):
    assert_error(
        await client.post("/auth/refresh", json={"refresh_token": "made-up"}),
        401,
        "invalid_refresh_token",
    )


# ------------------------------------------------------------------ logout


async def test_logout_ends_session_and_is_idempotent(api, client):
    ann = await api.user("ann")
    token = ann.tokens["refresh_token"]
    assert (await client.post("/auth/logout", json={"refresh_token": token})).status_code == 204
    assert (await client.post("/auth/logout", json={"refresh_token": token})).status_code == 204
    assert_error(await client.post("/auth/refresh", json={"refresh_token": token}), 401)


async def test_logout_with_garbage_reveals_nothing(client):
    r = await client.post("/auth/logout", json={"refresh_token": "garbage"})
    assert r.status_code == 204

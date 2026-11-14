from tests.conftest import PASSWORD, assert_error


async def test_get_and_update_me(api, client):
    ann = await api.user("ann")
    assert (await client.get("/users/me", headers=ann.headers)).json()["id"] == ann.id
    r = await client.patch("/users/me", json={"full_name": "  Ann Rahman "}, headers=ann.headers)
    assert r.status_code == 200 and r.json()["full_name"] == "Ann Rahman"


async def test_cannot_escalate_or_change_email_via_patch(api, client):
    ann = await api.user("ann")
    for body in ({"is_superuser": True}, {"email": "new@example.com"}, {}):
        assert_error(await client.patch("/users/me", json=body, headers=ann.headers), 422)


async def test_change_password_requires_current_password(api, client):
    ann = await api.user("ann")
    r = await client.post(
        "/users/me/password",
        json={"current_password": "not-my-password", "new_password": "brand-new-password"},
        headers=ann.headers,
    )
    assert_error(r, 400, "invalid_password")


async def test_change_password_logs_out_every_device(api, client):
    ann = await api.user("ann")
    phone = await api.login(ann.email)
    r = await client.post(
        "/users/me/password",
        json={"current_password": PASSWORD, "new_password": "brand-new-password"},
        headers=ann.headers,
    )
    assert r.status_code == 204
    for token in (ann.tokens["refresh_token"], phone["refresh_token"]):
        assert_error(await client.post("/auth/refresh", json={"refresh_token": token}), 401)

    old = await client.post("/auth/login", data={"username": ann.email, "password": PASSWORD})
    assert_error(old, 401)
    await api.login(ann.email, "brand-new-password")

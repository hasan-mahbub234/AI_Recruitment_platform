import uuid

import pytest
from sqlalchemy import text

from tests.conftest import assert_error

# ------------------------------------------------------------------ companies


async def test_creator_becomes_owner(api, client):
    ann = await api.user("ann")
    company = await api.company(ann, "Acme Inc")
    assert company["my_role"] == "owner" and company["slug"] == "acme-inc"
    members = (await client.get(f"/companies/{company['id']}/members", headers=ann.headers)).json()
    assert [(m["user"]["id"], m["role"]) for m in members["items"]] == [(ann.id, "owner")]


async def test_colliding_slugs_get_suffixes(api):
    ann = await api.user("ann")
    assert (await api.company(ann, "Acme Inc"))["slug"] == "acme-inc"
    assert (await api.company(ann, "ACME inc!"))["slug"] == "acme-inc-2"
    assert (await api.company(ann, "acme  INC"))["slug"] == "acme-inc-3"


async def test_duplicate_company_name_conflicts(api, client):
    ann = await api.user("ann")
    await api.company(ann, "Acme Inc")
    r = await client.post(
        "/companies", json={"name": "Acme Inc", "email": "x@example.com"}, headers=ann.headers
    )
    assert_error(r, 409, "company_name_taken")


async def test_list_shows_only_my_companies(api, client):
    ann, bob = await api.user("ann"), await api.user("bob")
    mine = await api.company(ann)
    await api.company(bob)
    r = await client.get("/companies", headers=ann.headers)
    assert [(c["id"], c["my_role"]) for c in r.json()] == [(mine["id"], "owner")]


async def test_update_company_keeps_slug(api, client):
    ann = await api.user("ann")
    company = await api.company(ann, "Acme Inc")
    r = await client.patch(
        f"/companies/{company['id']}",
        json={"name": "Acme Group", "website": "https://acme.example.com"},
        headers=ann.headers,
    )
    assert r.json()["name"] == "Acme Group" and r.json()["slug"] == "acme-inc"


# ------------------------------------------------------------------ tenant isolation


async def test_outsider_gets_404_everywhere(api, client):
    ann, cat, bob = await api.user("ann"), await api.user("cat"), await api.user("bob")
    company = await api.company(ann)
    await api.add_member(company["id"], ann, bob, "interviewer")
    base, members = f"/companies/{company['id']}", f"/companies/{company['id']}/members"
    calls = [
        ("GET", base, None),
        ("PATCH", base, {"website": "https://evil.example.com"}),
        ("GET", members, None),
        ("POST", members, {"email": cat.email, "role": "owner"}),
        ("PATCH", f"{members}/{bob.id}", {"role": "admin"}),
        ("DELETE", f"{members}/{bob.id}", None),
    ]
    for method, path, body in calls:
        assert_error(await client.request(method, path, json=body, headers=cat.headers), 404)


async def test_real_and_random_company_ids_look_the_same(api, client):
    ann, cat = await api.user("ann"), await api.user("cat")
    company = await api.company(ann)
    real = assert_error(await client.get(f"/companies/{company['id']}", headers=cat.headers), 404)
    fake = assert_error(await client.get(f"/companies/{uuid.uuid4()}", headers=cat.headers), 404)
    assert (real["code"], real["message"]) == (fake["code"], fake["message"])


async def test_member_of_another_company_cannot_be_targeted(api, client):
    ann, cat = await api.user("ann"), await api.user("cat")
    ann_co = await api.company(ann)
    cat_co = await api.company(cat)
    # cat owns cat_co, but ann isn't a member there: no reaching ann through it.
    r = await client.patch(
        f"/companies/{cat_co['id']}/members/{ann.id}", json={"role": "admin"}, headers=cat.headers
    )
    assert_error(r, 404)
    assert ann_co  # ann's own company untouched


# ------------------------------------------------------------------ role matrix

# What each role may do: (GET company, PATCH company, list members, add member)
MATRIX = {
    "admin": (200, 200, 200, 201),
    "recruiter": (200, 403, 200, 403),
    "hiring_manager": (200, 403, 200, 403),
    "interviewer": (200, 403, 403, 403),
}


@pytest.mark.parametrize("role", list(MATRIX))
async def test_role_matrix(api, client, role):
    ann, actor, newbie = await api.user("ann"), await api.user("actor"), await api.user("newbie")
    company = await api.company(ann)
    await api.add_member(company["id"], ann, actor, role)
    cid = company["id"]
    got = (
        (await client.get(f"/companies/{cid}", headers=actor.headers)).status_code,
        (
            await client.patch(
                f"/companies/{cid}",
                json={"website": "https://x.example.com"},
                headers=actor.headers,
            )
        ).status_code,
        (await client.get(f"/companies/{cid}/members", headers=actor.headers)).status_code,
        (
            await client.post(
                f"/companies/{cid}/members",
                json={"email": newbie.email, "role": "interviewer"},
                headers=actor.headers,
            )
        ).status_code,
    )
    assert got == MATRIX[role]


# ------------------------------------------------------------------ members


async def test_add_member_errors(api, client):
    ann, bob = await api.user("ann"), await api.user("bob")
    company = await api.company(ann)
    url = f"/companies/{company['id']}/members"
    await api.add_member(company["id"], ann, bob, "recruiter")
    r = await client.post(url, json={"email": bob.email, "role": "admin"}, headers=ann.headers)
    assert_error(r, 409, "already_member")
    r = await client.post(
        url, json={"email": "ghost@example.com", "role": "admin"}, headers=ann.headers
    )
    assert_error(r, 404, "user_not_found")


async def test_admin_cannot_touch_owners(api, client):
    ann, dan, cat = await api.user("ann"), await api.user("dan"), await api.user("cat")
    company = await api.company(ann)
    await api.add_member(company["id"], ann, dan, "admin")
    url = f"/companies/{company['id']}/members"
    checks = [
        client.post(url, json={"email": cat.email, "role": "owner"}, headers=dan.headers),
        client.patch(f"{url}/{ann.id}", json={"role": "recruiter"}, headers=dan.headers),
        client.delete(f"{url}/{ann.id}", headers=dan.headers),
        client.patch(f"{url}/{dan.id}", json={"role": "owner"}, headers=dan.headers),
    ]
    for call in checks:
        assert_error(await call, 403, "owner_required")


async def test_admin_manages_non_owners(api, client):
    ann, dan, bob = await api.user("ann"), await api.user("dan"), await api.user("bob")
    company = await api.company(ann)
    await api.add_member(company["id"], ann, dan, "admin")
    await api.add_member(company["id"], ann, bob, "interviewer")
    url = f"/companies/{company['id']}/members/{bob.id}"
    r = await client.patch(url, json={"role": "recruiter"}, headers=dan.headers)
    assert r.json()["role"] == "recruiter"
    r = await client.patch(url, json={"status": "suspended"}, headers=dan.headers)
    assert r.json()["status"] == "suspended"
    # A suspended member loses access completely.
    assert_error(await client.get(f"/companies/{company['id']}", headers=bob.headers), 404)
    assert (await client.delete(url, headers=dan.headers)).status_code == 204


async def test_members_pagination(api, client):
    ann = await api.user("ann")
    company = await api.company(ann)
    for name in ("b", "c", "d"):
        await api.add_member(company["id"], ann, await api.user(name), "interviewer")
    url = f"/companies/{company['id']}/members"
    page = (await client.get(f"{url}?limit=2&offset=2", headers=ann.headers)).json()
    assert page["total"] == 4 and len(page["items"]) == 2 and page["offset"] == 2
    assert_error(await client.get(f"{url}?limit=500", headers=ann.headers), 422)


# ------------------------------------------------------------------ last owner


@pytest.mark.parametrize(
    "action",
    [
        ("PATCH", {"role": "admin"}),
        ("PATCH", {"status": "suspended"}),
        ("DELETE", None),
    ],
    ids=["demote", "suspend", "leave"],
)
async def test_last_owner_is_protected(api, client, action):
    ann = await api.user("ann")
    company = await api.company(ann)
    method, body = action
    r = await client.request(
        method, f"/companies/{company['id']}/members/{ann.id}", json=body, headers=ann.headers
    )
    assert_error(r, 409, "last_owner")


async def test_owner_can_leave_after_handing_over(api, client):
    ann, dan = await api.user("ann"), await api.user("dan")
    company = await api.company(ann)
    await api.add_member(company["id"], ann, dan, "owner")
    url = f"/companies/{company['id']}/members/{ann.id}"
    assert (await client.delete(url, headers=ann.headers)).status_code == 204
    assert_error(await client.get(f"/companies/{company['id']}", headers=ann.headers), 404)


async def test_any_member_can_leave(api, client):
    ann, bob = await api.user("ann"), await api.user("bob")
    company = await api.company(ann)
    await api.add_member(company["id"], ann, bob, "interviewer")
    r = await client.delete(f"/companies/{company['id']}/members/{bob.id}", headers=bob.headers)
    assert r.status_code == 204


# ------------------------------------------------------------------ platform admin


async def test_suspension_by_super_admin(api, client, db_session):
    ann, sam = await api.user("ann"), await api.user("sam")
    await db_session.execute(
        text("update users set is_superuser = true where id = :id"), {"id": sam.id}
    )
    company = await api.company(ann)
    url = f"/admin/companies/{company['id']}/status"

    assert_error(await client.patch(url, json={"status": "suspended"}, headers=ann.headers), 403)
    r = await client.patch(url, json={"status": "suspended"}, headers=sam.headers)
    assert r.json()["status"] == "suspended"
    r = await client.get(f"/companies/{company['id']}", headers=ann.headers)
    assert_error(r, 403, "company_suspended")
    # No super-admin bypass into tenant data.
    assert_error(await client.get(f"/companies/{company['id']}", headers=sam.headers), 404)

    await client.patch(url, json={"status": "active"}, headers=sam.headers)
    assert (await client.get(f"/companies/{company['id']}", headers=ann.headers)).status_code == 200


async def test_admin_endpoint_unknown_company(api, client, db_session):
    sam = await api.user("sam")
    await db_session.execute(
        text("update users set is_superuser = true where id = :id"), {"id": sam.id}
    )
    r = await client.patch(
        f"/admin/companies/{uuid.uuid4()}/status", json={"status": "active"}, headers=sam.headers
    )
    assert_error(r, 404)

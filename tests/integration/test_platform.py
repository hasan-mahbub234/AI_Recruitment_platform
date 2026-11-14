"""Cross-cutting behaviour: health, error shape, request IDs, migrations."""

from alembic import command

from tests.conftest import alembic_config, assert_error


async def test_health(client):
    r = await client.get("http://test/health")
    assert r.status_code == 200 and r.json()["status"] == "healthy"


async def test_database_health(client):
    r = await client.get("http://test/health/database")
    assert r.status_code == 200 and r.json()["status"] == "connected"


async def test_unknown_route_uses_error_shape(client):
    assert_error(await client.get("/does-not-exist"), 404, "not_found")


async def test_wrong_method_uses_error_shape(client):
    assert_error(await client.delete("/auth/me"), 405, "method_not_allowed")


async def test_validation_error_never_echoes_input(client):
    r = await client.post(
        "/auth/register",
        json={"full_name": "A", "email": "a@example.com", "password": "secret1"},
    )
    error = assert_error(r, 422, "validation_error")
    assert "secret1" not in r.text
    assert error["details"][0]["loc"] == ["body", "password"]


async def test_request_id_generated_and_returned(client):
    r = await client.get("/does-not-exist")
    rid = r.headers["x-request-id"]
    assert len(rid) == 32 and r.json()["error"]["request_id"] == rid


async def test_safe_request_id_is_reused_unsafe_is_replaced(client):
    r = await client.get("http://test/health", headers={"X-Request-ID": "trace-123"})
    assert r.headers["x-request-id"] == "trace-123"
    r = await client.get("http://test/health", headers={"X-Request-ID": "bad id\tINJECT"})
    assert r.headers["x-request-id"] != "bad id\tINJECT"


def test_models_and_migrations_have_no_drift():
    # Fails if a model changed without a matching migration.
    command.check(alembic_config())

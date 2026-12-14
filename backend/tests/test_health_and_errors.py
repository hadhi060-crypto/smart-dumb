from app import create_app
from support import TEST_URL


def test_health_ok(app):
    r = app.test_client().get("/api/v1/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok", "database": "ok", "version": "v1"}
    assert r.headers["X-Request-ID"]


def test_health_503_when_db_down():
    bad = create_app({"DATABASE_URL": "postgresql+psycopg://postgres:pw@localhost:1/none",
                      "SECRET_KEY": "x", "RATELIMIT_ENABLED": False})
    r = bad.test_client().get("/api/v1/health")
    assert r.status_code == 503
    assert r.get_json()["error"]["code"] == "database_unavailable"


def test_request_id_is_honoured(app):
    r = app.test_client().get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"


def test_openapi_docs_load(app):
    c = app.test_client()
    assert c.get("/api/v1/docs").status_code == 200
    spec = c.get("/api/v1/openapi.json").get_json()
    assert "/api/v1/health" in spec["paths"] and "/api/v1/auth/login" in spec["paths"]


def test_error_shape_unknown_route(app):
    r = app.test_client().get("/api/v1/nope")
    assert r.status_code == 404
    err = r.get_json()["error"]
    assert set(err) == {"code", "message", "details"}


def test_validation_error_shape(app):
    r = app.test_client().post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert r.status_code == 422
    assert r.get_json()["error"]["code"] == "validation_error"

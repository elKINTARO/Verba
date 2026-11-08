from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import ConflictError, NotFoundError, register_exception_handlers


def _client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/conflict")
    async def _conflict():
        raise ConflictError("email already registered")

    @app.get("/missing")
    async def _missing():
        raise NotFoundError()

    return TestClient(app, raise_server_exceptions=False)


def test_app_error_maps_to_status_and_body():
    resp = _client().get("/conflict")
    assert resp.status_code == 409
    assert resp.json() == {"error": {"code": "conflict", "message": "email already registered"}}


def test_message_defaults_to_code():
    resp = _client().get("/missing")
    assert resp.status_code == 404
    assert resp.json()["error"] == {"code": "not_found", "message": "not_found"}


def test_a_path_nobody_serves_answers_in_the_client_envelope():
    resp = _client().get("/nowhere")
    assert resp.status_code == 404
    assert resp.json() == {"error": {"code": "not_found", "message": "not_found"}}


def test_a_wrong_method_answers_in_the_client_envelope_and_keeps_allow():
    resp = _client().delete("/missing")
    assert resp.status_code == 405
    assert resp.json()["error"]["code"] == "method_not_allowed"
    assert resp.headers["allow"] == "GET"

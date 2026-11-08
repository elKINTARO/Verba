import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.security import SESSION_COOKIE
from app.main import app
from conftest import allow_phone_sync, next_test_phone, signup_sync, sms_capture


@pytest.fixture(scope="module")
def client():
    from app.core.config import settings

    was = settings.role
    settings.role = "api"
    with TestClient(app) as test_client:
        yield test_client
    settings.role = was


def _as_cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"{SESSION_COOKIE}={token}"}


def _session_cookie_header(response) -> str:
    for raw in response.headers.get_list("set-cookie"):
        if raw.startswith(f"{SESSION_COOKIE}="):
            return raw
    raise AssertionError("the response set no session cookie")


def test_verify_hands_the_browser_a_cookie_its_javascript_cannot_read(client):
    phone = next_test_phone()
    allow_phone_sync(phone)
    client.post("/api/auth/phone/request-code", json={"phone": phone})

    response = client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": sms_capture.last_code()}
    )

    raw = _session_cookie_header(response).lower()
    assert "httponly" in raw, "script could read the session"
    assert "secure" in raw, "the session would ride a cleartext connection"
    assert "samesite=lax" in raw, "another site could drive a state-changing request"
    client.cookies.clear()


def test_the_cookie_outlives_nothing_and_nothing_outlives_it(client):
    from app.core.config import settings

    phone = next_test_phone()
    allow_phone_sync(phone)
    client.post("/api/auth/phone/request-code", json={"phone": phone})

    response = client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": sms_capture.last_code()}
    )

    raw = _session_cookie_header(response).lower()
    assert f"max-age={settings.access_token_expire_minutes * 60}" in raw
    client.cookies.clear()


def test_the_cookie_alone_signs_a_request_in(client):
    token, user_id = signup_sync(client, "Olena")

    response = client.get("/api/users/me", headers=_as_cookie(token))

    assert response.status_code == 200
    assert response.json()["id"] == user_id


def test_a_bearer_header_beats_a_cookie_from_someone_else(client):
    a_token, a_id = signup_sync(client, "Olena")
    b_token, _ = signup_sync(client, "Pierre")

    response = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {a_token}", **_as_cookie(b_token)},
    )

    assert response.json()["id"] == a_id


def test_logout_drops_the_cookie(client):
    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert "max-age=0" in _session_cookie_header(response).lower()


def test_signing_out_everywhere_kills_the_cookie_session_too(client):
    token, _ = signup_sync(client, "Olena")
    assert client.get("/api/users/me", headers=_as_cookie(token)).status_code == 200

    client.post("/api/users/me/logout-all", headers={"Authorization": f"Bearer {token}"})

    assert client.get("/api/users/me", headers=_as_cookie(token)).status_code == 401


def test_the_socket_takes_the_cookie_when_the_auth_frame_has_no_token(client):
    token, _ = signup_sync(client, "Olena")

    with client.websocket_connect("/api/ws", headers=_as_cookie(token)) as ws:
        ws.send_json({"type": "auth", "payload": {}})

        assert ws.receive_json()["type"] == "presence.snapshot"


def test_the_socket_still_refuses_a_caller_with_neither(client):
    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "payload": {}})

        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_the_browser_session_is_shorter_than_the_phones(monkeypatch):
    import datetime as dt

    import jwt

    from app.core.config import Settings, settings
    from app.core.security import WEB_SESSION_MINUTES, set_session_cookie

    shipped = Settings.model_fields["access_token_expire_minutes"].default
    monkeypatch.setattr(settings, "access_token_expire_minutes", shipped)
    assert WEB_SESSION_MINUTES < shipped

    class _Recorder:
        def __init__(self):
            self.kwargs = {}

        def set_cookie(self, name, value, **kwargs):
            self.kwargs = {"name": name, "value": value, **kwargs}

    recorder = _Recorder()
    set_session_cookie(recorder, "8d2f0a3e-0000-0000-0000-000000000000", 3)

    payload = jwt.decode(
        recorder.kwargs["value"],
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
    )
    lifetime = payload["exp"] - int(dt.datetime.now(dt.timezone.utc).timestamp())

    assert payload["ver"] == 3
    assert recorder.kwargs["max_age"] == WEB_SESSION_MINUTES * 60
    assert abs(lifetime - WEB_SESSION_MINUTES * 60) <= 2
    assert abs(lifetime - recorder.kwargs["max_age"]) <= 2

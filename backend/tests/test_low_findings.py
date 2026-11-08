import uuid

import jwt
import pytest

from app.core.config import settings
from app.core.errors import ForbiddenError
from app.core.security import create_access_token, decode_access_token
from app.services import phone_auth
from app.services.phone_auth import _MAX_SENDS, _sends_key, request_code

from conftest import signup


def test_l4_the_forbidden_error_does_not_shadow_the_builtin():
    assert ForbiddenError is not PermissionError
    assert not issubclass(ForbiddenError, PermissionError)
    with pytest.raises(PermissionError):
        try:
            raise PermissionError("a real filesystem denial")
        except ForbiddenError:  # must NOT catch it
            pytest.fail("the app error swallowed the builtin")


def test_l5_a_token_without_exp_is_refused():
    forged = jwt.encode(
        {"sub": "someone", "ver": 0}, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )
    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(forged)


def test_l5_a_token_without_sub_is_refused():
    forged = jwt.encode(
        {"exp": 9999999999, "ver": 0}, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )
    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(forged)


def test_l5_a_normal_token_still_decodes():
    claims = decode_access_token(create_access_token("user-1", token_version=3))
    assert claims["sub"] == "user-1" and claims["ver"] == 3


class _BrokenGateway:
    async def send(self, phone, message):
        raise RuntimeError("gateway unavailable")


class _WorkingGateway:
    def __init__(self):
        self.sent = []

    async def send(self, phone, message):
        self.sent.append((phone, message))


async def _issue(session, phone, sender, language=None):
    from app.services import allowlist

    await allowlist.add(session, phone, None, None)
    await request_code(session, phone, sender, language)


async def test_l2_a_gateway_failure_does_not_burn_a_send_attempt(session):
    from app.core.redis import redis_client

    phone = f"+38050{uuid.uuid4().int % 10_000_000:07d}"
    await redis_client.delete(_sends_key(phone))

    for _ in range(_MAX_SENDS):
        with pytest.raises(RuntimeError):
            await _issue(session, phone, _BrokenGateway())

    working = _WorkingGateway()
    await _issue(session, phone, working)
    assert len(working.sent) == 1
    assert int(await redis_client.get(_sends_key(phone))) == 1
    await redis_client.delete(_sends_key(phone))


async def test_l2_successful_sends_still_count(session):
    from app.core.redis import redis_client

    phone = f"+38050{uuid.uuid4().int % 10_000_000:07d}"
    await redis_client.delete(_sends_key(phone))
    gateway = _WorkingGateway()

    for _ in range(_MAX_SENDS):
        await _issue(session, phone, gateway)
    with pytest.raises(Exception) as excinfo:
        await _issue(session, phone, gateway)

    assert "too many" in str(excinfo.value)
    assert len(gateway.sent) == _MAX_SENDS
    await redis_client.delete(_sends_key(phone))


@pytest.mark.parametrize("blank", ["   ", "\t", "​  "])
def test_l6_a_whitespace_display_name_is_rejected(blank):
    from pydantic import ValidationError

    from app.schemas.user import UserUpdate

    with pytest.raises(ValidationError):
        UserUpdate(display_name=blank)


def test_l6_a_padded_display_name_is_trimmed_not_rejected():
    from app.schemas.user import UserUpdate

    body = UserUpdate(display_name="  Ада  ")
    assert body.display_name == "Ада"


async def test_l7_an_unexpected_error_answers_in_the_clients_error_shape(session, monkeypatch):
    from httpx import ASGITransport, AsyncClient

    from app.api.deps import get_session
    from app.main import app
    from app.services import contacts as contacts_service

    async def _boom(*args, **kwargs):
        raise RuntimeError("a secret internal detail")

    async def _use_test_session():
        yield session

    app.dependency_overrides[get_session] = _use_test_session
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            _, auth = await signup(client)
            monkeypatch.setattr(contacts_service, "list_contacts", _boom)
            response = await client.get("/api/contacts", headers=auth)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "internal server error"}
    }
    assert "secret internal detail" not in response.text

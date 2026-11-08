import re

import pytest
import pytest_asyncio

from app.core.errors import BadRequestError
from app.api.deps import get_sms_sender, rate_limit_phone_request, rate_limit_phone_verify
from app.core.phone import normalize_phone
from app.core.redis import redis_client
from app.main import app
from conftest import allow_phone


class _CaptureSender:

    def __init__(self):
        self.messages: list[tuple[str, str]] = []

    async def send(self, phone: str, message: str) -> None:
        self.messages.append((phone, message))

    def last_code(self) -> str:
        return re.search(r"\d{4,8}", self.messages[-1][1]).group()


@pytest_asyncio.fixture
async def sms(client):
    sender = _CaptureSender()
    app.dependency_overrides[get_sms_sender] = lambda: sender
    app.dependency_overrides[rate_limit_phone_request] = lambda: None
    app.dependency_overrides[rate_limit_phone_verify] = lambda: None
    yield sender
    for dep in (get_sms_sender, rate_limit_phone_request, rate_limit_phone_verify):
        app.dependency_overrides.pop(dep, None)


_counter = iter(range(1000, 9999))


def _phone() -> str:
    return f"+1415555{next(_counter)}"


async def _allowed_phone() -> str:
    phone = _phone()
    await allow_phone(phone)
    return phone


async def test_new_number_registers_and_returns_a_token(client, sms):
    phone = await _allowed_phone()
    r = await client.post("/api/auth/phone/request-code", json={"phone": phone})
    assert r.status_code == 204

    code = sms.last_code()
    v = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": code})
    assert v.status_code == 200
    body = v.json()
    assert body["is_new_user"] is True
    assert body["user"]["phone"] == phone
    assert body["access_token"]


async def test_returning_number_is_not_new(client, sms):
    phone = await _allowed_phone()
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    first = await client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": sms.last_code()}
    )
    first_id = first.json()["user"]["id"]

    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    second = await client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": sms.last_code()}
    )
    assert second.json()["is_new_user"] is False
    assert second.json()["user"]["id"] == first_id


async def test_wrong_code_is_rejected(client, sms):
    phone = await _allowed_phone()
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    r = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": "000000"})
    assert r.status_code == 401


async def test_code_is_single_use(client, sms):
    phone = await _allowed_phone()
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    code = sms.last_code()
    assert (await client.post("/api/auth/phone/verify", json={"phone": phone, "code": code})).status_code == 200
    again = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": code})
    assert again.status_code == 401


async def test_attempts_are_capped_then_the_code_burns(client, sms):
    phone = await _allowed_phone()
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    real = sms.last_code()

    for _ in range(5):
        await client.post("/api/auth/phone/verify", json={"phone": phone, "code": "111111"})
    blocked = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": real})
    assert blocked.status_code == 429


async def test_verify_without_requesting_fails(client, sms):
    phone = await _allowed_phone()

    r = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": "123456"})

    assert r.status_code == 401


async def test_malformed_phone_is_400(client, sms):
    r = await client.post("/api/auth/phone/request-code", json={"phone": "4155550100"})
    assert r.status_code == 400


async def test_formatted_number_normalizes():
    assert normalize_phone("+1 (415) 555-0199") == "+14155550199"
    assert normalize_phone(" +380 67 123 45 67 ") == "+380671234567"


async def test_losing_the_create_race_returns_the_existing_user(client, sms, monkeypatch):
    from app.services import phone_auth

    phone = await _allowed_phone()
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    code = sms.last_code()

    first = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": code})
    assert first.status_code == 200
    winner_id = first.json()["user"]["id"]

    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    code2 = sms.last_code()

    real = phone_auth._user_by_phone
    calls = []

    async def blind_once(session, p):
        calls.append(p)
        return None if len(calls) == 1 else await real(session, p)

    monkeypatch.setattr(phone_auth, "_user_by_phone", blind_once)

    r = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": code2})
    assert r.status_code == 200
    assert r.json()["is_new_user"] is False
    assert r.json()["user"]["id"] == winner_id
    assert len(calls) == 2


async def test_the_sms_arrives_in_the_language_the_caller_is_reading(client, sms):
    phone = await _allowed_phone()

    r = await client.post("/api/auth/phone/request-code", json={"phone": phone, "language": "uk"})

    assert r.status_code == 204
    assert "код підтвердження" in sms.messages[-1][1]


async def test_an_older_client_that_sends_no_language_still_works(client, sms):
    phone = await _allowed_phone()

    r = await client.post("/api/auth/phone/request-code", json={"phone": phone})

    assert r.status_code == 204
    assert "verification code" in sms.messages[-1][1]


async def test_a_language_we_do_not_ship_still_sends_the_code(client, sms):
    phone = await _allowed_phone()

    r = await client.post("/api/auth/phone/request-code", json={"phone": phone, "language": "pt"})

    assert r.status_code == 204
    assert "verification code" in sms.messages[-1][1]


async def test_an_absurd_language_value_is_still_bounded(client, sms):
    phone = await _allowed_phone()

    r = await client.post(
        "/api/auth/phone/request-code", json={"phone": phone, "language": "x" * 500}
    )

    assert r.status_code == 422
    assert sms.messages == []


async def test_a_send_counter_stranded_without_a_clock_gets_one_back(client, sms):
    phone = await _allowed_phone()
    await redis_client.set(f"otp:sends:{phone}", 1)

    r = await client.post("/api/auth/phone/request-code", json={"phone": phone})

    assert r.status_code == 204
    assert 0 < await redis_client.ttl(f"otp:sends:{phone}") <= 3600


async def test_an_attempt_counter_stranded_without_a_clock_gets_one_back(client, sms):
    phone = await _allowed_phone()
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    await redis_client.set(f"otp:attempts:{phone}", 1)

    await client.post("/api/auth/phone/verify", json={"phone": phone, "code": "000000"})

    assert 0 < await redis_client.ttl(f"otp:attempts:{phone}") <= 600


async def test_a_counter_never_exists_without_its_clock_even_when_redis_fails_midway(
    client, sms, monkeypatch
):
    phone = await _allowed_phone()

    async def blip(*args, **kwargs):
        raise ConnectionError("redis went away")

    monkeypatch.setattr(redis_client, "expire", blip)
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    monkeypatch.undo()

    assert await redis_client.ttl(f"otp:sends:{phone}") != -1


async def test_a_number_written_with_digits_from_another_script_is_refused():
    for raw in ["+1234567٨", "+38050123456٧", "+３８０５０１２３４５６７"]:
        with pytest.raises(BadRequestError):
            normalize_phone(raw)


async def test_a_non_breaking_space_is_still_only_spacing():
    assert normalize_phone("+1 415 555 0199") == "+14155550199"


async def test_a_stored_code_is_not_hashed_under_the_key_that_signs_sessions():
    import hashlib
    import hmac

    from app.core.config import settings
    from app.services.phone_auth import _hash_code

    with_signing_key = hmac.new(settings.jwt_secret.encode(), b"123456", hashlib.sha256).hexdigest()

    assert _hash_code("123456") != with_signing_key
    assert _hash_code("123456") == _hash_code("123456")


class TestAcceptedRisks:
    async def test_whoever_knows_a_number_can_spend_its_hour_of_codes(self, client, sms):
        phone = await _allowed_phone()

        for _ in range(5):
            assert (
                await client.post("/api/auth/phone/request-code", json={"phone": phone})
            ).status_code == 204
        owner = await client.post("/api/auth/phone/request-code", json={"phone": phone})

        assert owner.status_code == 429
        assert len([m for m in sms.messages if m[0] == phone]) == 5

    async def test_whoever_knows_a_number_can_burn_the_code_its_owner_is_holding(
        self, client, sms
    ):
        phone = await _allowed_phone()
        await client.post("/api/auth/phone/request-code", json={"phone": phone})
        owners_code = sms.last_code()

        for _ in range(6):
            await client.post("/api/auth/phone/verify", json={"phone": phone, "code": "000000"})
        owner = await client.post("/api/auth/phone/verify", json={"phone": phone, "code": owners_code})

        assert owner.status_code == 401

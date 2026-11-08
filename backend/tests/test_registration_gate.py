import re

import pytest
from sqlalchemy import select

from app.core.errors import AuthError, NoAccessError
from app.models import User
from app.core.redis import redis_client
from app.services import allowlist
from app.services.phone_auth import _sends_key, request_code, verify_code

from conftest import allow_phone, next_test_phone, signup


class _Sender:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    async def send(self, phone: str, message: str) -> None:
        self.sent.append((phone, message))


async def test_an_unlisted_number_gets_no_sms_at_all(session):
    sender = _Sender()
    phone = next_test_phone()

    with pytest.raises(NoAccessError):
        await request_code(session, phone, sender)

    assert sender.sent == []


async def test_an_unlisted_number_does_not_even_touch_the_send_counter(session):
    sender = _Sender()
    phone = next_test_phone()
    await redis_client.delete(_sends_key(phone))

    with pytest.raises(NoAccessError):
        await request_code(session, phone, sender)

    assert await redis_client.get(_sends_key(phone)) is None


async def test_a_listed_number_goes_through(session):
    sender = _Sender()
    phone = next_test_phone()
    await allow_phone(phone)

    await request_code(session, phone, sender)

    assert len(sender.sent) == 1
    await redis_client.delete(_sends_key(phone))


async def test_the_answer_names_the_real_reason(session):
    with pytest.raises(NoAccessError) as excinfo:
        await request_code(session, next_test_phone(), _Sender())

    assert excinfo.value.code == "no_access"
    assert excinfo.value.status == 403


async def test_removing_a_number_shuts_the_door_again(session):
    sender = _Sender()
    phone = next_test_phone()
    await allow_phone(phone)
    await request_code(session, phone, sender)
    await redis_client.delete(_sends_key(phone))

    await allowlist.remove(session, phone)
    await session.commit()

    with pytest.raises(NoAccessError):
        await request_code(session, phone, sender)
    assert len(sender.sent) == 1


async def test_the_endpoint_answers_403_and_sends_nothing(client, capture_sms):
    phone = next_test_phone()
    before = len(capture_sms.messages)

    response = await client.post("/api/auth/phone/request-code", json={"phone": phone})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "no_access"
    assert len(capture_sms.messages) == before


async def _revoke(phone: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from conftest import TEST_DATABASE_URL

    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM allowed_phones WHERE phone = :phone"), {"phone": phone}
            )
    finally:
        await engine.dispose()


async def test_a_number_revoked_between_the_code_and_its_use_is_refused(session):
    sender = _Sender()
    phone = next_test_phone()
    await allow_phone(phone)
    await request_code(session, phone, sender)
    code = re.search(r"\d{4,8}", sender.sent[-1][1]).group()

    await allowlist.remove(session, phone)
    await session.commit()

    with pytest.raises(NoAccessError):
        await verify_code(session, phone, code)

    await redis_client.delete(_sends_key(phone))


async def test_the_revoked_number_gets_no_account(session):
    sender = _Sender()
    phone = next_test_phone()
    await allow_phone(phone)
    await request_code(session, phone, sender)
    code = re.search(r"\d{4,8}", sender.sent[-1][1]).group()
    await allowlist.remove(session, phone)
    await session.commit()

    with pytest.raises(NoAccessError):
        await verify_code(session, phone, code)

    assert await session.scalar(select(User).where(User.phone == phone)) is None
    await redis_client.delete(_sends_key(phone))


async def test_a_revoked_number_is_told_the_truth_not_that_its_code_is_wrong(session):
    sender = _Sender()
    phone = next_test_phone()
    await allow_phone(phone)
    await request_code(session, phone, sender)
    await allowlist.remove(session, phone)
    await session.commit()

    with pytest.raises(NoAccessError) as excinfo:
        await verify_code(session, phone, "123456")

    assert excinfo.value.code == "no_access"
    await redis_client.delete(_sends_key(phone))


async def test_verify_answers_nothing_about_a_number_that_never_asked_for_a_code(session):
    listed, unlisted = next_test_phone(), next_test_phone()
    await allow_phone(listed)

    with pytest.raises(AuthError) as for_listed:
        await verify_code(session, listed, "123456")
    with pytest.raises(AuthError) as for_unlisted:
        await verify_code(session, unlisted, "123456")

    assert for_listed.value.code == for_unlisted.value.code == "unauthorized"
    assert for_listed.value.message == for_unlisted.value.message


async def test_an_existing_account_cannot_sign_in_again_once_revoked(client, capture_sms):
    _, auth = await signup(client)
    me = (await client.get("/api/users/me", headers=auth)).json()

    await client.post("/api/auth/phone/request-code", json={"phone": me["phone"]})
    code = capture_sms.last_code()
    await _revoke(me["phone"])

    response = await client.post(
        "/api/auth/phone/verify", json={"phone": me["phone"], "code": code}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "no_access"

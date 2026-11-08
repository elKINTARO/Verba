import pytest
from sqlalchemy import select, text

from app.models import Device
from app.services import devices as devices_service
from app.services.presence import hub
from conftest import is_listed_elsewhere, next_test_phone, signup

TOKEN = "ExponentPushToken[rrrrrrrrrrrrrrrrrrrrrr]"


async def _victim(client, session) -> tuple[str, dict[str, str], str]:
    user_id, auth = await signup(client, "On the way out")
    await client.post("/api/devices", json={"push_token": TOKEN, "platform": "ios"}, headers=auth)
    phone = await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": user_id})
    return user_id, auth, phone


async def _revoke(client, admin_auth, phone):
    return await client.request(
        "DELETE", "/api/admin/allowed-phones", json={"phone": phone}, headers=admin_auth
    )


async def test_they_cannot_sign_in_again(client, admin, session):
    _, admin_auth = admin
    _, _, phone = await _victim(client, session)

    await _revoke(client, admin_auth, phone)

    r = await client.post("/api/auth/phone/request-code", json={"phone": phone})
    assert r.status_code == 403


async def test_the_token_in_their_hand_stops_working(client, admin, session):
    _, admin_auth = admin
    _, victim_auth, phone = await _victim(client, session)
    assert (await client.get("/api/users/me", headers=victim_auth)).status_code == 200

    await _revoke(client, admin_auth, phone)

    assert (await client.get("/api/users/me", headers=victim_auth)).status_code == 401


async def test_their_phone_stops_buzzing(client, admin, session):
    _, admin_auth = admin
    victim_id, _, phone = await _victim(client, session)

    await _revoke(client, admin_auth, phone)

    rows = (await session.execute(select(Device).where(Device.user_id == victim_id))).scalars().all()
    assert rows == []


async def test_the_open_socket_is_told_at_once(client, admin, session, monkeypatch):
    _, admin_auth = admin
    victim_id, _, phone = await _victim(client, session)
    sent: list[tuple] = []

    async def spy(user_ids, frame):
        sent.append((set(map(str, user_ids)), frame))

    monkeypatch.setattr(hub, "send_to_users", spy)

    await _revoke(client, admin_auth, phone)

    assert sent == [({victim_id}, {"type": "session.revoked", "payload": {}})]


async def test_all_three_or_none_of_them(client, admin, session, monkeypatch):
    _, admin_auth = admin
    _, _, phone = await _victim(client, session)

    async def boom(*_args, **_kwargs):
        raise RuntimeError("devices table unavailable")

    monkeypatch.setattr(devices_service, "remove_all_devices", boom)

    with pytest.raises(RuntimeError):
        await _revoke(client, admin_auth, phone)

    assert await is_listed_elsewhere(phone) is True


async def test_a_number_already_off_the_list_still_gets_its_session_killed(client, admin, session):
    _, admin_auth = admin
    _, victim_auth, phone = await _victim(client, session)
    await session.execute(text("DELETE FROM allowed_phones WHERE phone = :p"), {"p": phone})
    await session.commit()

    r = await _revoke(client, admin_auth, phone)

    assert r.status_code == 204
    assert (await client.get("/api/users/me", headers=victim_auth)).status_code == 401


async def test_a_number_with_nothing_behind_it_is_a_404(client, admin):
    _, admin_auth = admin

    r = await _revoke(client, admin_auth, next_test_phone())

    assert r.status_code == 404


async def test_an_invited_number_that_never_signed_in_just_goes(client, admin):
    _, admin_auth = admin
    phone = next_test_phone()
    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=admin_auth)

    r = await _revoke(client, admin_auth, phone)

    assert r.status_code == 204
    assert (await client.post("/api/auth/phone/request-code", json={"phone": phone})).status_code == 403


async def test_a_number_put_back_does_not_bring_the_panel_with_it(
    client, admin, session, capture_sms
):
    _, admin_auth = admin
    other_id, _ = await signup(client, "Was an admin once")
    await client.patch(
        f"/api/admin/users/{other_id}/admin", json={"is_admin": True}, headers=admin_auth
    )
    phone = await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": other_id})
    await _revoke(client, admin_auth, phone)

    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=admin_auth)
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    back = (
        await client.post(
            "/api/auth/phone/verify", json={"phone": phone, "code": capture_sms.last_code()}
        )
    ).json()

    assert back["user"]["is_admin"] is False
    returned = {"Authorization": f"Bearer {back['access_token']}"}
    assert (await client.get("/api/admin/users", headers=returned)).status_code == 403


async def test_the_sending_allowance_is_not_held_against_a_number_that_comes_back(
    client, admin, session
):
    from app.core.redis import redis_client
    from app.services.phone_auth import _sends_key

    _, admin_auth = admin
    _, _, phone = await _victim(client, session)
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    assert await redis_client.get(_sends_key(phone)) is not None

    await _revoke(client, admin_auth, phone)

    assert await redis_client.get(_sends_key(phone)) is None

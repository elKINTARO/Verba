from sqlalchemy import text

from conftest import forget_what_orm_remembers, signup


async def test_i_can_see_that_i_am_an_administrator(client, admin):
    _, auth = admin

    me = (await client.get("/api/users/me", headers=auth)).json()

    assert me["is_admin"] is True


async def test_an_ordinary_user_sees_false_not_a_missing_field(client):
    _, auth = await signup(client)

    me = (await client.get("/api/users/me", headers=auth)).json()

    assert me["is_admin"] is False


async def test_the_flag_survives_a_profile_update(client, admin):
    _, auth = admin

    updated = (
        await client.patch("/api/users/me", json={"display_name": "Boss again"}, headers=auth)
    ).json()

    assert updated["is_admin"] is True


async def test_sign_in_already_carries_it(client, session):
    user_id, auth = await signup(client, "New boss")
    await session.execute(text("UPDATE users SET is_admin = true WHERE id = :id"), {"id": user_id})
    await session.commit()
    forget_what_orm_remembers(session)
    phone = await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": user_id})

    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    from conftest import sms_capture

    body = (
        await client.post(
            "/api/auth/phone/verify", json={"phone": phone, "code": sms_capture.last_code()}
        )
    ).json()

    assert body["user"]["is_admin"] is True


async def test_nobody_else_learns_who_the_administrators_are(client, admin):
    admin_id, admin_auth = admin
    _, colleague_auth = await signup(client, "Colleague")
    me = (await client.get("/api/users/me", headers=colleague_auth)).json()
    await client.post("/api/chats", json={"user_id": admin_id}, headers=colleague_auth)

    chats = (await client.get("/api/chats", headers=colleague_auth)).json()

    assert me["is_admin"] is False
    participants = [p for chat in chats for p in chat["participants"]]
    assert participants
    assert [p for p in participants if "is_admin" in p] == []


async def test_a_contact_lookup_does_not_leak_it_either(client, admin, session):
    _, _ = admin
    _, colleague_auth = await signup(client, "Colleague")
    phone = await session.scalar(text("SELECT phone FROM users WHERE display_name = 'Boss'"))

    found = (
        await client.post(
        "/api/contacts/search", json={"phone": phone}, headers=colleague_auth)
    ).json()

    assert found["people"]
    assert [p for p in found["people"] if "is_admin" in p] == []

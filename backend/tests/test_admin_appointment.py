from sqlalchemy import text

from conftest import forget_what_orm_remembers, signup


async def _set_admin(client, auth, user_id, value):
    return await client.patch(
        f"/api/admin/users/{user_id}/admin", json={"is_admin": value}, headers=auth
    )


async def _is_admin(session, user_id) -> bool:
    return await session.scalar(
        text("SELECT is_admin FROM users WHERE id = :id"), {"id": user_id}
    )


async def test_appointing_a_colleague(client, admin, session):
    _, auth = admin
    colleague_id, _ = await signup(client, "Second in command")

    r = await _set_admin(client, auth, colleague_id, True)

    assert r.status_code == 204
    assert await _is_admin(session, colleague_id) is True


async def test_the_new_admin_can_actually_use_the_panel(client, admin, session):
    _, auth = admin
    colleague_id, colleague_auth = await signup(client, "Second in command")
    assert (await client.get("/api/admin/users", headers=colleague_auth)).status_code == 403

    await _set_admin(client, auth, colleague_id, True)

    assert (await client.get("/api/admin/users", headers=colleague_auth)).status_code == 200


async def test_dismissing_works_when_someone_else_is_left(client, admin, session):
    _, auth = admin
    colleague_id, colleague_auth = await signup(client)
    await _set_admin(client, auth, colleague_id, True)

    r = await _set_admin(client, auth, colleague_id, False)

    assert r.status_code == 204
    assert await _is_admin(session, colleague_id) is False
    assert (await client.get("/api/admin/users", headers=colleague_auth)).status_code == 403


async def test_the_last_administrator_cannot_be_dismissed(client, admin, session):
    admin_id, auth = admin
    await session.execute(
        text("UPDATE users SET is_admin = false WHERE id <> :id"), {"id": admin_id}
    )
    await session.commit()
    forget_what_orm_remembers(session)

    r = await _set_admin(client, auth, admin_id, False)

    assert r.status_code == 409
    assert await _is_admin(session, admin_id) is True


async def test_dismissing_yourself_is_fine_while_someone_else_holds_it(client, admin, session):
    admin_id, auth = admin
    colleague_id, _ = await signup(client)
    await _set_admin(client, auth, colleague_id, True)

    r = await _set_admin(client, auth, admin_id, False)

    assert r.status_code == 204
    assert (await client.get("/api/admin/users", headers=auth)).status_code == 403
    assert await _is_admin(session, colleague_id) is True


async def test_dismissing_does_not_touch_their_access(client, admin, session):
    _, auth = admin
    colleague_id, colleague_auth = await signup(client)
    await _set_admin(client, auth, colleague_id, True)

    await _set_admin(client, auth, colleague_id, False)

    assert (await client.get("/api/users/me", headers=colleague_auth)).status_code == 200


async def test_appointing_someone_who_already_is_changes_nothing(client, admin, session):
    _, auth = admin
    colleague_id, _ = await signup(client)
    await _set_admin(client, auth, colleague_id, True)

    r = await _set_admin(client, auth, colleague_id, True)

    assert r.status_code == 204
    assert await _is_admin(session, colleague_id) is True


async def test_an_unknown_user_is_a_404(client, admin):
    _, auth = admin

    r = await _set_admin(client, auth, "00000000-0000-0000-0000-000000000000", True)

    assert r.status_code == 404


async def test_an_ordinary_user_cannot_appoint_themselves(client, admin):
    _, _ = admin
    user_id, user_auth = await signup(client)

    r = await _set_admin(client, user_auth, user_id, True)

    assert r.status_code == 403


async def test_somebody_with_no_access_cannot_be_appointed(client, admin, session):
    _, auth = admin
    colleague_id, _ = await signup(client)
    phone = await session.scalar(
        text("SELECT phone FROM users WHERE id = :id"), {"id": colleague_id}
    )
    await client.request(
        "DELETE", "/api/admin/allowed-phones", json={"phone": phone}, headers=auth
    )

    r = await _set_admin(client, auth, colleague_id, True)

    assert r.status_code == 409
    assert r.json()["error"]["code"] == "access_required"
    assert await _is_admin(session, colleague_id) is False


async def test_giving_access_back_makes_appointment_possible_again(client, admin, session):
    _, auth = admin
    colleague_id, _ = await signup(client)
    phone = await session.scalar(
        text("SELECT phone FROM users WHERE id = :id"), {"id": colleague_id}
    )
    await client.request(
        "DELETE", "/api/admin/allowed-phones", json={"phone": phone}, headers=auth
    )

    await client.post("/api/admin/allowed-phones", json={"phone": phone}, headers=auth)
    r = await _set_admin(client, auth, colleague_id, True)

    assert r.status_code == 204
    assert await _is_admin(session, colleague_id) is True


async def test_a_stale_flag_can_still_be_taken_away(client, admin, session):
    _, auth = admin
    colleague_id, _ = await signup(client)
    await session.execute(
        text("UPDATE users SET is_admin = true WHERE id = :id"), {"id": colleague_id}
    )
    await session.execute(
        text("DELETE FROM allowed_phones WHERE phone = (SELECT phone FROM users WHERE id = :id)"),
        {"id": colleague_id},
    )
    await session.commit()
    forget_what_orm_remembers(session)

    r = await _set_admin(client, auth, colleague_id, False)

    assert r.status_code == 204
    assert await _is_admin(session, colleague_id) is False

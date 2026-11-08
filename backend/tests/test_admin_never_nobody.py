import pytest
from sqlalchemy import text

from app.core.errors import LastAdminError
from app.services import users as users_service
from conftest import forget_what_orm_remembers, signup


async def _set_admin(client, auth, user_id, value):
    return await client.patch(
        f"/api/admin/users/{user_id}/admin", json={"is_admin": value}, headers=auth
    )


async def _revoke(client, auth, phone):
    return await client.request(
        "DELETE", "/api/admin/allowed-phones", json={"phone": phone}, headers=auth
    )


async def _phone_of(session, user_id):
    return await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": user_id})


async def _only_admin(session, user_id):
    await session.execute(
        text("UPDATE users SET is_admin = false WHERE id <> :id"), {"id": user_id}
    )
    await session.commit()
    forget_what_orm_remembers(session)


async def test_cutting_someone_off_takes_their_panel_with_it(client, admin, session):
    _, auth = admin
    other_id, _ = await signup(client, "Also an admin")
    await _set_admin(client, auth, other_id, True)

    await _revoke(client, auth, await _phone_of(session, other_id))

    assert await session.scalar(
        text("SELECT is_admin FROM users WHERE id = :id"), {"id": other_id}
    ) is False


async def test_revoke_then_dismiss_yourself_cannot_empty_the_panel(client, admin, session):
    admin_id, auth = admin
    await _only_admin(session, admin_id)
    other_id, _ = await signup(client, "Also an admin")
    await _set_admin(client, auth, other_id, True)
    await _revoke(client, auth, await _phone_of(session, other_id))

    r = await _set_admin(client, auth, admin_id, False)

    assert r.status_code == 409
    assert r.json()["error"]["code"] == "last_admin"
    assert (await client.get("/api/admin/users", headers=auth)).status_code == 200


async def test_the_last_administrator_cannot_delete_their_own_account(client, admin, session):
    admin_id, auth = admin
    await _only_admin(session, admin_id)

    r = await client.request("DELETE", "/api/users/me", headers=auth)

    assert r.status_code == 409
    assert r.json()["error"]["code"] == "last_admin"
    assert await session.scalar(text("SELECT count(*) FROM users WHERE is_admin")) == 1


async def test_an_administrator_can_delete_their_account_once_someone_else_holds_it(
    client, admin, session
):
    admin_id, auth = admin
    await _only_admin(session, admin_id)
    heir_id, _ = await signup(client, "The heir")
    await _set_admin(client, auth, heir_id, True)

    r = await client.request("DELETE", "/api/users/me", headers=auth)

    assert r.status_code == 204
    assert await session.scalar(
        text("SELECT is_admin FROM users WHERE id = :id"), {"id": heir_id}
    ) is True


async def test_an_ordinary_person_still_deletes_their_account(client, admin, session):
    admin_id, _ = admin
    await _only_admin(session, admin_id)
    _, auth = await signup(client, "Just leaving")

    r = await client.request("DELETE", "/api/users/me", headers=auth)

    assert r.status_code == 204


async def test_the_last_administrator_cannot_be_cut_off_either(client, admin, session):
    admin_id, _ = admin
    await _only_admin(session, admin_id)
    phone = await _phone_of(session, admin_id)

    with pytest.raises(LastAdminError):
        await users_service.revoke_access(session, phone)

    await session.rollback()

import uuid

import pytest
from sqlalchemy import text

from app.api.routes import admin as admin_route
from app.core.config import settings
from conftest import forget_what_orm_remembers, signup


@pytest.fixture
def open_to_everyone(monkeypatch):
    monkeypatch.setattr(settings, "invite_only", False)


@pytest.fixture
def frames(monkeypatch):
    sent: list[tuple[set, dict]] = []

    async def capture(user_ids, frame):
        sent.append((set(user_ids), frame))

    monkeypatch.setattr(admin_route.hub, "send_to_users", capture)
    return sent


async def _phone_of(session, user_id: str) -> str:
    return await session.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": user_id})


async def test_a_number_typed_in_makes_its_owner_an_administrator_who_sees_the_costs(
    client, admin, session, open_to_everyone, frames
):
    _, admin_auth = admin
    colleague_id, colleague_auth = await signup(client)
    phone = await _phone_of(session, colleague_id)
    assert (await client.get("/api/admin/usage", headers=colleague_auth)).status_code == 403

    r = await client.post("/api/admin/admins", json={"phone": phone}, headers=admin_auth)

    assert r.status_code == 204
    forget_what_orm_remembers(session)
    me = (await client.get("/api/users/me", headers=colleague_auth)).json()
    assert me["is_admin"] is True
    assert (await client.get("/api/admin/usage", headers=colleague_auth)).status_code == 200
    assert (await client.get("/api/admin/users", headers=colleague_auth)).status_code == 404


async def test_the_new_administrator_is_told_at_once_and_nobody_else_is(
    client, admin, session, open_to_everyone, frames
):
    _, admin_auth = admin
    colleague_id, _ = await signup(client)
    phone = await _phone_of(session, colleague_id)
    frames.clear()

    await client.post("/api/admin/admins", json={"phone": phone}, headers=admin_auth)

    assert frames == [
        ({uuid.UUID(colleague_id)}, {"type": "user.updated", "payload": {"user_id": colleague_id}})
    ]


async def test_the_number_may_be_written_the_way_people_write_it(
    client, admin, session, open_to_everyone, frames
):
    _, admin_auth = admin
    colleague_id, _ = await signup(client)
    phone = await _phone_of(session, colleague_id)
    spaced = f"{phone[:4]} {phone[4:6]} {phone[6:9]} {phone[9:]}"

    r = await client.post("/api/admin/admins", json={"phone": spaced}, headers=admin_auth)

    assert r.status_code == 204


async def test_a_number_with_no_account_says_so(client, admin, open_to_everyone, frames):
    _, admin_auth = admin

    frames.clear()
    r = await client.post("/api/admin/admins", json={"phone": "+14155550199"}, headers=admin_auth)

    assert r.status_code == 404
    assert frames == []


async def test_something_that_is_not_a_number_is_refused(client, admin, open_to_everyone):
    _, admin_auth = admin

    r = await client.post("/api/admin/admins", json={"phone": "hello world"}, headers=admin_auth)

    assert r.status_code in (400, 422)


async def test_an_ordinary_user_cannot_appoint_even_themselves(
    client, session, open_to_everyone, frames
):
    me_id, auth = await signup(client)

    r = await client.post(
        "/api/admin/admins", json={"phone": await _phone_of(session, me_id)}, headers=auth
    )

    assert r.status_code == 403
    forget_what_orm_remembers(session)
    assert not await session.scalar(text("SELECT is_admin FROM users WHERE id = :id"), {"id": me_id})

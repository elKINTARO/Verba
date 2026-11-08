import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings, settings
from conftest import TEST_DATABASE_URL, forget_what_orm_remembers, next_test_phone, signup

_BASE = {
    "database_url": "postgresql+asyncpg://u:p@h:5432/db",
    "redis_url": "redis://h:6379/0",
    "storage_provider": "",
    "_env_file": None,
}


async def _phone_of(user_id: str) -> str:
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            return await conn.scalar(text("SELECT phone FROM users WHERE id = :id"), {"id": user_id})
    finally:
        await engine.dispose()


@pytest.fixture
def open_to_everyone(monkeypatch):
    monkeypatch.setattr(settings, "invite_only", False)


async def test_a_number_nobody_listed_signs_in(client, capture_sms, open_to_everyone):
    phone = next_test_phone()

    asked = await client.post("/api/auth/phone/request-code", json={"phone": phone})
    signed_in = await client.post(
        "/api/auth/phone/verify", json={"phone": phone, "code": capture_sms.last_code()}
    )

    assert asked.status_code == 204
    assert signed_in.status_code == 200
    assert signed_in.json()["is_new_user"] is True


async def test_the_people_half_of_the_panel_is_gone_even_for_an_administrator(
    client, admin, open_to_everyone
):
    _, auth = admin

    for method, path, body in [
        ("GET", "/api/admin/users", None),
        ("POST", "/api/admin/allowed-phones", {"phone": "+14155550100"}),
        ("DELETE", "/api/admin/allowed-phones", {"phone": "+14155550100"}),
        ("PATCH", "/api/admin/users/00000000-0000-0000-0000-000000000000/admin", {"is_admin": True}),
    ]:
        r = await client.request(method, path, json=body, headers=auth)
        assert r.status_code == 404, (method, path, r.status_code)


async def test_the_costs_stay_open_to_an_administrator(client, admin, open_to_everyone):
    _, auth = admin

    r = await client.get("/api/admin/usage", headers=auth)

    assert r.status_code == 200


async def test_an_administrator_is_told_so_but_not_given_the_people_screen(
    client, admin, open_to_everyone
):
    _, auth = admin

    me = (await client.get("/api/users/me", headers=auth)).json()

    assert me["is_admin"] is True
    assert me["manages_people"] is False


async def test_the_people_screen_comes_back_with_the_gate(client, admin, monkeypatch):
    _, auth = admin
    monkeypatch.setattr(settings, "invite_only", False)
    assert (await client.get("/api/users/me", headers=auth)).json()["manages_people"] is False

    monkeypatch.setattr(settings, "invite_only", True)

    assert (await client.get("/api/users/me", headers=auth)).json()["manages_people"] is True
    assert (await client.get("/api/admin/users", headers=auth)).status_code == 200


async def test_an_ordinary_user_manages_nothing(client, open_to_everyone):
    _, auth = await signup(client)

    me = (await client.get("/api/users/me", headers=auth)).json()

    assert me["is_admin"] is False and me["manages_people"] is False


async def test_invite_only_is_what_you_get_when_nobody_says_otherwise(client, capture_sms):
    r = await client.post("/api/auth/phone/request-code", json={"phone": next_test_phone()})

    assert settings.invite_only is True
    assert r.status_code == 403


class TestAcceptedRisks:
    def test_a_fixed_code_runs_on_a_service_anyone_may_join(self):
        opened = Settings(invite_only=False, demo_verification_code="123456", **_BASE)

        assert opened.demo_verification_code == "123456"

    async def test_whoever_knows_a_number_signs_in_as_its_owner(
        self, client, capture_sms, monkeypatch
    ):
        monkeypatch.setattr(settings, "invite_only", False)
        monkeypatch.setattr(settings, "demo_verification_code", "123456")
        owner_id, _ = await signup(client, "Owner")
        phone = await _phone_of(owner_id)

        await client.post("/api/auth/phone/request-code", json={"phone": phone})
        stranger = await client.post(
            "/api/auth/phone/verify", json={"phone": phone, "code": "123456"}
        )

        assert stranger.json()["user"]["id"] == owner_id


def test_opening_sign_up_alone_is_allowed():
    assert Settings(invite_only=False, **_BASE).invite_only is False

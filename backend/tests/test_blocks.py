import uuid

import pytest
from sqlalchemy import func, select

from app.api.deps import BLOCK_MAX
from app.core.config import settings
from app.models import UserBlock
from app.services.blocks import number_hash

from conftest import allow_phone, signup, sms_capture


@pytest.fixture
async def pair(client):
    me_id, me = await signup(client, "Olena")
    them_id, them = await signup(client, "Pierre")
    return dict(me_id=me_id, me=me, them_id=them_id, them=them)


async def _blocked_names(client, auth) -> list[str]:
    r = await client.get("/api/users/me/blocked", headers=auth)
    assert r.status_code == 200
    return [u["display_name"] for u in r.json()]


async def _direct_chat(client, auth, other_id) -> dict:
    r = await client.post("/api/chats", json={"user_id": other_id}, headers=auth)
    assert r.status_code in (200, 201)
    return r.json()


async def test_nobody_is_blocked_to_begin_with(client, pair):
    assert await _blocked_names(client, pair["me"]) == []


async def test_a_blocked_person_appears_in_my_list_and_leaves_it_when_unblocked(client, pair):
    r = await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
    assert r.status_code == 204
    assert await _blocked_names(client, pair["me"]) == ["Pierre"]

    r = await client.delete(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
    assert r.status_code == 204
    assert await _blocked_names(client, pair["me"]) == []


async def test_blocking_twice_is_one_block_and_unblocking_twice_is_no_error(client, pair):
    for _ in range(2):
        r = await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
        assert r.status_code == 204
    assert await _blocked_names(client, pair["me"]) == ["Pierre"]

    for _ in range(2):
        r = await client.delete(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
        assert r.status_code == 204


async def test_nobody_can_block_themselves(client, pair):
    r = await client.post(f"/api/users/{pair['me_id']}/block", headers=pair["me"])

    assert r.status_code == 400
    assert await _blocked_names(client, pair["me"]) == []


async def test_blocking_an_account_that_does_not_exist_is_404(client, pair):
    r = await client.post(f"/api/users/{uuid.uuid4()}/block", headers=pair["me"])

    assert r.status_code == 404


async def test_a_block_belongs_to_whoever_made_it_and_is_never_shown_to_the_other(client, pair):
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    assert await _blocked_names(client, pair["them"]) == []


async def test_blocking_needs_a_signed_in_person(client, pair):
    r = await client.post(f"/api/users/{pair['them_id']}/block")

    assert r.status_code == 401


async def test_the_direct_chat_tells_the_blocker_and_only_the_blocker(client, pair):
    chat = await _direct_chat(client, pair["me"], pair["them_id"])
    assert chat["blocked_by_me"] is False

    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    mine = await _direct_chat(client, pair["me"], pair["them_id"])
    theirs = await _direct_chat(client, pair["them"], pair["me_id"])
    assert mine["blocked_by_me"] is True
    assert theirs["blocked_by_me"] is False

    my_list = (await client.get("/api/chats", headers=pair["me"])).json()
    their_list = (await client.get("/api/chats", headers=pair["them"])).json()
    assert [c["blocked_by_me"] for c in my_list if c["id"] == chat["id"]] == [True]
    assert [c["blocked_by_me"] for c in their_list if c["id"] == chat["id"]] == [False]


async def test_unblocking_clears_the_chat_flag(client, pair):
    chat = await _direct_chat(client, pair["me"], pair["them_id"])
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
    await client.delete(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    assert (await _direct_chat(client, pair["me"], pair["them_id"]))["blocked_by_me"] is False


async def test_a_group_is_never_marked_blocked(client, pair):
    r = await client.post(
        "/api/chats/group",
        json={"title": "Project", "user_ids": [pair["them_id"]]},
        headers=pair["me"],
    )
    group = r.json()
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    chats = (await client.get("/api/chats", headers=pair["me"])).json()

    assert [c["blocked_by_me"] for c in chats if c["id"] == group["id"]] == [False]


async def test_my_unblocking_never_lifts_a_block_someone_else_made(client, pair):
    _, other = await signup(client, "Ines")
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
    await client.post(f"/api/users/{pair['them_id']}/block", headers=other)

    await client.delete(f"/api/users/{pair['them_id']}/block", headers=other)

    assert await _blocked_names(client, pair["me"]) == ["Pierre"]


async def _sign_up_again(client, phone: str) -> tuple[str, dict]:
    await allow_phone(phone)
    await client.post("/api/auth/phone/request-code", json={"phone": phone})
    body = (
        await client.post(
            "/api/auth/phone/verify", json={"phone": phone, "code": sms_capture.last_code()}
        )
    ).json()
    auth = {"Authorization": f"Bearer {body['access_token']}"}
    await client.patch("/api/users/me", json={"display_name": "Pierre"}, headers=auth)
    return body["user"]["id"], auth


async def test_a_block_outlives_the_account_and_follows_the_number_to_the_next_one(client, pair):
    phone = (await client.get("/api/users/me", headers=pair["them"])).json()["phone"]
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    assert (await client.delete("/api/users/me", headers=pair["them"])).status_code == 204
    assert await _blocked_names(client, pair["me"]) == []

    new_id, _ = await _sign_up_again(client, phone)

    assert new_id != pair["them_id"]
    assert await _blocked_names(client, pair["me"]) == ["Pierre"]
    assert (await _direct_chat(client, pair["me"], new_id))["blocked_by_me"] is True


async def test_a_block_ends_with_the_account_of_whoever_made_it(client, pair, session):
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    await client.delete("/api/users/me", headers=pair["me"])

    left = await session.scalar(
        select(func.count()).select_from(UserBlock).where(
            UserBlock.blocked_id == uuid.UUID(pair["them_id"])
        )
    )
    assert left == 0


async def test_an_account_deleted_between_the_check_and_the_block_is_404_not_500(
    session, monkeypatch
):
    from types import SimpleNamespace

    from app.core.errors import NotFoundError
    from app.models import User
    from app.services import blocks

    blocker = User(phone=None, display_name="Olena", reading_language="uk")
    session.add(blocker)
    await session.flush()
    vanished = uuid.uuid4()
    real_get = session.get

    async def stale_get(model, key, *args, **kwargs):
        if key == vanished:
            return SimpleNamespace(id=vanished, phone=None)
        return await real_get(model, key, *args, **kwargs)

    monkeypatch.setattr(session, "get", stale_get)

    with pytest.raises(NotFoundError):
        await blocks.block(session, blocker.id, vanished)
    assert await real_get(User, blocker.id) is not None


async def test_the_table_keeps_a_keyed_hash_of_the_number_and_never_the_number(
    client, pair, session
):
    phone = (await client.get("/api/users/me", headers=pair["them"])).json()["phone"]
    await client.post(f"/api/users/{pair['them_id']}/block", headers=pair["me"])

    stored = await session.scalar(
        select(UserBlock.blocked_phone_hash).where(UserBlock.blocker_id == uuid.UUID(pair["me_id"]))
    )

    assert stored == number_hash(phone)
    assert len(stored) == 64 and phone not in stored and phone.lstrip("+") not in stored


def test_the_hash_of_a_number_depends_on_the_server_secret(monkeypatch):
    before = number_hash("+380501234567")

    monkeypatch.setattr(settings, "jwt_secret", "another-secret-of-more-than-32-characters")

    assert number_hash("+380501234567") != before


def test_a_number_that_is_not_there_has_no_hash():
    assert number_hash(None) is None


async def test_blocking_and_unblocking_share_a_ceiling_per_minute_per_person(client, pair):
    answers = []
    for n in range(BLOCK_MAX + 1):
        verb = client.post if n % 2 == 0 else client.delete
        r = await verb(f"/api/users/{pair['them_id']}/block", headers=pair["me"])
        answers.append(r.status_code)

    assert answers == [204] * BLOCK_MAX + [429]
    assert (
        await client.post(f"/api/users/{pair['me_id']}/block", headers=pair["them"])
    ).status_code == 204

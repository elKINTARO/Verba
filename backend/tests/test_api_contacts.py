import uuid

import pytest

from app.api import deps
from app.models import User

from conftest import signup


async def _with_phone(session, user_id: str, phone: str, name: str):
    user = await session.get(User, uuid.UUID(user_id))
    user.phone = phone
    user.display_name = name
    await session.flush()
    return user


@pytest.fixture
async def two(client, session):
    tag = uuid.uuid4().hex[:10]
    digits = f"{uuid.uuid4().int % 10**8:08d}"
    theirs = f"+336{digits}"

    me_id, me = await signup(client)
    them_id, them = await signup(client)
    await _with_phone(session, me_id, f"+38067{digits[:1]}{digits[1:]}", "Olena")
    await _with_phone(session, them_id, theirs, "Pierre")

    typed = theirs.lstrip("+")
    return dict(
        me_id=me_id,
        me=me,
        them_id=them_id,
        them=them,
        phone=theirs,
        all_but_four=typed[:-4],
        all_but_five=typed[:-5],
    )


async def test_the_book_is_empty_to_begin_with(client, two):
    r = await client.get("/api/contacts", headers=two["me"])

    assert r.status_code == 200
    assert r.json()["contacts"] == []


async def test_a_number_finds_them_and_says_they_are_not_yet_a_contact(client, two):
    r = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])

    assert r.status_code == 200
    (person,) = r.json()["people"]
    assert person["display_name"] == "Pierre"
    assert person["is_contact"] is False
    assert person["phone"] is None, "not a contact yet, so the number is not echoed back"


async def test_the_last_four_digits_may_be_missing(client, two):
    r = await client.post(
        "/api/contacts/search", json={"phone": two["all_but_four"]}, headers=two["me"])

    assert [p["display_name"] for p in r.json()["people"]] == ["Pierre"]


async def test_five_missing_digits_reveal_nobody(client, two):
    r = await client.post(
        "/api/contacts/search", json={"phone": two["all_but_five"]}, headers=two["me"])

    assert r.json()["people"] == []


async def test_lookup_needs_a_token(client):
    assert (
        await client.post(
        "/api/contacts/search", json={"phone": "+33612345678"})
    ).status_code == 401


async def test_the_lookup_is_rate_limited_at_the_endpoint(client, two, monkeypatch):
    monkeypatch.setattr(deps, "PHONE_LOOKUP_MAX", 2)

    for _ in range(2):
        r = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])
        assert r.status_code == 200

    blocked = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])
    assert blocked.status_code == 429


async def test_adding_then_listing_shows_them(client, two):
    added = await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])
    assert added.status_code == 201
    assert added.json()["is_contact"] is True

    listed = await client.get("/api/contacts", headers=two["me"])
    assert [c["display_name"] for c in listed.json()["contacts"]] == ["Pierre"]


async def test_the_other_side_does_not_gain_a_contact(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

    assert (await client.get("/api/contacts", headers=two["them"])).json()["contacts"] == []


async def test_a_found_person_i_already_added_says_so(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

    r = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])

    assert r.json()["people"][0]["is_contact"] is True


async def test_renaming_shows_my_name_and_keeps_theirs(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

    r = await client.patch(
        f"/api/contacts/{two['them_id']}", json={"alias": "Бухгалтер"}, headers=two["me"]
    )

    assert r.status_code == 200
    assert r.json()["alias"] == "Бухгалтер"
    assert r.json()["display_name"] == "Pierre"


async def test_clearing_the_alias_is_allowed(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])
    await client.patch(f"/api/contacts/{two['them_id']}", json={"alias": "X"}, headers=two["me"])

    r = await client.patch(f"/api/contacts/{two['them_id']}", json={"alias": None}, headers=two["me"])

    assert r.status_code == 200 and r.json()["alias"] is None


async def test_removing_takes_them_out(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

    assert (await client.delete(f"/api/contacts/{two['them_id']}", headers=two["me"])).status_code == 204
    assert (await client.get("/api/contacts", headers=two["me"])).json()["contacts"] == []


async def test_i_cannot_touch_a_contact_in_someone_elses_book(client, two):
    await client.post("/api/contacts", json={"user_id": two["me_id"]}, headers=two["them"])

    renamed = await client.patch(
        f"/api/contacts/{two['me_id']}", json={"alias": "Чуже"}, headers=two["me"]
    )
    removed = await client.delete(f"/api/contacts/{two['me_id']}", headers=two["me"])

    assert renamed.status_code == 404
    assert removed.status_code == 404
    assert (await client.get("/api/contacts", headers=two["them"])).json()["contacts"][0][
        "alias"
    ] is None


async def test_adding_yourself_is_refused(client, two):
    r = await client.post("/api/contacts", json={"user_id": two["me_id"]}, headers=two["me"])

    assert r.status_code == 400


class TestTheNumberIsNotHandedOutForFree:

    async def test_adding_by_id_alone_returns_no_number(self, client, two):
        r = await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

        assert r.status_code == 201
        assert r.json()["phone"] is None

    async def test_and_the_book_keeps_hiding_it_afterwards(self, client, two):
        await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

        listed = (await client.get("/api/contacts", headers=two["me"])).json()["contacts"]

        assert [c["phone"] for c in listed] == [None]

    async def test_adding_with_the_number_you_searched_by_shows_it(self, client, two):
        r = await client.post(
            "/api/contacts",
            json={"user_id": two["them_id"], "phone": two["phone"]},
            headers=two["me"],
        )

        assert r.json()["phone"] == two["phone"]

    async def test_a_number_that_is_not_theirs_proves_nothing(self, client, two):
        r = await client.post(
            "/api/contacts",
            json={"user_id": two["them_id"], "phone": "+33600000000"},
            headers=two["me"],
        )

        assert r.json()["phone"] is None

    async def test_proving_it_later_reveals_it(self, client, two):
        await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

        r = await client.post(
            "/api/contacts",
            json={"user_id": two["them_id"], "phone": two["phone"]},
            headers=two["me"],
        )

        assert r.json()["phone"] == two["phone"]

    async def test_adding_again_from_a_chat_does_not_take_it_away(self, client, two):
        await client.post(
            "/api/contacts",
            json={"user_id": two["them_id"], "phone": two["phone"]},
            headers=two["me"],
        )

        r = await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

        assert r.json()["phone"] == two["phone"]

    async def test_a_lookup_does_not_hand_the_number_to_a_stranger(self, client, two):
        r = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])

        assert r.json()["people"][0]["phone"] is None

    async def test_a_lookup_answers_with_the_number_once_they_are_a_proved_contact(
        self, client, two
    ):
        await client.post(
            "/api/contacts",
            json={"user_id": two["them_id"], "phone": two["phone"]},
            headers=two["me"],
        )

        r = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])

        assert r.json()["people"][0]["phone"] == two["phone"]

    async def test_a_contact_added_by_id_alone_still_gets_no_number_from_a_lookup(
        self, client, two
    ):
        await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])

        r = await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["me"])

        found = r.json()["people"][0]
        assert found["is_contact"] is True
        assert found["phone"] is None

    async def test_a_sweep_by_prefix_yields_names_and_no_numbers(self, client, two):
        r = await client.post(
        "/api/contacts/search", json={"phone": two["all_but_four"]}, headers=two["me"]
        )

        people = r.json()["people"]
        assert [p["display_name"] for p in people] == ["Pierre"]
        assert [p["phone"] for p in people] == [None]


async def test_the_name_i_gave_them_never_reaches_them(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])
    await client.patch(
        f"/api/contacts/{two['them_id']}", json={"alias": "Бухгалтер"}, headers=two["me"]
    )
    chat = await client.post("/api/chats", json={"user_id": two["them_id"]}, headers=two["me"])
    assert chat.status_code == 201

    theirs = [
        (await client.get("/api/contacts", headers=two["them"])).text,
        (await client.get("/api/chats", headers=two["them"])).text,
        (await client.get("/api/users/me", headers=two["them"])).text,
        (
            await client.post(
        "/api/contacts/search", json={"phone": two["phone"]}, headers=two["them"]
            )
        ).text,
    ]

    assert all("Бухгалтер" not in body for body in theirs)
    mine = (await client.get("/api/contacts", headers=two["me"])).json()["contacts"]
    assert [c["alias"] for c in mine if c["id"] == two["them_id"]] == ["Бухгалтер"]


async def test_their_own_name_is_what_they_see_in_the_shared_chat(client, two):
    await client.post("/api/contacts", json={"user_id": two["them_id"]}, headers=two["me"])
    await client.patch(
        f"/api/contacts/{two['them_id']}", json={"alias": "Бухгалтер"}, headers=two["me"]
    )
    await client.post("/api/chats", json={"user_id": two["them_id"]}, headers=two["me"])

    chats = (await client.get("/api/chats", headers=two["them"])).json()
    names = [p["display_name"] for c in chats for p in c["participants"]]

    assert "Pierre" in names

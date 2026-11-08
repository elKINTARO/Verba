import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import User
from conftest import signup


def _person(**fields) -> User:
    return User(
        display_name="Gender",
        reading_language="uk",
        phone=f"+38097{uuid.uuid4().int % 10**7:07d}",
        **fields,
    )


async def test_nobody_has_been_asked_yet_when_they_first_arrive(session):
    person = _person()
    session.add(person)
    await session.commit()

    assert person.gender is None


@pytest.mark.parametrize("answer", ["male", "female", "unspecified"])
async def test_each_of_the_three_answers_is_stored(session, answer):
    person = _person(gender=answer)
    session.add(person)
    await session.commit()

    stored = await session.scalar(
        text("SELECT gender FROM users WHERE id = :id"), {"id": person.id}
    )
    assert stored == answer


@pytest.mark.parametrize("answer", ["other", "Male", "", "f"])
async def test_the_database_refuses_anything_else(session, answer):
    session.add(_person(gender=answer))

    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


async def _me(client, auth):
    return (await client.get("/api/users/me", headers=auth)).json()


async def test_a_new_account_has_not_been_asked(client):
    _, auth = await signup(client)

    assert (await _me(client, auth))["gender"] is None


@pytest.mark.parametrize("answer", ["male", "female", "unspecified"])
async def test_a_person_gives_their_answer(client, answer):
    _, auth = await signup(client)

    saved = await client.patch("/api/users/me", json={"gender": answer}, headers=auth)

    assert saved.status_code == 200
    assert saved.json()["gender"] == answer
    assert (await _me(client, auth))["gender"] == answer


@pytest.mark.parametrize("answer", ["other", "Male", "", 1])
async def test_anything_else_is_refused_and_nothing_changes(client, answer):
    _, auth = await signup(client)
    await client.patch("/api/users/me", json={"gender": "female"}, headers=auth)

    refused = await client.patch("/api/users/me", json={"gender": answer}, headers=auth)

    assert refused.status_code == 422
    assert (await _me(client, auth))["gender"] == "female"


async def test_saving_something_else_leaves_the_answer_alone(client):
    _, auth = await signup(client)
    await client.patch("/api/users/me", json={"gender": "male"}, headers=auth)

    await client.patch("/api/users/me", json={"display_name": "Renamed"}, headers=auth)
    await client.patch("/api/users/me", json={"gender": None}, headers=auth)

    assert (await _me(client, auth))["gender"] == "male"


async def test_the_people_i_talk_to_are_never_told(client):
    she_id, her_auth = await signup(client, "She")
    await client.patch("/api/users/me", json={"gender": "female"}, headers=her_auth)
    _, my_auth = await signup(client, "Me")
    await client.post("/api/chats", json={"user_id": she_id}, headers=my_auth)

    chats = (await client.get("/api/chats", headers=my_auth)).json()

    her = next(p for c in chats for p in c["participants"] if p["id"] == she_id)
    assert "gender" not in her


async def test_the_administrators_are_never_told_either(client, admin):
    _, admin_auth = admin
    she_id, her_auth = await signup(client, "She")
    await client.patch("/api/users/me", json={"gender": "female"}, headers=her_auth)

    rows = (await client.get("/api/admin/users", headers=admin_auth)).json()

    her = next(r for r in rows if r["user_id"] == she_id)
    assert "gender" not in her

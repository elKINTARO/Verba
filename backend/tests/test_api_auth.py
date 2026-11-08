from conftest import signup


async def test_me_requires_token(client):
    r = await client.get("/api/users/me")
    assert r.status_code == 401


async def test_malformed_token_is_401(client):
    r = await client.get("/api/users/me", headers={"Authorization": "Bearer garbage.token.here"})
    assert r.status_code == 401


async def test_logout_all_revokes_existing_token(client):
    _, auth = await signup(client)

    assert (await client.get("/api/users/me", headers=auth)).status_code == 200
    assert (await client.post("/api/users/me/logout-all", headers=auth)).status_code == 204
    assert (await client.get("/api/users/me", headers=auth)).status_code == 401


async def test_update_me_rejects_invalid_language(client):
    _, auth = await signup(client)

    bad = await client.patch("/api/users/me", json={"reading_language": "xx"}, headers=auth)
    assert bad.status_code == 422
    good = await client.patch("/api/users/me", json={"reading_language": "uk"}, headers=auth)
    assert good.status_code == 200
    assert good.json()["reading_language"] == "uk"


async def test_signing_in_then_reading_yourself_back(client):
    user_id, auth = await signup(client, "Neo")

    r = await client.get("/api/users/me", headers=auth)

    assert r.status_code == 200
    assert r.json()["id"] == user_id
    assert r.json()["display_name"] == "Neo"


async def test_the_only_way_in_is_the_phone(client):
    r = await client.post(
        "/api/auth/register",
        json={"email": "back@example.com", "password": "password123", "display_name": "Back"},
    )
    assert r.status_code == 404
    r2 = await client.post(
        "/api/auth/login", json={"email": "back@example.com", "password": "password123"}
    )
    assert r2.status_code == 404


async def test_no_account_carries_an_email_address(client):
    _, auth = await signup(client)

    body = (await client.get("/api/users/me", headers=auth)).json()

    assert "email" not in body


async def test_there_is_no_endpoint_that_lists_everyone(client):
    _, auth = await signup(client, "Alice")
    await signup(client, "Bob")

    assert (await client.get("/api/users", params={"search": "Bob"}, headers=auth)).status_code == 404
    assert (await client.get("/api/contacts", headers=auth)).json()["contacts"] == []


async def test_a_number_lookup_hides_a_registration_that_was_abandoned(client, session):
    import uuid

    from app.models import User
    from app.services.contacts import find_by_phone

    finished = User(phone="+380670000101", display_name="Pierre", reading_language="fr")
    abandoned = User(phone="+380670000102", display_name="", reading_language="en")
    blank = User(phone="+380670000103", display_name="   ", reading_language="en")
    session.add_all([finished, abandoned, blank])
    await session.flush()

    me = uuid.uuid4()
    names = {
        u.display_name
        for number in ("+380670000101", "+380670000102", "+380670000103")
        for u in await find_by_phone(session, me, number)
    }

    assert "Pierre" in names
    assert "" not in names
    assert "   " not in names

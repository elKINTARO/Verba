from conftest import signup


async def test_a_chosen_drawing_is_kept_and_shown_back(client):
    _, auth = await signup(client)

    r = await client.patch("/api/users/me", json={"avatar_preset": 7}, headers=auth)

    assert r.status_code == 200
    assert r.json()["avatar_preset"] == 7
    assert (await client.get("/api/users/me", headers=auth)).json()["avatar_preset"] == 7


async def test_zero_goes_back_to_initials(client):
    _, auth = await signup(client)
    await client.patch("/api/users/me", json={"avatar_preset": 3}, headers=auth)

    r = await client.patch("/api/users/me", json={"avatar_preset": 0}, headers=auth)

    assert r.json()["avatar_preset"] is None


async def test_leaving_it_out_changes_nothing(client):
    _, auth = await signup(client)
    await client.patch("/api/users/me", json={"avatar_preset": 5}, headers=auth)

    r = await client.patch("/api/users/me", json={"display_name": "Олена"}, headers=auth)

    assert r.json()["avatar_preset"] == 5


async def test_a_drawing_the_app_does_not_have_is_refused(client):
    _, auth = await signup(client)

    assert (await client.patch("/api/users/me", json={"avatar_preset": 15}, headers=auth)).status_code == 422
    assert (await client.patch("/api/users/me", json={"avatar_preset": -1}, headers=auth)).status_code == 422


async def test_the_people_I_write_to_see_my_drawing(client):
    _, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"avatar_preset": 9}, headers=a_auth)
    await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)

    chats = (await client.get("/api/chats", headers=b_auth)).json()

    me = next(p for p in chats[0]["participants"] if p["id"] != b_id)
    assert me["avatar_preset"] == 9

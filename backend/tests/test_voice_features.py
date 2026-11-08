from app.core.config import settings
from conftest import signup


async def _me(client, auth):
    return (await client.get("/api/users/me", headers=auth)).json()


async def test_the_microphone_is_offered_where_the_server_has_a_file_store(client, monkeypatch):
    _, auth = await signup(client)
    monkeypatch.setattr(settings, "storage_provider", "memory")

    assert (await _me(client, auth))["voice_messages"] is True


async def test_no_store_means_no_microphone(client, monkeypatch):
    _, auth = await signup(client)
    monkeypatch.setattr(settings, "storage_provider", "")

    me = await _me(client, auth)

    assert me["voice_messages"] is False
    assert me["voice_text"] is False


async def test_show_text_needs_recognition_as_well(client, monkeypatch):
    _, auth = await signup(client)
    monkeypatch.setattr(settings, "storage_provider", "memory")

    monkeypatch.setattr(settings, "stt_provider", "")
    assert (await _me(client, auth))["voice_text"] is False

    monkeypatch.setattr(settings, "stt_provider", "mock")
    assert (await _me(client, auth))["voice_text"] is True


async def test_other_people_are_not_told_what_this_server_can_do(client):
    _, auth = await signup(client)
    other_id, other = await signup(client, "Other")
    chat = (await client.post("/api/chats", json={"user_id": other_id}, headers=auth)).json()

    person = chat["participants"][0]

    assert "voice_messages" not in person and "voice_text" not in person

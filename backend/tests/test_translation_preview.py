import uuid

from app.services.translation import cache
from app.services.translation import preview as preview_service
from app.services.translation import service
from app.services.translation.providers.mock import MockProvider

from conftest import signup


async def _pair(client, a_lang: str = "uk", b_lang: str = "en"):
    a_id, a_auth = await signup(client)
    b_id, b_auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": a_lang}, headers=a_auth)
    await client.patch("/api/users/me", json={"reading_language": b_lang}, headers=b_auth)
    chat_id = (await client.post("/api/chats", json={"user_id": b_id}, headers=a_auth)).json()["id"]
    return chat_id, a_auth, b_auth


def _preview(client, chat_id, auth, text):
    return client.post(
        f"/api/chats/{chat_id}/translation-preview", json={"text": text}, headers=auth
    )


async def test_shows_the_partner_what_they_will_read(client):
    chat_id, a_auth, _ = await _pair(client)

    r = await _preview(client, chat_id, a_auth, "Привіт, як справи сьогодні?")

    assert r.status_code == 200
    assert r.json()["target_lang"] == "en"
    assert r.json()["translated_text"] == "[en] Привіт, як справи сьогодні?"


async def test_is_empty_when_the_partner_reads_it_as_written(client):
    chat_id, a_auth, _ = await _pair(client, a_lang="uk", b_lang="uk")

    r = await _preview(client, chat_id, a_auth, "Привіт, як справи сьогодні?")

    assert r.json() == {"target_lang": None, "translated_text": None}


async def test_is_empty_when_the_partner_switched_translation_off(client):
    chat_id, a_auth, b_auth = await _pair(client)
    await client.patch(
        f"/api/chats/{chat_id}/translation",
        json={"realtime_translation_enabled": False},
        headers=b_auth,
    )

    r = await _preview(client, chat_id, a_auth, "Привіт, як справи сьогодні?")

    assert r.json()["translated_text"] is None


async def test_is_empty_in_a_group(client):
    _, a_auth = await signup(client)
    b_id, _ = await signup(client)
    c_id, _ = await signup(client)
    chat_id = (
        await client.post(
            "/api/chats/group", json={"title": "Team", "user_ids": [b_id, c_id]}, headers=a_auth
        )
    ).json()["id"]

    r = await _preview(client, chat_id, a_auth, "Привіт усім, як справи?")

    assert r.json()["translated_text"] is None


async def test_is_empty_for_blank_text(client):
    chat_id, a_auth, _ = await _pair(client)

    r = await _preview(client, chat_id, a_auth, "   ")

    assert r.json()["translated_text"] is None


async def test_a_stranger_learns_nothing_about_the_chat(client):
    chat_id, _, _ = await _pair(client)
    _, outsider = await signup(client)

    r = await _preview(client, chat_id, outsider, "Привіт, як справи?")

    assert r.status_code == 404


async def test_refuses_text_longer_than_a_message_can_be(client):
    chat_id, a_auth, _ = await _pair(client)

    r = await _preview(client, chat_id, a_auth, "а" * 4001)

    assert r.status_code == 422


async def test_a_failing_provider_gives_an_empty_preview_not_an_error(client, monkeypatch):
    chat_id, a_auth, _ = await _pair(client)

    class Broken:
        async def translate(self, req):
            raise RuntimeError("down")

    monkeypatch.setattr(preview_service, "_provider", Broken())

    # Text no other test has sent, so the cache cannot answer in the provider's place.
    r = await _preview(client, chat_id, a_auth, f"Привіт {uuid.uuid4()}")

    assert r.status_code == 200
    assert r.json()["translated_text"] is None


async def test_the_sent_message_reuses_the_preview_from_the_cache(client, session, monkeypatch):
    """The point of building the preview from the message's own request: sending it
    must not pay for the same translation a second time."""
    chat_id, a_auth, _ = await _pair(client)
    text = f"Привіт, як справи? {uuid.uuid4()}"
    calls = []

    class Counting(MockProvider):
        async def translate(self, req):
            calls.append(req)
            return await super().translate(req)

    monkeypatch.setattr(preview_service, "_provider", Counting())
    await _preview(client, chat_id, a_auth, text)
    assert len(calls) == 1

    sent = calls[0]
    again = await cache.lookup(
        service.build_request(
            text=text,
            source_lang=sent.source_lang,
            target_lang=sent.target_lang,
            style=sent.style,
            context=sent.context,
            sender_gender=sent.sender_gender,
            recipient_gender=sent.recipient_gender,
        )
    )
    assert again is not None

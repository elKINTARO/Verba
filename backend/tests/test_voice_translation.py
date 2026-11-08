import datetime as dt
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from app.core.config import settings
from app.core.redis import redis_client
from app.models import Message, MessageTranslation, MessageTranslationAsk, User, VoiceTranscript
from app.services import chat as chat_service
from app.services import queue
from app.services import voice as voice_service
from app.services.transcription import worker
from app.services.transcription.base import TranscriptionResult
from app.services.translation.factory import create_provider
from app.services.translation.service import translate_message

MOCK = create_provider("mock")
WORDS = "Надішли мені звіт завтра зранку"


class Provider:
    def __init__(self):
        self.texts: list[str] = []

    async def translate(self, req):
        self.texts.append(req.text)
        return await MOCK.translate(req)


class Says:
    async def transcribe(self, request):
        return TranscriptionResult(text=WORDS, language=None, audio_ms=23_400, model="mock-1")


@pytest_asyncio.fixture(autouse=True)
async def clean(monkeypatch):
    monkeypatch.setattr(settings, "stt_provider", "mock")
    await redis_client.flushdb()
    await redis_client.set(voice_service.WORKER_ALIVE_KEY, "1", ex=60)
    yield
    await redis_client.flushdb()


async def _reads(session, scene, language, understood=()):
    await session.execute(
        update(User)
        .where(User.id == uuid.UUID(scene["reader_id"]))
        .values(reading_language=language, understood_languages=list(understood))
    )
    await session.commit()


async def _recognised(session, scene, text=WORDS):
    session.add(
        VoiceTranscript(
            attachment_id=scene["attachment_id"], status="done", text=text, language="uk"
        )
    )
    await session.commit()


async def _queued():
    return await redis_client.lrange(queue.TRANSLATION_QUEUE, 0, -1)


def _reader(scene):
    return uuid.UUID(scene["reader_id"])


async def test_the_words_are_what_gets_translated_for_the_one_who_asked(session, scene):
    await _reads(session, scene, "en")
    await _recognised(session, scene)
    provider = Provider()

    plans = await translate_message(
        session, scene["message_id"], provider, frozenset({_reader(scene)})
    )

    assert provider.texts == [WORDS]
    [plan] = plans
    assert plan.recipient_ids == [_reader(scene)] and plan.translated_text
    assert plan.fresh is False
    stored = await session.scalars(
        select(MessageTranslation.target_lang).where(
            MessageTranslation.message_id == scene["message_id"]
        )
    )
    assert list(stored) == ["en"]


async def test_nobody_asking_means_nothing_is_translated(session, scene):
    await _reads(session, scene, "en")
    await _recognised(session, scene)
    provider = Provider()

    assert await translate_message(session, scene["message_id"], provider) == []
    assert provider.texts == []


async def test_a_recording_without_words_is_not_translated_even_when_asked(session, scene):
    await _reads(session, scene, "en")
    provider = Provider()

    plans = await translate_message(
        session, scene["message_id"], provider, frozenset({_reader(scene)})
    )

    assert plans == [] and provider.texts == []


async def test_a_reader_of_the_language_it_was_spoken_in_needs_no_translation(session, scene):
    await _reads(session, scene, "uk")
    await _recognised(session, scene)

    await voice_service.order_translation(
        session, await session.get(Message, scene["message_id"]), {_reader(scene)}
    )

    assert await _queued() == []


async def test_a_reader_who_understands_the_language_needs_none_either(session, scene):
    await _reads(session, scene, "en", understood=["uk"])
    await _recognised(session, scene)
    message = await session.get(
        Message, scene["message_id"]
    )

    await voice_service.order_translation(session, message, {_reader(scene)})

    assert await _queued() == []


async def test_pressing_after_the_words_exist_orders_the_translation(client, session, scene):
    await _reads(session, scene, "en")
    await _recognised(session, scene)

    response = await client.post(
        f"/api/chats/{scene['chat_id']}/messages/{scene['message_id']}/voice-text",
        headers=scene["reader"],
    )

    assert response.json()["status"] == "done"
    assert await _queued() == [str(scene["message_id"])]
    assert await queue.take_askers(scene["message_id"]) == frozenset({_reader(scene)})


async def test_pressing_before_the_words_exist_orders_it_when_they_arrive(session, scene):
    await _reads(session, scene, "en")
    row = VoiceTranscript(attachment_id=scene["attachment_id"], status="pending")
    session.add(row)
    await session.commit()
    await voice_service.add_waiter(row.id, _reader(scene))
    assert await _queued() == []

    await worker.transcribe_recording(row.id, Says())

    assert await _queued() == [str(scene["message_id"])]
    assert await queue.take_askers(scene["message_id"]) == frozenset({_reader(scene)})


async def test_a_waiting_reader_of_that_language_gets_no_translation(session, scene):
    await _reads(session, scene, "uk")
    row = VoiceTranscript(attachment_id=scene["attachment_id"], status="pending")
    session.add(row)
    await session.commit()
    await voice_service.add_waiter(row.id, _reader(scene))

    await worker.transcribe_recording(row.id, Says())

    assert await _queued() == []


async def test_translate_under_the_words_works_once_they_exist(session, scene):
    await _reads(session, scene, "en", understood=["uk"])
    await _recognised(session, scene)

    await chat_service.request_translation(
        session, uuid.UUID(scene["chat_id"]), _reader(scene), scene["message_id"]
    )

    assert await _queued() == [str(scene["message_id"])]


async def test_translate_under_a_recording_with_no_words_is_a_quiet_nothing(session, scene):
    await _reads(session, scene, "en")

    await chat_service.request_translation(
        session, uuid.UUID(scene["chat_id"]), _reader(scene), scene["message_id"]
    )

    assert await _queued() == []


async def test_pressing_remembers_the_ask_so_it_survives_a_lost_redis_list(session, scene):
    await _reads(session, scene, "en")
    await _recognised(session, scene)
    message = await session.get(Message, scene["message_id"])

    await voice_service.order_translation(session, message, {_reader(scene)})

    asks = await session.scalars(
        select(MessageTranslationAsk.user_id).where(
            MessageTranslationAsk.message_id == scene["message_id"]
        )
    )
    assert list(asks) == [_reader(scene)]


async def _translated_into(session, scene, language, text="переклад"):
    session.add(
        MessageTranslation(
            message_id=scene["message_id"], target_lang=language, translated_text=text,
            provider="fake", model="fake",
        )
    )
    await session.commit()


async def test_the_speaker_is_not_shown_the_translation_of_their_own_words(client, session, scene):
    await session.execute(
        update(User).where(User.id == uuid.UUID(scene["sender_id"])).values(reading_language="uk")
    )
    await session.execute(
        update(Message).where(Message.id == scene["message_id"]).values(source_lang="en")
    )
    await _translated_into(session, scene, "uk")

    sender = (await client.get(f"/api/chats/{scene['chat_id']}/messages", headers=scene["sender"]))
    chats = (await client.get("/api/chats", headers=scene["sender"])).json()

    assert sender.json()["messages"][0]["translated_text"] is None
    assert chats[0]["last_message"]["translated_text"] is None


async def test_a_reader_who_did_not_press_is_not_told_a_translation_is_coming(
    client, session, scene
):
    await _reads(session, scene, "en")
    await _recognised(session, scene)
    await redis_client.set(f"tr:pending:{scene['message_id']}", "1", ex=60)

    async def pending():
        page = await client.get(
            f"/api/chats/{scene['chat_id']}/messages", headers=scene["reader"]
        )
        return page.json()["messages"][0]["translation_pending"]

    assert await pending() is False
    message = await session.get(Message, scene["message_id"])
    await voice_service.order_translation(session, message, {_reader(scene)})
    assert await pending() is True


async def test_taking_the_askers_empties_the_list_in_one_step(scene):
    await queue.ask_for_translation(scene["message_id"], _reader(scene))

    assert await queue.take_askers(scene["message_id"]) == frozenset({_reader(scene)})
    assert await queue.take_askers(scene["message_id"]) == frozenset()


async def test_a_voice_message_cannot_carry_text(client, session, scene):
    from urllib.parse import quote

    from app.core.errors import BadRequestError
    from conftest import tiny_m4a

    uploaded = await client.post(
        "/api/attachments",
        content=tiny_m4a(4096),
        headers={
            **scene["sender"],
            "content-type": "audio/mp4",
            "x-file-name": quote("v.m4a"),
            "x-audio-duration-ms": "5000",
        },
    )
    sender = await session.get(User, uuid.UUID(scene["sender_id"]))

    with pytest.raises(BadRequestError):
        await chat_service.send_message(
            session, sender, uuid.UUID(scene["chat_id"]), "підпис", "uk",
            attachment_id=uuid.UUID(uploaded.json()["id"]),
        )


async def test_the_translation_is_pushed_to_everyone_who_reads_that_language(client, session):
    from conftest import signup, tiny_m4a
    from urllib.parse import quote

    sender_id, sender = await signup(client, "Olena")
    first_id, _ = await signup(client, "Pierre")
    second_id, _ = await signup(client, "Ines")
    chat_id = (
        await client.post(
            "/api/chats/group",
            json={"title": "команда", "user_ids": [first_id, second_id]},
            headers=sender,
        )
    ).json()["id"]
    uploaded = await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={**sender, "content-type": "audio/mp4", "x-file-name": quote("v.m4a"),
                 "x-audio-duration-ms": "5000"},
    )
    message = await chat_service.send_message(
        session, await session.get(User, uuid.UUID(sender_id)), uuid.UUID(chat_id), "", "uk",
        attachment_id=uuid.UUID(uploaded.json()["id"]),
    )
    await session.execute(
        update(User).where(User.id.in_([uuid.UUID(first_id), uuid.UUID(second_id)])).values(reading_language="en")
    )
    session.add(VoiceTranscript(attachment_id=uuid.UUID(uploaded.json()["id"]), status="done", text=WORDS, language="uk"))
    await session.commit()

    [plan] = await translate_message(session, message.id, Provider(), frozenset({uuid.UUID(first_id)}))

    assert set(plan.recipient_ids) == {uuid.UUID(first_id), uuid.UUID(second_id)}


async def test_a_reader_who_turned_translation_off_is_not_pushed_the_others_translation(
    client, session
):
    from conftest import signup, tiny_m4a
    from urllib.parse import quote

    sender_id, sender = await signup(client, "Olena")
    first_id, _ = await signup(client, "Pierre")
    second_id, _ = await signup(client, "Ines")
    chat_id = (
        await client.post(
            "/api/chats/group",
            json={"title": "команда", "user_ids": [first_id, second_id]},
            headers=sender,
        )
    ).json()["id"]
    uploaded = await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={**sender, "content-type": "audio/mp4", "x-file-name": quote("v.m4a"),
                 "x-audio-duration-ms": "5000"},
    )
    message = await chat_service.send_message(
        session, await session.get(User, uuid.UUID(sender_id)), uuid.UUID(chat_id), "", "uk",
        attachment_id=uuid.UUID(uploaded.json()["id"]),
    )
    await session.execute(
        update(User)
        .where(User.id.in_([uuid.UUID(first_id), uuid.UUID(second_id)]))
        .values(reading_language="en")
    )
    await session.execute(
        update(User).where(User.id == uuid.UUID(second_id)).values(realtime_translation_enabled=False)
    )
    session.add(VoiceTranscript(attachment_id=uuid.UUID(uploaded.json()["id"]), status="done", text=WORDS, language="uk"))
    await session.commit()

    [plan] = await translate_message(session, message.id, Provider(), frozenset({uuid.UUID(first_id)}))

    assert plan.recipient_ids == [uuid.UUID(first_id)]


async def test_a_translation_finishing_after_the_message_was_deleted_is_not_stored(session, scene):
    await _reads(session, scene, "en")
    await _recognised(session, scene)

    class DeletesWhileTranslating(Provider):
        async def translate(self, req):
            from app.db.session import SessionLocal

            async with SessionLocal() as other:
                await other.execute(
                    update(Message)
                    .where(Message.id == scene["message_id"])
                    .values(deleted_at=dt.datetime.now(dt.timezone.utc))
                )
                await other.commit()
            return await super().translate(req)

    plans = await translate_message(
        session, scene["message_id"], DeletesWhileTranslating(), frozenset({_reader(scene)})
    )

    assert plans == []
    stored = await session.scalars(
        select(MessageTranslation).where(MessageTranslation.message_id == scene["message_id"])
    )
    assert list(stored) == []

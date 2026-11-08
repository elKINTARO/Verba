import uuid

import pytest

from app.models import Chat, ChatMember, Message, User
from app.services import push
from app.services.translation import worker

from conftest import signup

SENDER = uuid.uuid4()


async def _nobody_online(user_ids):
    return set()


@pytest.fixture
async def pushes(monkeypatch):
    sent: list[dict] = []

    async def fake_post(messages):
        sent.extend(messages)
        return [{"status": "ok"} for _ in messages]

    monkeypatch.setattr(push, "_post_batch", fake_post)
    monkeypatch.setattr(push.hub, "online_among", _nobody_online)
    return sent


async def _reader(client, token: str, language: str = "uk") -> tuple[uuid.UUID, dict]:
    reader_id, auth = await signup(client)
    await client.patch("/api/users/me", json={"reading_language": language}, headers=auth)
    await client.post("/api/devices", json={"push_token": token, "platform": "ios"}, headers=auth)
    return uuid.UUID(reader_id), auth


async def _forget(client, auth, token: str) -> None:
    await client.request("DELETE", "/api/devices", json={"push_token": token}, headers=auth)


async def test_the_text_of_the_message_is_what_the_notification_says(client, pushes):
    token = "ExponentPushToken[content-text-000000000]"
    reader, auth = await _reader(client, token)
    sender_id, sender_auth = await signup(client)
    await client.patch("/api/users/me", json={"display_name": "Олена"}, headers=sender_auth)

    await push._notify_offline(
        [reader], uuid.uuid4(), uuid.UUID(sender_id), push.PushContent(text="Зустріч о 14:00")
    )

    assert pushes[0]["title"] == "Олена"
    assert pushes[0]["body"] == "Зустріч о 14:00"
    await _forget(client, auth, token)


async def test_without_a_name_the_text_alone_is_the_title(client, pushes):
    token = "ExponentPushToken[content-nameless-0000000]"
    reader, auth = await _reader(client, token)

    await push._notify_offline([reader], uuid.uuid4(), SENDER, push.PushContent(text="Привіт"))

    assert pushes[0]["title"] == "Привіт"
    assert "body" not in pushes[0]
    await _forget(client, auth, token)


async def test_a_long_message_is_cut_and_its_line_breaks_become_spaces(client, pushes):
    token = "ExponentPushToken[content-long-0000000000]"
    reader, auth = await _reader(client, token)
    text = "перший рядок\n\n  другий   рядок " + "я" * 400

    await push._notify_offline([reader], uuid.uuid4(), SENDER, push.PushContent(text=text))

    line = pushes[0]["title"]
    assert len(line) == push.PUSH_TEXT_LIMIT
    assert line.endswith("…")
    assert line.startswith("перший рядок другий рядок ")
    assert "\n" not in line
    await _forget(client, auth, token)


async def test_a_message_that_fits_is_not_touched(client, pushes):
    token = "ExponentPushToken[content-short-000000000]"
    reader, auth = await _reader(client, token)
    text = "я" * push.PUSH_TEXT_LIMIT

    await push._notify_offline([reader], uuid.uuid4(), SENDER, push.PushContent(text=text))

    assert pushes[0]["title"] == text
    await _forget(client, auth, token)


@pytest.mark.parametrize(
    ("language", "word"),
    [("uk", "Голосове повідомлення"), ("fr", "Message vocal"), ("ar", "رسالة صوتية")],
)
async def test_a_voice_message_is_announced_in_the_readers_language_with_its_length(
    client, pushes, language, word
):
    token = f"ExponentPushToken[content-voice-{language}-0000000]"
    reader, auth = await _reader(client, token, language)

    await push._notify_offline(
        [reader], uuid.uuid4(), SENDER, push.PushContent(voice_ms=23_400)
    )

    assert pushes[0]["title"] == f"🎤 {word} · 0:23"
    await _forget(client, auth, token)


async def test_what_is_said_in_a_voice_message_is_never_in_its_notification(client, pushes):
    token = "ExponentPushToken[content-voice-only-00000]"
    reader, auth = await _reader(client, token)

    await push._notify_offline(
        [reader], uuid.uuid4(), SENDER, push.PushContent(voice_ms=5_000)
    )

    assert set(pushes[0]) == {"to", "title", "sound", "badge", "data"}
    assert pushes[0]["data"].keys() == {"chat_id"}
    await _forget(client, auth, token)


@pytest.mark.parametrize(
    "content", [None, push.PushContent(), push.PushContent(text=""), push.PushContent(text="  \n ")]
)
async def test_with_nothing_to_say_it_is_the_plain_knock_it_always_was(client, pushes, content):
    token = "ExponentPushToken[content-nothing-0000000]"
    reader, auth = await _reader(client, token, "de")

    await push._notify_offline([reader], uuid.uuid4(), SENDER, content)

    assert pushes[0]["title"] == push.NEW_MESSAGE["de"]
    await _forget(client, auth, token)


@pytest.mark.parametrize(
    ("milliseconds", "shown"),
    [(0, "0:00"), (999, "0:00"), (1_000, "0:01"), (23_400, "0:23"), (59_999, "0:59"),
     (65_000, "1:05"), (300_000, "5:00"), (301_000, "5:01")],
)
def test_the_length_is_whole_seconds_rounded_down(milliseconds, shown):
    assert push.clock(milliseconds) == shown


def test_every_voice_word_is_a_real_sentence_in_its_own_language():
    assert all(word.strip() for word in push.VOICE_MESSAGE.values())
    assert len(set(push.VOICE_MESSAGE.values())) == len(push.VOICE_MESSAGE)


async def _chat_with(session, text: str):
    text = f"{text} {uuid.uuid4().hex}"
    a = User(display_name="Богдан", reading_language="uk")
    b = User(display_name="Pierre", reading_language="fr")
    session.add_all([a, b])
    await session.flush()
    chat = Chat(type="direct", direct_key=":".join(sorted([str(a.id), str(b.id)])))
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=a.id), ChatMember(chat_id=chat.id, user_id=b.id)]
    )
    message = Message(chat_id=chat.id, sender_id=a.id, source_lang="uk", original_text=text)
    session.add(message)
    await session.commit()
    return a, b, chat, message


async def _clean(session, chat, *users):
    await session.delete(await session.get(Chat, chat.id))
    for user in users:
        await session.delete(await session.get(User, user.id))
    await session.commit()


async def test_the_reader_of_a_translation_is_pushed_the_translation_not_the_original(
    session, monkeypatch
):
    a, b, chat, message = await _chat_with(session, "Зустріч о 14:00")
    sent: list[tuple] = []
    monkeypatch.setattr(
        worker.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append(
            (sorted(str(i) for i in ids), content)
        ),
    )

    class _Provider:
        async def translate(self, req):
            from app.services.translation.base import TranslationResult

            return TranslationResult(
                text="Réunion à 14h00",
                provider="test",
                model="test",
                input_tokens=1,
                output_tokens=1,
            )

    await worker._handle(message.id, _Provider())

    assert sent == [([str(b.id)], push.PushContent(text="Réunion à 14h00"))]
    await _clean(session, chat, a, b)


async def test_a_translation_that_failed_is_a_plain_knock_not_the_original(session, monkeypatch):
    from app.services.translation import service as translation_service

    a, b, chat, message = await _chat_with(session, "Зустріч о 14:00")
    sent: list[tuple] = []
    monkeypatch.setattr(translation_service, "_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(
        worker.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append((sorted(str(i) for i in ids), content)),
    )

    class _Broken:
        async def translate(self, req):
            raise RuntimeError("provider is down")

    await worker._handle(message.id, _Broken())

    assert sent == [([str(b.id)], None)]
    await _clean(session, chat, a, b)


def _spy(monkeypatch) -> list:
    sent: list[tuple] = []
    monkeypatch.setattr(
        worker.push,
        "notify_offline_later",
        lambda ids, chat_id, sender, content=None: sent.append((sorted(str(i) for i in ids), content)),
    )
    return sent


class _TranslatesWhile:
    """A provider that lets something happen to the message while the model is thinking."""

    def __init__(self, meanwhile=None):
        self.meanwhile = meanwhile
        self.calls = 0

    async def translate(self, req):
        from app.services.translation.base import TranslationResult

        self.calls += 1
        if self.meanwhile is not None:
            await self.meanwhile()
        return TranslationResult(
            text="Réunion à 14h00", provider="test", model="test", input_tokens=1, output_tokens=1
        )


async def _change(message_id, change):
    from app.db.session import SessionLocal

    async with SessionLocal() as other:
        await change(other, await other.get(Message, message_id))
        await other.commit()


async def test_a_message_deleted_while_it_was_being_translated_is_not_pushed(session, monkeypatch):
    import datetime as dt

    a, b, chat, message = await _chat_with(session, "Зустріч")
    sent = _spy(monkeypatch)

    async def deleted_for_everyone():
        async def change(other, row):
            row.deleted_at = dt.datetime.now(dt.timezone.utc)

        await _change(message.id, change)

    await worker._handle(message.id, _TranslatesWhile(deleted_for_everyone))

    assert sent == []
    await _clean(session, chat, a, b)


async def test_a_message_edited_while_it_was_being_translated_does_not_push_the_old_text(
    session, monkeypatch
):
    import datetime as dt

    a, b, chat, message = await _chat_with(session, "Зустріч")
    sent = _spy(monkeypatch)

    async def edited():
        async def change(other, row):
            row.original_text = "Зустріч скасовано"
            row.edited_at = dt.datetime.now(dt.timezone.utc)

        await _change(message.id, change)

    await worker._handle(message.id, _TranslatesWhile(edited))

    assert sent == []
    await _clean(session, chat, a, b)


async def test_a_reader_who_hid_the_message_while_it_was_being_translated_is_not_pushed(
    session, monkeypatch
):
    from app.models import MessageDeletion

    a, b, chat, message = await _chat_with(session, "Зустріч")
    sent = _spy(monkeypatch)

    async def hidden_by_the_reader():
        from app.db.session import SessionLocal

        async with SessionLocal() as other:
            other.add(MessageDeletion(message_id=message.id, user_id=b.id))
            await other.commit()

    await worker._handle(message.id, _TranslatesWhile(hidden_by_the_reader))

    assert sent == []
    await _clean(session, chat, a, b)


async def test_translating_again_does_not_push_the_same_text_a_second_time(session, monkeypatch):
    a, b, chat, message = await _chat_with(session, "Зустріч")
    sent = _spy(monkeypatch)
    provider = _TranslatesWhile()

    await worker._handle(message.id, provider)
    await worker._handle(message.id, provider)

    assert sent == [([str(b.id)], push.PushContent(text="Réunion à 14h00"))]
    await _clean(session, chat, a, b)


async def test_a_translation_that_failed_and_then_worked_is_pushed_when_it_works(
    session, monkeypatch
):
    from app.services.translation import service as translation_service

    a, b, chat, message = await _chat_with(session, "Зустріч")
    sent = _spy(monkeypatch)
    monkeypatch.setattr(translation_service, "_RETRY_DELAY_SECONDS", 0)

    class _Broken:
        async def translate(self, req):
            raise RuntimeError("provider is down")

    await worker._handle(message.id, _Broken())
    await worker._handle(message.id, _TranslatesWhile())

    assert sent == [
        ([str(b.id)], None),
        ([str(b.id)], push.PushContent(text="Réunion à 14h00")),
    ]
    await _clean(session, chat, a, b)

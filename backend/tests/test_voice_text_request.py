import asyncio
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from app.api import deps
from app.core.config import settings
from app.core.redis import redis_client
from app.main import app
from app.models import MessageDeletion, User, VoiceTranscript
from app.services import chat as chat_service
from app.services import queue
from app.services import voice as voice_service

from conftest import signup, tiny_m4a


@pytest_asyncio.fixture(autouse=True)
async def switched_on(monkeypatch):
    monkeypatch.setattr(settings, "stt_provider", "mock")
    await redis_client.set(voice_service.WORKER_ALIVE_KEY, "1", ex=60)
    await redis_client.delete(queue.TRANSCRIPTION_QUEUE, queue.TRANSCRIPTION_PROCESSING)
    yield
    await redis_client.delete(queue.TRANSCRIPTION_QUEUE, queue.TRANSCRIPTION_PROCESSING)


def _url(scene, message_id=None, chat_id=None):
    return (
        f"/api/chats/{chat_id or scene['chat_id']}/messages/"
        f"{message_id or scene['message_id']}/voice-text"
    )


async def _press(client, scene, who="reader", **kwargs):
    return await client.post(_url(scene, **kwargs), headers=scene[who])


async def _rows(session, scene):
    session.expire_all()
    return (
        await session.scalars(
            select(VoiceTranscript).where(VoiceTranscript.attachment_id == scene["attachment_id"])
        )
    ).all()


async def _queued():
    return await redis_client.lrange(queue.TRANSCRIPTION_QUEUE, 0, -1)


async def _seed(session, scene, **values):
    session.add(VoiceTranscript(attachment_id=scene["attachment_id"], **values))
    await session.commit()


async def test_a_press_orders_the_recognition_and_queues_it_once(client, session, scene):
    response = await _press(client, scene)

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    [row] = await _rows(session, scene)
    assert row.status == "pending"
    assert await _queued() == [str(row.id)]


async def test_pressing_twice_costs_once(client, session, scene):
    await _press(client, scene)
    await _press(client, scene)

    assert len(await _rows(session, scene)) == 1
    assert len(await _queued()) == 1


async def test_two_presses_in_the_same_instant_order_one_recognition(
    client, session, scene, monkeypatch
):
    monkeypatch.delitem(app.dependency_overrides, deps.get_session)

    answers = await asyncio.gather(*(_press(client, scene) for _ in range(5)))

    assert {answer.status_code for answer in answers} == {202}
    assert len(await _rows(session, scene)) == 1
    assert len(await _queued()) == 1


async def test_a_second_reader_joins_the_wait_instead_of_ordering_again(client, session):
    sender_id, sender = await signup(client, "Olena")
    first_id, first = await signup(client, "Pierre")
    second_id, second = await signup(client, "Ines")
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
        headers={
            **sender,
            "content-type": "audio/mp4",
            "x-file-name": "voice.m4a",
            "x-audio-duration-ms": "5000",
        },
    )
    attachment_id = uuid.UUID(uploaded.json()["id"])
    message = await chat_service.send_message(
        session,
        await session.get(User, uuid.UUID(sender_id)),
        uuid.UUID(chat_id),
        "",
        "uk",
        attachment_id=attachment_id,
    )
    await session.commit()
    url = f"/api/chats/{chat_id}/messages/{message.id}/voice-text"

    assert (await client.post(url, headers=first)).status_code == 202
    assert (await client.post(url, headers=second)).status_code == 202

    [row] = (
        await session.scalars(
            select(VoiceTranscript).where(VoiceTranscript.attachment_id == attachment_id)
        )
    ).all()
    assert await _queued() == [str(row.id)]
    assert await voice_service.take_waiters(row.id) == {
        uuid.UUID(first_id),
        uuid.UUID(second_id),
    }


async def test_the_reader_who_pressed_is_remembered_for_when_the_words_arrive(
    client, session, scene
):
    await _press(client, scene)

    [row] = await _rows(session, scene)
    assert await voice_service.take_waiters(row.id) == {uuid.UUID(scene["reader_id"])}
    assert await voice_service.take_waiters(row.id) == set()


async def test_words_already_there_are_handed_back_and_nothing_is_ordered(
    client, session, scene
):
    await _seed(session, scene, status="done", language="uk", text="Зустріч о другій")

    response = await _press(client, scene)

    assert response.status_code == 202
    assert response.json() == {
        "status": "done",
        "language": "uk",
        "text": "Зустріч о другій",
        "failure": None,
    }
    assert await _queued() == []


async def test_a_recording_with_nothing_in_it_is_not_asked_for_again(client, session, scene):
    await _seed(session, scene, status="empty")

    response = await _press(client, scene)

    assert response.json()["status"] == "empty"
    assert await _queued() == []


async def test_a_failed_recognition_is_tried_again_by_a_press(client, session, scene):
    await _seed(session, scene, status="failed", failure="transcription_unavailable")

    response = await _press(client, scene)

    assert response.json()["status"] == "pending"
    [row] = await _rows(session, scene)
    assert (row.status, row.failure) == ("pending", None)
    assert await _queued() == [str(row.id)]


async def test_two_retries_in_the_same_instant_queue_one(client, session, scene, monkeypatch):
    await _seed(session, scene, status="failed")
    monkeypatch.delitem(app.dependency_overrides, deps.get_session)

    await asyncio.gather(*(_press(client, scene) for _ in range(5)))

    assert len(await _rows(session, scene)) == 1
    assert len(await _queued()) == 1


async def test_a_stranger_gets_nothing_and_orders_nothing(client, session, scene):
    _, stranger = await signup(client, "Stranger")

    response = await client.post(_url(scene), headers=stranger)

    assert response.status_code == 404
    assert await _rows(session, scene) == []
    assert await _queued() == []


async def test_the_chat_in_the_path_must_be_the_messages_own(client, session, scene):
    friend_id, _ = await signup(client, "Friend")
    other = (
        await client.post("/api/chats", json={"user_id": friend_id}, headers=scene["reader"])
    ).json()["id"]
    assert other != scene["chat_id"]

    response = await _press(client, scene, chat_id=other)

    assert response.status_code == 404
    assert await _rows(session, scene) == []


async def test_a_message_that_is_not_a_recording_is_not_found(client, session, scene):
    text = await chat_service.send_message(
        session,
        await session.get(User, uuid.UUID(scene["sender_id"])),
        uuid.UUID(scene["chat_id"]),
        "просто текст",
        "uk",
    )
    await session.commit()

    response = await _press(client, scene, message_id=text.id)

    assert response.status_code == 404
    assert await _queued() == []


async def test_a_message_deleted_for_everyone_cannot_be_recognised(client, session, scene):
    import datetime as dt

    from app.models import Message

    await session.execute(
        update(Message)
        .where(Message.id == scene["message_id"])
        .values(deleted_at=dt.datetime.now(dt.timezone.utc))
    )
    await session.commit()

    response = await _press(client, scene)

    assert response.status_code == 404
    assert await _rows(session, scene) == []


async def test_what_a_reader_hid_for_themselves_costs_nothing_and_looks_like_nothing(
    client, session, scene
):
    session.add(
        MessageDeletion(message_id=scene["message_id"], user_id=uuid.UUID(scene["reader_id"]))
    )
    await session.commit()

    response = await _press(client, scene)

    assert response.status_code == 404
    assert await _rows(session, scene) == []
    assert await _queued() == []


async def test_a_blocked_persons_recording_cannot_be_recognised_by_the_blocker(client, session):
    olena_id, olena = await signup(client, "Olena")
    pierre_id, pierre = await signup(client, "Pierre")
    chat_id = (await client.post("/api/chats", json={"user_id": pierre_id}, headers=olena)).json()[
        "id"
    ]
    assert (await client.post(f"/api/users/{pierre_id}/block", headers=olena)).status_code == 204
    uploaded = await client.post(
        "/api/attachments",
        content=tiny_m4a(),
        headers={
            **pierre,
            "content-type": "audio/mp4",
            "x-file-name": "voice.m4a",
            "x-audio-duration-ms": "5000",
        },
    )
    message = await chat_service.send_message(
        session,
        await session.get(User, uuid.UUID(pierre_id)),
        uuid.UUID(chat_id),
        "",
        "uk",
        attachment_id=uuid.UUID(uploaded.json()["id"]),
    )
    await session.commit()

    blocker = await client.post(
        f"/api/chats/{chat_id}/messages/{message.id}/voice-text", headers=olena
    )

    assert blocker.status_code == 404
    mine = (
        await session.scalars(
            select(VoiceTranscript).where(
                VoiceTranscript.attachment_id == uuid.UUID(uploaded.json()["id"])
            )
        )
    ).all()
    assert mine == []
    assert await _queued() == []


async def test_a_speaker_is_not_offered_their_own_words(client, session, scene):
    response = await _press(client, scene, who="sender")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "own_voice"
    assert await _rows(session, scene) == []
    assert await _queued() == []


async def test_without_signing_in_there_is_nothing(client, scene):
    response = await client.post(_url(scene))

    assert response.status_code == 401


async def test_while_recognition_is_switched_off_nothing_is_ordered(
    client, session, scene, monkeypatch
):
    monkeypatch.setattr(settings, "stt_provider", "")

    response = await _press(client, scene)

    assert response.status_code == 503
    assert await _rows(session, scene) == []
    assert await _queued() == []


async def _spend(session, dollars_of_audio_minutes: float):
    spent = VoiceTranscript(
        attachment_id=None,
        status="done",
        model="gpt-transcribe",
        audio_ms=int(dollars_of_audio_minutes * 60_000),
    )
    session.add(spent)
    await session.commit()


async def test_when_the_days_money_is_gone_a_new_order_is_refused_aloud(
    client, session, scene, monkeypatch
):
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0.01)
    await _spend(session, 10)

    response = await _press(client, scene)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "voice_budget_spent"
    assert await _rows(session, scene) == []
    assert await _queued() == []


async def test_a_ceiling_of_zero_switches_recognition_off_for_the_day(
    client, session, scene, monkeypatch
):
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0)

    response = await _press(client, scene)

    assert response.status_code == 429
    assert await _rows(session, scene) == []


async def test_a_spent_day_still_answers_what_is_already_known_or_under_way(
    client, session, scene, monkeypatch
):
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0.01)
    await _spend(session, 10)
    await _seed(session, scene, status="done", text="вже є", language="uk")

    done = await _press(client, scene)

    assert done.status_code == 202 and done.json()["text"] == "вже є"
    await session.execute(
        update(VoiceTranscript)
        .where(VoiceTranscript.attachment_id == scene["attachment_id"])
        .values(status="pending", text=None)
    )
    await session.commit()
    pending = await _press(client, scene)
    assert pending.status_code == 202 and pending.json()["status"] == "pending"


async def test_a_spent_day_refuses_a_retry_because_that_buys_something(
    client, session, scene, monkeypatch
):
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0.01)
    await _spend(session, 10)
    await _seed(session, scene, status="failed")

    response = await _press(client, scene)

    assert response.status_code == 429
    [row] = await _rows(session, scene)
    assert row.status == "failed"


async def test_a_press_is_counted_against_the_hourly_limit(client, scene, monkeypatch):
    from app.api import deps

    monkeypatch.setattr(deps, "VOICE_TEXT_MAX", 2)

    codes = [(await _press(client, scene)).status_code for _ in range(3)]

    assert codes == [202, 202, 429]


async def test_a_queue_that_will_not_take_it_leaves_nothing_stuck(
    client, session, scene, monkeypatch
):
    async def broken(transcript_id):
        raise ConnectionError("redis is down")

    monkeypatch.setattr(voice_service, "enqueue_transcription", broken)

    response = await _press(client, scene)

    assert response.status_code == 503
    [row] = await _rows(session, scene)
    assert row.status == "failed"

    monkeypatch.undo()
    monkeypatch.setattr(settings, "stt_provider", "mock")
    retry = await _press(client, scene)
    assert retry.json()["status"] == "pending"


async def test_nobody_is_left_waiting_for_words_that_are_already_there(client, session, scene):
    await _seed(session, scene, status="done", text="вже є", language="uk")

    await _press(client, scene)

    [row] = await _rows(session, scene)
    assert await voice_service.take_waiters(row.id) == set()


async def test_a_reader_is_on_the_list_before_the_status_is_read_so_a_finishing_worker_sees_them(
    client, session, scene, monkeypatch
):
    taken: list[set] = []
    original_add = voice_service.add_waiter

    async def add_then_the_worker_finishes(transcript_id, user_id):
        await original_add(transcript_id, user_id)
        await session.execute(
            update(VoiceTranscript)
            .where(VoiceTranscript.id == transcript_id)
            .values(status="done", text="щойно", language="uk")
        )
        await session.commit()
        taken.append(await voice_service.take_waiters(transcript_id))

    monkeypatch.setattr(voice_service, "add_waiter", add_then_the_worker_finishes)

    response = await _press(client, scene)

    assert response.json()["status"] == "done"
    assert taken == [{uuid.UUID(scene["reader_id"])}]
    [row] = await _rows(session, scene)
    assert await voice_service.take_waiters(row.id) == set()


@pytest.mark.parametrize("failure", ["voice_too_long", "message_gone"])
async def test_a_failure_asking_again_would_repeat_is_not_bought_again(
    client, session, scene, failure
):
    await _seed(session, scene, status="failed", failure=failure)

    response = await _press(client, scene)

    assert response.status_code == 202
    assert response.json()["status"] == "failed"
    assert await _queued() == []
    [row] = await _rows(session, scene)
    assert row.status == "failed"


async def test_a_failure_that_was_ours_can_be_asked_again(client, session, scene):
    await _seed(session, scene, status="failed", failure="transcription_unavailable")

    response = await _press(client, scene)

    assert response.json()["status"] == "pending"
    assert len(await _queued()) == 1


async def test_a_press_with_no_worker_running_is_refused_before_anything_is_ordered(
    client, session, scene
):
    await redis_client.delete(voice_service.WORKER_ALIVE_KEY)

    response = await _press(client, scene)

    assert response.status_code == 503
    assert await _rows(session, scene) == []
    assert await _queued() == []

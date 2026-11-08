import asyncio
import datetime as dt
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import update

from app.core.config import settings
from app.core.redis import redis_client
from app.db.session import SessionLocal
from app.main import background_plan
from app.models import ChatMember, Message, MessageDeletion, VoiceTranscript
from app.services import queue
from app.services import voice as voice_service
from app.services.transcription import worker
from app.services.transcription.base import (
    TranscriptionRejectedError,
    TranscriptionResult,
    TranscriptionUnavailableError,
)
from app.services.transcription.providers.mock import MockTranscriber

TEXT = "Please send me the quarterly report tomorrow morning"


class Says:
    def __init__(self, text=TEXT, language=None, audio_ms=23_400):
        self.text, self.language, self.audio_ms = text, language, audio_ms
        self.calls = 0

    async def transcribe(self, request):
        self.calls += 1
        return TranscriptionResult(
            text=self.text, language=self.language, audio_ms=self.audio_ms, model="gpt-transcribe"
        )


class Raises:
    def __init__(self, error):
        self.error = error

    async def transcribe(self, request):
        raise self.error


@pytest_asyncio.fixture(autouse=True)
async def frames(monkeypatch):
    sent: list[tuple[list, dict]] = []

    async def capture(user_ids, frame):
        if frame["type"].startswith("voice."):
            sent.append((list(user_ids), frame))

    monkeypatch.setattr(worker.hub, "send_to_users", capture)
    monkeypatch.setattr(settings, "stt_provider", "mock")
    await redis_client.delete(queue.TRANSCRIPTION_QUEUE, queue.TRANSCRIPTION_PROCESSING)
    yield sent
    await redis_client.delete(queue.TRANSCRIPTION_QUEUE, queue.TRANSCRIPTION_PROCESSING)


async def _pending(session, scene, **values):
    row = VoiceTranscript(attachment_id=scene["attachment_id"], status="pending", **values)
    session.add(row)
    await session.commit()
    return row.id


async def _row(session, row_id):
    session.expire_all()
    return await session.get(VoiceTranscript, row_id)


async def test_the_words_are_stored_and_only_the_other_readers_are_told(session, scene, frames):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says())

    row = await _row(session, row_id)
    assert (row.status, row.text, row.language, row.model) == (
        "done", TEXT, "en", "gpt-transcribe"
    )
    assert row.audio_ms == 23_400 and row.finished_at is not None
    [(audience, frame)] = frames
    assert audience == [uuid.UUID(scene["reader_id"])]
    assert frame["type"] == "voice.transcribed"
    assert frame["payload"] == {
        "chat_id": scene["chat_id"],
        "message_id": str(scene["message_id"]),
        "attachment_id": str(scene["attachment_id"]),
        "status": "done",
        "language": "en",
        "text": TEXT,
        "failure": None,
    }


async def test_the_message_learns_the_language_that_was_actually_spoken(session, scene):
    row_id = await _pending(session, scene)
    assert (await session.get(Message, scene["message_id"])).source_lang == "uk"

    await worker.transcribe_recording(row_id, Says())

    session.expire_all()
    assert (await session.get(Message, scene["message_id"])).source_lang == "en"


async def test_a_language_the_provider_names_is_believed_when_we_speak_it(session, scene):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says(text="ok", language="fr"))

    assert (await _row(session, row_id)).language == "fr"


async def test_nothing_said_is_empty_and_still_paid_for(session, scene, frames):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says(text="  \n "))

    row = await _row(session, row_id)
    assert (row.status, row.text, row.audio_ms) == ("empty", None, 23_400)
    assert frames[0][1]["payload"]["status"] == "empty"


async def test_a_sign_off_written_over_a_few_seconds_of_silence_is_empty(session, scene):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says(text="Дякую за перегляд!", audio_ms=1_500))

    assert (await _row(session, row_id)).status == "empty"


async def test_the_same_sign_off_in_a_long_message_is_kept(session, scene):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says(text="Дякую за перегляд!", audio_ms=23_400))

    assert (await _row(session, row_id)).status == "done"


def test_a_stated_length_cannot_undercut_what_the_file_weighs():
    assert worker.billed_ms(5_000, None, 1_200_000) == 600_000
    assert worker.billed_ms(5_000, None, 4_000) == 5_000
    assert worker.billed_ms(5_000, 40_000, 10_000) == 40_000
    assert worker.billed_ms(50_000, 40_000, 10_000) == 50_000


async def test_the_provider_hearing_more_than_was_stated_is_charged_for(session, scene):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says(audio_ms=40_000))

    assert (await _row(session, row_id)).audio_ms == 40_000


async def test_audio_far_longer_than_allowed_is_refused_but_charged(session, scene, frames):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Says(audio_ms=400_000))

    row = await _row(session, row_id)
    assert (row.status, row.failure, row.text, row.audio_ms) == (
        "failed", "voice_too_long", None, 400_000
    )
    assert frames[0][1]["type"] == "voice.transcription_failed"
    assert frames[0][1]["payload"]["failure"] == "voice_too_long"


async def test_a_spent_day_stops_it_before_the_provider_is_called(
    session, scene, frames, monkeypatch
):
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0.0)
    row_id = await _pending(session, scene)
    provider = Says()

    await worker.transcribe_recording(row_id, provider)

    assert provider.calls == 0
    row = await _row(session, row_id)
    assert (row.status, row.failure, row.audio_ms) == ("failed", "voice_budget_spent", None)
    assert frames[0][1]["payload"]["failure"] == "voice_budget_spent"


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (TranscriptionUnavailableError(), "transcription_unavailable"),
        (TranscriptionRejectedError(), "transcription_rejected"),
        (RuntimeError("boom"), "transcription_unavailable"),
    ],
)
async def test_a_provider_that_fails_leaves_a_failed_row_and_no_bill(
    session, scene, frames, error, code
):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Raises(error))

    row = await _row(session, row_id)
    assert (row.status, row.failure, row.audio_ms, row.text) == ("failed", code, None, None)
    assert row.finished_at is not None
    assert frames[0][1]["type"] == "voice.transcription_failed"


async def test_a_call_that_never_returns_is_cut_off(session, scene, monkeypatch):
    class Hangs:
        async def transcribe(self, request):
            await asyncio.sleep(30)

    monkeypatch.setattr(worker, "TOTAL_SECONDS", 0.05)
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, Hangs())

    row = await _row(session, row_id)
    assert (row.status, row.failure) == ("failed", "transcription_unavailable")


async def test_a_message_deleted_during_the_call_keeps_the_bill_and_not_the_words(
    session, scene, frames
):
    class DeletedMeanwhile(Says):
        async def transcribe(self, request):
            async with SessionLocal() as other:
                await other.execute(
                    update(Message)
                    .where(Message.id == scene["message_id"])
                    .values(deleted_at=dt.datetime.now(dt.timezone.utc))
                )
                await other.commit()
            return await super().transcribe(request)

    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, DeletedMeanwhile())

    row = await _row(session, row_id)
    assert (row.status, row.failure, row.text, row.language) == (
        "failed", "message_gone", None, None
    )
    assert row.audio_ms == 23_400
    assert frames == []


async def test_a_message_already_deleted_is_not_even_sent_to_the_provider(session, scene):
    await session.execute(
        update(Message)
        .where(Message.id == scene["message_id"])
        .values(deleted_at=dt.datetime.now(dt.timezone.utc))
    )
    row_id = await _pending(session, scene)
    await session.commit()
    provider = Says()

    await worker.transcribe_recording(row_id, provider)

    assert provider.calls == 0
    assert (await _row(session, row_id)).failure == "message_gone"


async def test_a_reader_who_hid_the_message_is_not_told(session, scene, frames):
    session.add(
        MessageDeletion(message_id=scene["message_id"], user_id=uuid.UUID(scene["reader_id"]))
    )
    row_id = await _pending(session, scene)
    await session.commit()

    await worker.transcribe_recording(row_id, Says())

    assert (await _row(session, row_id)).status == "done"
    assert frames == []


async def test_a_retry_adds_to_what_the_failed_attempt_already_cost(session, scene):
    row_id = await _pending(session, scene, audio_ms=10_000)

    await worker.transcribe_recording(row_id, Says())

    assert (await _row(session, row_id)).audio_ms == 33_400


async def test_words_already_recognised_are_not_bought_twice(session, scene):
    row_id = await _pending(session, scene)
    first = Says()
    await worker.transcribe_recording(row_id, first)
    second = Says(text="another")

    await worker.transcribe_recording(row_id, second)

    assert second.calls == 0
    assert (await _row(session, row_id)).text == TEXT


async def test_a_row_that_is_gone_is_not_an_error(session):
    await worker.transcribe_recording(uuid.uuid4(), Says())


async def test_the_mock_provider_runs_end_to_end(session, scene):
    row_id = await _pending(session, scene)

    await worker.transcribe_recording(row_id, MockTranscriber(text="Привіт, як справи вдома?"))

    row = await _row(session, row_id)
    assert (row.status, row.language, row.model) == ("done", "uk", "mock-1")


async def test_the_loop_takes_a_queued_recording_through_and_acknowledges_it(session, scene):
    row_id = await _pending(session, scene)
    await queue.enqueue_transcription(row_id)
    task = asyncio.create_task(worker.run_transcription_worker(Says()))
    try:
        for _ in range(100):
            if (await _row(session, row_id)).status == "done":
                break
            await asyncio.sleep(0.05)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert (await _row(session, row_id)).status == "done"
    assert await redis_client.lrange(queue.TRANSCRIPTION_PROCESSING, 0, -1) == []


async def test_the_queue_giving_up_fails_the_row_so_it_can_be_asked_for_again(session, scene):
    row_id = await _pending(session, scene)

    await worker.abandon(str(row_id))

    row = await _row(session, row_id)
    assert (row.status, row.failure) == ("failed", "transcription_unavailable")
    assert row.finished_at is not None


async def test_giving_up_does_not_undo_a_row_that_finished(session, scene):
    row_id = await _pending(session, scene)
    await worker.transcribe_recording(row_id, Says())

    await worker.abandon(str(row_id))

    assert (await _row(session, row_id)).status == "done"


async def test_a_pending_row_the_queue_forgot_is_queued_again(session, scene):
    row_id = await _pending(session, scene)
    await session.execute(
        update(VoiceTranscript)
        .where(VoiceTranscript.id == row_id)
        .values(created_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10))
    )
    await session.commit()

    assert await worker.requeue_forgotten_transcriptions() == 1
    assert await redis_client.lrange(queue.TRANSCRIPTION_QUEUE, 0, -1) == [str(row_id)]
    assert await worker.requeue_forgotten_transcriptions() == 0


async def test_an_old_row_the_queue_still_holds_is_not_queued_twice(session, scene):
    row_id = await _pending(session, scene)
    await session.execute(
        update(VoiceTranscript)
        .where(VoiceTranscript.id == row_id)
        .values(created_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10))
    )
    await session.commit()
    await queue.enqueue_transcription(row_id)

    await worker.requeue_forgotten_transcriptions()
    assert (await redis_client.lrange(queue.TRANSCRIPTION_QUEUE, 0, -1)).count(str(row_id)) == 1


async def test_two_workers_given_the_same_row_pay_once(session, scene):
    row_id = await _pending(session, scene)
    first, second = Says(), Says()

    await asyncio.gather(
        worker.transcribe_recording(row_id, first), worker.transcribe_recording(row_id, second)
    )

    assert first.calls + second.calls == 1
    assert (await _row(session, row_id)).audio_ms == 23_400


async def test_a_message_deleted_after_the_words_were_written_gets_no_frame(
    session, scene, frames
):
    row_id = await _pending(session, scene)
    await worker.transcribe_recording(row_id, Says())
    frames.clear()
    await session.execute(
        update(Message)
        .where(Message.id == scene["message_id"])
        .values(deleted_at=dt.datetime.now(dt.timezone.utc))
    )
    await session.commit()
    job = await worker._claim_row(row_id)
    assert job is None

    await worker._announce(
        worker._Job(
            row_id, scene["attachment_id"], scene["message_id"], uuid.UUID(scene["chat_id"]),
            uuid.uuid4(), "k", "audio/mp4", 1, "uk",
        ),
        "done",
        text="x",
    )

    assert frames == []


def test_only_a_worker_with_a_recogniser_and_storage_runs_the_loops(monkeypatch):
    monkeypatch.setattr(settings, "storage_provider", "memory")
    names = lambda role, transcriber: [  # noqa: E731
        name for name, _ in background_plan(role, None, transcriber)
    ]

    assert {"transcription_worker", "transcription_reaper"} <= set(names("worker", MockTranscriber()))
    assert not [n for n in names("worker", None) if n.startswith("transcription")]
    assert not [n for n in names("api", MockTranscriber()) if n.startswith("transcription")]


async def test_waiters_are_forgotten_when_the_recognition_fails(session, scene):
    row_id = await _pending(session, scene)
    await voice_service.add_waiter(row_id, uuid.UUID(scene["reader_id"]))

    await worker.transcribe_recording(row_id, Raises(TranscriptionUnavailableError()))

    assert await voice_service.take_waiters(row_id) == set()


async def test_a_reader_who_cleared_the_chat_after_the_message_is_not_told(
    session, scene, frames
):
    await session.execute(
        update(ChatMember)
        .where(ChatMember.chat_id == uuid.UUID(scene["chat_id"]),
               ChatMember.user_id == uuid.UUID(scene["reader_id"]))
        .values(hidden_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=5))
    )
    row_id = await _pending(session, scene)
    await session.commit()

    await worker.transcribe_recording(row_id, Says())

    assert (await _row(session, row_id)).status == "done"
    assert frames == []


async def test_a_worker_stopped_after_the_answer_still_writes_the_bill(
    session, scene, monkeypatch
):
    started = asyncio.Event()
    real = worker._record

    async def slowly(*args, **kwargs):
        started.set()
        await asyncio.sleep(0.2)
        return await real(*args, **kwargs)

    monkeypatch.setattr(worker, "_record", slowly)
    row_id = await _pending(session, scene)
    task = asyncio.create_task(worker.transcribe_recording(row_id, Says()))
    await started.wait()

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0.6)

    row = await _row(session, row_id)
    assert (row.status, row.audio_ms) == ("done", 23_400)


def test_a_recogniser_that_cannot_be_set_up_is_left_off_not_fatal(monkeypatch):
    from app.main import build_transcriber

    monkeypatch.setattr(settings, "stt_provider", "openai")
    monkeypatch.setattr(settings, "stt_api_key", "")
    assert build_transcriber() is None
    monkeypatch.setattr(settings, "stt_provider", "")
    assert build_transcriber() is None


async def test_the_loop_says_it_is_alive(session, scene):
    await redis_client.delete(voice_service.WORKER_ALIVE_KEY)
    task = asyncio.create_task(worker.run_transcription_worker(Says()))
    try:
        for _ in range(60):
            if await redis_client.exists(voice_service.WORKER_ALIVE_KEY):
                break
            await asyncio.sleep(0.05)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert await redis_client.exists(voice_service.WORKER_ALIVE_KEY) == 1

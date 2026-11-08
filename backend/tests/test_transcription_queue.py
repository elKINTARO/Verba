import time
import uuid

import pytest

from app.core.redis import redis_client
from app.services import queue
from app.services.transcription.providers.openai import TIMEOUT_SECONDS

STARTED = "queue:transcriptions:started"
ATTEMPTS = "queue:transcriptions:attempts"


@pytest.fixture(autouse=True)
async def clean():
    keys = [
        queue.TRANSCRIPTION_QUEUE,
        queue.TRANSCRIPTION_PROCESSING,
        STARTED,
        ATTEMPTS,
        queue.TRANSLATION_QUEUE,
        queue.TRANSLATION_PROCESSING,
        queue.DOCUMENT_QUEUE,
        queue.DOCUMENT_PROCESSING,
        "queue:translations:started",
        "queue:documents:started",
    ]
    await redis_client.delete(*keys)
    yield
    await redis_client.delete(*keys)


async def _nobody_cares(raw: str) -> None:
    return None


async def _queued() -> list[str]:
    return await redis_client.lrange(queue.TRANSCRIPTION_QUEUE, 0, -1)


async def _processing() -> list[str]:
    return await redis_client.lrange(queue.TRANSCRIPTION_PROCESSING, 0, -1)


async def _age(work: uuid.UUID, seconds: float) -> None:
    await redis_client.hset(STARTED, str(work), str(time.time() - seconds))


def test_recognition_waits_in_a_queue_of_its_own():
    assert len({queue.TRANSCRIPTION_QUEUE, queue.TRANSLATION_QUEUE, queue.DOCUMENT_QUEUE}) == 3


def test_the_stale_window_outlasts_what_a_call_to_the_provider_may_take():
    assert queue.TRANSCRIPTION_STALE_AFTER_SECONDS > TIMEOUT_SECONDS * 3


def test_a_recording_is_given_longer_than_a_chat_message_and_less_than_a_document():
    assert queue.STALE_AFTER_SECONDS < queue.TRANSCRIPTION_STALE_AFTER_SECONDS
    assert queue.TRANSCRIPTION_STALE_AFTER_SECONDS < queue.DOCUMENT_STALE_AFTER_SECONDS


class TestClaiming:
    async def test_a_claim_moves_the_work_rather_than_removing_it(self):
        work = uuid.uuid4()
        await queue.enqueue_transcription(work)

        claimed = await queue.claim_transcription(timeout=1)

        assert claimed == work
        assert await _queued() == []
        assert await _processing() == [str(work)]

    async def test_finishing_clears_it_for_good(self):
        work = uuid.uuid4()
        await queue.enqueue_transcription(work)
        await queue.claim_transcription(timeout=1)

        await queue.finish_transcription(work)

        assert await _processing() == []
        assert await redis_client.hget(STARTED, str(work)) is None
        assert await redis_client.hget(ATTEMPTS, str(work)) is None

    async def test_an_empty_queue_answers_nothing(self):
        assert await queue.claim_transcription(timeout=1) is None

    async def test_work_waiting_elsewhere_is_not_claimed_as_a_recording(self):
        await queue.enqueue_translation(uuid.uuid4())
        await queue.enqueue_document(uuid.uuid4())

        assert await queue.claim_transcription(timeout=1) is None

    async def test_a_recording_waiting_is_not_claimed_as_anything_else(self):
        await queue.enqueue_transcription(uuid.uuid4())

        assert await queue.claim_translation(timeout=1) is None
        assert await queue.claim_document(timeout=1) is None


class TestReleasing:
    async def test_a_release_puts_it_at_the_front_and_costs_no_attempt(self):
        first, second = uuid.uuid4(), uuid.uuid4()
        await queue.enqueue_transcription(first)
        await queue.enqueue_transcription(second)
        await queue.claim_transcription(timeout=1)

        await queue.release_transcription(first)

        assert await _queued() == [str(first), str(second)]
        assert await _processing() == []
        assert await redis_client.hget(ATTEMPTS, str(first)) is None


class TestReclaiming:
    async def test_a_recording_being_recognised_is_left_alone(self):
        work = uuid.uuid4()
        await queue.enqueue_transcription(work)
        await queue.claim_transcription(timeout=1)
        await _age(work, queue.TRANSCRIPTION_STALE_AFTER_SECONDS - 5)

        assert await queue.reclaim_stale_transcriptions(_nobody_cares) == 0
        assert await _processing() == [str(work)]

    async def test_work_whose_worker_never_returned_is_requeued(self):
        work = uuid.uuid4()
        await queue.enqueue_transcription(work)
        await queue.claim_transcription(timeout=1)
        await _age(work, queue.TRANSCRIPTION_STALE_AFTER_SECONDS + 1)

        assert await queue.reclaim_stale_transcriptions(_nobody_cares) == 1
        assert await _queued() == [str(work)]
        assert await _processing() == []

    async def test_a_recording_that_keeps_killing_its_worker_is_given_up_on_aloud(self, caplog):
        work = uuid.uuid4()
        gave_up: list[str] = []

        async def on_give_up(raw: str) -> None:
            gave_up.append(raw)

        await queue.enqueue_transcription(work)
        for _ in range(queue.MAX_ATTEMPTS):
            await queue.claim_transcription(timeout=1)
            await _age(work, queue.TRANSCRIPTION_STALE_AFTER_SECONDS + 1)
            assert await queue.reclaim_stale_transcriptions(on_give_up) == 1
        assert gave_up == []

        await queue.claim_transcription(timeout=1)
        await _age(work, queue.TRANSCRIPTION_STALE_AFTER_SECONDS + 1)
        reclaimed = await queue.reclaim_stale_transcriptions(on_give_up)

        assert reclaimed == 0
        assert gave_up == [str(work)]
        assert await _queued() == []
        assert await _processing() == []
        assert [record for record in caplog.records if record.levelname == "ERROR"]

    async def test_reclaiming_recordings_leaves_stale_messages_alone(self):
        message = uuid.uuid4()
        await queue.enqueue_translation(message)
        await queue.claim_translation(timeout=1)
        await redis_client.hset(
            "queue:translations:started",
            str(message),
            str(time.time() - queue.STALE_AFTER_SECONDS - 1),
        )

        assert await queue.reclaim_stale_transcriptions(_nobody_cares) == 0
        assert await redis_client.lrange(queue.TRANSLATION_PROCESSING, 0, -1) == [str(message)]

    async def test_what_the_queue_holds_is_what_it_reports(self):
        waiting, working = uuid.uuid4(), uuid.uuid4()
        await queue.enqueue_transcription(working)
        await queue.claim_transcription(timeout=1)
        await queue.enqueue_transcription(waiting)

        assert await queue.transcriptions_in_flight() == {str(waiting), str(working)}


class TestAClaimIsHeldWhileTheRecordingIsRecognised:
    async def test_a_beat_keeps_a_slow_call_out_of_the_reclaim(self):
        work = uuid.uuid4()
        await queue.enqueue_transcription(work)
        await queue.claim_transcription(timeout=1)

        async with queue.transcribing(work):
            await _age(work, queue.TRANSCRIPTION_STALE_AFTER_SECONDS + 1)
            assert await queue.reclaim_stale_transcriptions(_nobody_cares) == 1, "no beat yet"

            await queue.TRANSCRIPTIONS.touch(work)
            assert await queue.reclaim_stale_transcriptions(_nobody_cares) == 0

    async def test_the_beat_stops_when_the_work_does(self):
        work = uuid.uuid4()
        await queue.enqueue_transcription(work)
        await queue.claim_transcription(timeout=1)

        async with queue.transcribing(work):
            pass

        await _age(work, queue.TRANSCRIPTION_STALE_AFTER_SECONDS + 1)
        assert await queue.reclaim_stale_transcriptions(_nobody_cares) == 1, "the heartbeat outlived the work"


async def test_giving_up_cannot_be_left_to_nobody():
    import inspect

    parameter = inspect.signature(queue.reclaim_stale_transcriptions).parameters["on_give_up"]

    assert parameter.default is inspect.Parameter.empty

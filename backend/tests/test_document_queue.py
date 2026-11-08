import asyncio
import time
import uuid

import pytest

from app.core.redis import redis_client
from app.services import queue
from app.services.translation import documents as document_translation

STARTED = "queue:documents:started"
ATTEMPTS = "queue:documents:attempts"


@pytest.fixture(autouse=True)
async def clean():
    keys = [
        queue.DOCUMENT_QUEUE,
        queue.DOCUMENT_PROCESSING,
        STARTED,
        ATTEMPTS,
        queue.TRANSLATION_QUEUE,
        queue.TRANSLATION_PROCESSING,
        "queue:translations:started",
        "queue:translations:attempts",
    ]
    await redis_client.delete(*keys)
    yield
    await redis_client.delete(*keys)


async def _queued() -> list[str]:
    return await redis_client.lrange(queue.DOCUMENT_QUEUE, 0, -1)


async def _processing() -> list[str]:
    return await redis_client.lrange(queue.DOCUMENT_PROCESSING, 0, -1)


async def _age(translation_id: uuid.UUID, seconds: float) -> None:
    await redis_client.hset(STARTED, str(translation_id), str(time.time() - seconds))


def test_the_stale_window_outlasts_the_time_a_document_may_spend_translating():
    assert queue.DOCUMENT_STALE_AFTER_SECONDS > document_translation.BUDGET_SECONDS


def test_a_document_is_given_far_longer_than_a_chat_message():
    assert queue.DOCUMENT_STALE_AFTER_SECONDS > queue.STALE_AFTER_SECONDS


def test_documents_wait_in_their_own_queue():
    assert queue.DOCUMENT_QUEUE != queue.TRANSLATION_QUEUE


class TestClaiming:
    async def test_a_claim_moves_the_work_rather_than_removing_it(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)

        claimed = await queue.claim_document(timeout=1)

        assert claimed == work
        assert await _queued() == []
        assert await _processing() == [str(work)]

    async def test_finishing_clears_it_for_good(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)

        await queue.finish_document(work)

        assert await _processing() == []
        assert await redis_client.hget(STARTED, str(work)) is None

    async def test_an_empty_queue_answers_nothing(self):
        assert await queue.claim_document(timeout=1) is None

    async def test_a_message_waiting_elsewhere_is_not_claimed_as_a_document(self):
        await queue.enqueue_translation(uuid.uuid4())

        assert await queue.claim_document(timeout=1) is None

    async def test_a_document_waiting_is_not_claimed_as_a_message(self):
        await queue.enqueue_document(uuid.uuid4())

        assert await queue.claim_translation(timeout=1) is None


class TestReleasing:
    async def test_a_release_puts_it_at_the_front(self):
        first, second = uuid.uuid4(), uuid.uuid4()
        await queue.enqueue_document(first)
        await queue.enqueue_document(second)
        await queue.claim_document(timeout=1)

        await queue.release_document(first)

        assert await _queued() == [str(first), str(second)]
        assert await _processing() == []

    async def test_a_release_costs_no_attempt(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)

        await queue.release_document(work)

        assert await redis_client.hget(ATTEMPTS, str(work)) is None


class TestReclaiming:
    async def test_a_document_still_being_translated_is_left_alone(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)
        await _age(work, document_translation.BUDGET_SECONDS)

        assert await queue.reclaim_stale_documents() == 0
        assert await _processing() == [str(work)]

    async def test_work_whose_worker_never_returned_is_requeued(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)
        await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)

        assert await queue.reclaim_stale_documents() == 1
        assert await _queued() == [str(work)]
        assert await _processing() == []

    async def test_a_document_that_keeps_killing_its_worker_is_dropped(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        for _ in range(queue.MAX_ATTEMPTS):
            await queue.claim_document(timeout=1)
            await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
            assert await queue.reclaim_stale_documents() == 1

        await queue.claim_document(timeout=1)
        await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
        reclaimed = await queue.reclaim_stale_documents()

        assert reclaimed == 0
        assert await _queued() == []
        assert await _processing() == []

    async def test_giving_up_says_so_loudly(self, caplog):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        for _ in range(queue.MAX_ATTEMPTS + 1):
            await queue.claim_document(timeout=1)
            await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
            await queue.reclaim_stale_documents()

        assert [record for record in caplog.records if record.levelname == "ERROR"]

    async def test_a_nonsense_timestamp_is_treated_as_abandoned(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)
        await redis_client.hset(STARTED, str(work), "not a time")

        assert await queue.reclaim_stale_documents() == 1

    async def test_reclaiming_documents_leaves_stale_messages_alone(self):
        message = uuid.uuid4()
        await queue.enqueue_translation(message)
        await queue.claim_translation(timeout=1)
        await redis_client.hset(
            "queue:translations:started",
            str(message),
            str(time.time() - queue.STALE_AFTER_SECONDS - 1),
        )

        assert await queue.reclaim_stale_documents() == 0
        assert await redis_client.lrange(queue.TRANSLATION_PROCESSING, 0, -1) == [str(message)]


class TestAClaimIsHeldWhileTheDocumentIsTranslated:
    async def test_a_beat_keeps_a_long_document_out_of_the_reclaim(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)

        async with queue.translating_document(work):
            await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
            assert await queue.reclaim_stale_documents() == 1, "no beat yet: this is the bug"

            await queue.DOCUMENTS.touch(work)
            assert await queue.reclaim_stale_documents() == 0

    async def test_the_beat_stops_when_the_document_does(self):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(timeout=1)

        async with queue.translating_document(work):
            pass

        await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
        assert await queue.reclaim_stale_documents() == 1, "the heartbeat outlived the work"

    def test_the_window_no_longer_has_to_guess_the_whole_job(self):
        beat = queue.DOCUMENTS.stale_after_seconds / 3

        assert beat < document_translation.BUDGET_SECONDS, (
            "a document that only calls the model would still age out between beats"
        )
        assert beat * 2 < queue.DOCUMENT_STALE_AFTER_SECONDS, (
            "two lost beats must not be enough to lose the claim"
        )


async def test_the_document_loop_holds_its_claim_while_it_works(monkeypatch):
    from app.services.documents import worker as document_worker

    monkeypatch.setattr(queue.DOCUMENTS, "stale_after_seconds", 0.3)
    work = uuid.uuid4()
    await queue.enqueue_document(work)
    working = asyncio.Event()

    async def slow(translation_id, provider):
        working.set()
        await asyncio.sleep(1.2)

    monkeypatch.setattr(document_worker, "translate_document", slow)

    task = asyncio.create_task(document_worker.run_document_worker(provider=object()))
    await asyncio.wait_for(working.wait(), 2)
    await asyncio.sleep(0.9)
    reclaimed = await queue.reclaim_stale_documents()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert reclaimed == 0, "a live worker's document was handed to a second one"


class TestAClaimThatLostItsStartTime:
    async def test_it_is_seen_rather_than_held_forever(self, monkeypatch):
        work = uuid.uuid4()
        await queue.enqueue_document(work)

        async def blip(*args, **kwargs):
            raise ConnectionError("redis went away between the move and the time")

        monkeypatch.setattr(redis_client, "hset", blip)
        with pytest.raises(ConnectionError):
            await queue.claim_document(1)
        monkeypatch.undo()

        await queue.reclaim_stale_documents()

        assert await redis_client.hexists(STARTED, str(work))

    async def test_it_ages_like_any_other_and_comes_back(self):
        work = uuid.uuid4()
        await redis_client.rpush(queue.DOCUMENT_PROCESSING, str(work))
        await queue.reclaim_stale_documents()
        await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)

        assert await queue.reclaim_stale_documents() == 1
        assert await _queued() == [str(work)]

    async def test_adopting_it_does_not_overwrite_a_claim_that_is_merely_mid_way(self):
        work = uuid.uuid4()
        await redis_client.rpush(queue.DOCUMENT_PROCESSING, str(work))
        its_own_time = str(time.time() - 30)
        await redis_client.hset(STARTED, str(work), its_own_time)

        await queue.reclaim_stale_documents()

        assert await redis_client.hget(STARTED, str(work)) == its_own_time
        assert await _processing() == [str(work)]


class TestTwoReapersAtOnce:
    async def _both_read_before_either_writes(self, monkeypatch):
        real = redis_client.hgetall
        both_read = asyncio.Barrier(2)

        async def read_then_wait(key):
            value = await real(key)
            await both_read.wait()
            return value

        monkeypatch.setattr(redis_client, "hgetall", read_then_wait)

    async def test_an_abandoned_document_is_queued_once(self, monkeypatch):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(1)
        await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
        await self._both_read_before_either_writes(monkeypatch)

        taken = await asyncio.gather(
            queue.reclaim_stale_documents(), queue.reclaim_stale_documents()
        )

        assert sorted(taken) == [0, 1]
        assert await _queued() == [str(work)]
        assert await redis_client.hget(ATTEMPTS, str(work)) == "1"

    async def test_work_claimed_again_after_the_other_requeued_it_is_left_alone(self):
        work = uuid.uuid4()
        await redis_client.rpush(queue.DOCUMENT_PROCESSING, str(work))
        stale = str(time.time() - queue.DOCUMENT_STALE_AFTER_SECONDS - 1)
        await redis_client.hset(STARTED, str(work), str(time.time()))

        taken = await redis_client.eval(
            queue._TAKE_IF_UNCHANGED, 2, STARTED, queue.DOCUMENT_PROCESSING, str(work), stale
        )

        assert taken == 0
        assert await _processing() == [str(work)]

    async def test_work_that_finished_meanwhile_is_not_brought_back(self, monkeypatch):
        work = uuid.uuid4()
        await queue.enqueue_document(work)
        await queue.claim_document(1)
        await _age(work, queue.DOCUMENT_STALE_AFTER_SECONDS + 1)
        real = redis_client.hgetall

        async def worker_finishes_right_after_the_read(key):
            value = await real(key)
            await queue.finish_document(work)
            return value

        monkeypatch.setattr(redis_client, "hgetall", worker_finishes_right_after_the_read)

        assert await queue.reclaim_stale_documents() == 0
        assert await _queued() == []
        assert await redis_client.hget(ATTEMPTS, str(work)) is None

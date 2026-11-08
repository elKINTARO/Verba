import asyncio
import time
import uuid

import pytest

from app.core.redis import redis_client
from app.services import queue
from app.services.translation import worker as worker_module


@pytest.fixture(autouse=True)
async def clean():
    keys = [
        queue.TRANSLATION_QUEUE,
        queue.TRANSLATION_PROCESSING,
        "queue:translations:started",
        "queue:translations:attempts",
    ]
    await redis_client.delete(*keys)
    yield
    await redis_client.delete(*keys)


async def _queued() -> list[str]:
    return await redis_client.lrange(queue.TRANSLATION_QUEUE, 0, -1)


async def _processing() -> list[str]:
    return await redis_client.lrange(queue.TRANSLATION_PROCESSING, 0, -1)


async def _age(message_id: uuid.UUID, seconds: float) -> None:
    """Backdate the claim, so staleness can be tested without waiting for it."""
    await redis_client.hset(
        "queue:translations:started", str(message_id), str(time.time() - seconds)
    )


class TestClaiming:
    async def test_a_claim_moves_the_work_rather_than_removing_it(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)

        claimed = await queue.claim_translation(timeout=1)

        assert claimed == mid
        assert await _queued() == []
        assert await _processing() == [str(mid)]

    async def test_finishing_clears_it_for_good(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)

        await queue.finish_translation(mid)

        assert await _processing() == []
        assert await _queued() == []

    async def test_an_empty_queue_answers_nothing(self):
        assert await queue.claim_translation(timeout=1) is None


class TestGivingWorkBack:
    async def test_a_release_puts_it_at_the_front(self):
        first, second = uuid.uuid4(), uuid.uuid4()
        await queue.enqueue_translation(first)
        await queue.enqueue_translation(second)
        await queue.claim_translation(timeout=1)

        await queue.release_translation(first)

        assert await _queued() == [str(first), str(second)]
        assert await _processing() == []

    async def test_a_release_costs_no_attempt(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)

        await queue.release_translation(mid)

        assert await redis_client.hget("queue:translations:attempts", str(mid)) is None


class TestReclaimingWhatWasAbandoned:
    async def test_work_still_in_progress_is_left_alone(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)

        assert await queue.reclaim_stale_translations() == 0
        assert await _processing() == [str(mid)]

    async def test_work_whose_worker_never_returned_is_requeued(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)
        await _age(mid, queue.STALE_AFTER_SECONDS + 1)

        assert await queue.reclaim_stale_translations() == 1
        assert await _queued() == [str(mid)]
        assert await _processing() == []

    async def test_the_reader_goes_back_to_waiting_rather_than_being_offered_a_button(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)
        await queue.clear_translation_pending(mid)
        await _age(mid, queue.STALE_AFTER_SECONDS + 1)

        await queue.reclaim_stale_translations()

        assert await queue.is_translation_pending(mid) is True

    async def test_a_message_that_keeps_killing_its_worker_is_dropped(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        for _ in range(queue.MAX_ATTEMPTS):
            await queue.claim_translation(timeout=1)
            await _age(mid, queue.STALE_AFTER_SECONDS + 1)
            assert await queue.reclaim_stale_translations() == 1

        await queue.claim_translation(timeout=1)
        await _age(mid, queue.STALE_AFTER_SECONDS + 1)

        assert await queue.reclaim_stale_translations() == 0
        assert await _queued() == []
        assert await _processing() == []

    async def test_a_nonsense_timestamp_is_treated_as_abandoned(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)
        await redis_client.hset("queue:translations:started", str(mid), "not-a-time")

        assert await queue.reclaim_stale_translations() == 1


class TestTheWorkerHonoursIt:
    async def test_a_crash_leaves_the_work_to_be_reclaimed(self, monkeypatch):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)

        async def explode(message_id, provider):
            raise RuntimeError("provider blew up")

        monkeypatch.setattr(worker_module, "_handle", explode)
        monkeypatch.setattr(worker_module, "_ERROR_BACKOFF_SECONDS", 0.01)

        task = asyncio.create_task(worker_module.run_translation_worker(provider=object()))
        await asyncio.sleep(0.3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert await _processing() == [str(mid)]

    async def test_a_shutdown_hands_the_work_straight_back(self, monkeypatch):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        started = asyncio.Event()

        async def slow(message_id, provider):
            started.set()
            await asyncio.sleep(30)

        monkeypatch.setattr(worker_module, "_handle", slow)

        task = asyncio.create_task(worker_module.run_translation_worker(provider=object()))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert await _queued() == [str(mid)]
        assert await _processing() == []

    async def test_a_finished_message_is_not_left_behind(self, monkeypatch):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)

        async def fine(message_id, provider):
            return None

        monkeypatch.setattr(worker_module, "_handle", fine)

        task = asyncio.create_task(worker_module.run_translation_worker(provider=object()))
        await asyncio.sleep(0.3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert await _processing() == []
        assert await _queued() == []


class TestAClaimIsHeldWhileTheWorkRuns:
    async def test_a_beat_keeps_slow_work_out_of_the_reclaim(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)

        async with queue.translating(mid):
            await _age(mid, queue.STALE_AFTER_SECONDS + 1)
            assert await queue.reclaim_stale_translations() == 1, "no beat yet: this is the bug"

            await queue.TRANSLATIONS.touch(mid)
            assert await queue.reclaim_stale_translations() == 0

    async def test_the_beat_stops_when_the_work_does(self):
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        await queue.claim_translation(timeout=1)

        async with queue.translating(mid):
            pass

        await _age(mid, queue.STALE_AFTER_SECONDS + 1)
        assert await queue.reclaim_stale_translations() == 1, "the heartbeat outlived the work"

    async def test_a_worker_slower_than_the_window_keeps_its_message(self, monkeypatch):
        monkeypatch.setattr(queue.TRANSLATIONS, "stale_after_seconds", 0.3)
        mid = uuid.uuid4()
        await queue.enqueue_translation(mid)
        working = asyncio.Event()

        async def slow(message_id, provider):
            working.set()
            await asyncio.sleep(1.2)

        monkeypatch.setattr(worker_module, "_handle", slow)

        task = asyncio.create_task(worker_module.run_translation_worker(provider=object()))
        await asyncio.wait_for(working.wait(), 2)
        await asyncio.sleep(0.9)
        reclaimed = await queue.reclaim_stale_translations()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert reclaimed == 0, "a live worker's message was handed to a second one"

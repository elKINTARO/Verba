import asyncio

import pytest

from app.core.redis import (
    BLOCKING_POP_TIMEOUT_SECONDS,
    queue_redis_client,
    redis_client,
)
from app.services import queue as queue_module
from app.services.translation import worker as worker_module


def _socket_timeout(client) -> float | None:
    return client.connection_pool.connection_kwargs.get("socket_timeout")


def test_the_queue_waits_longer_than_the_pop_it_is_waiting_on():
    assert _socket_timeout(queue_redis_client) > BLOCKING_POP_TIMEOUT_SECONDS


def test_the_request_path_client_still_fails_fast():
    assert _socket_timeout(redis_client) is None


def test_they_are_genuinely_separate_clients():
    assert queue_redis_client is not redis_client
    assert queue_redis_client.connection_pool is not redis_client.connection_pool


async def test_the_claim_blocks_on_the_queue_client_not_the_shared_one(monkeypatch):
    used: list[str] = []

    class _Fake:
        def __init__(self, name: str):
            self.name = name

        async def blmove(self, source, destination, timeout, src, dest):
            used.append(self.name)
            raise asyncio.CancelledError

    monkeypatch.setattr(queue_module, "queue_redis_client", _Fake("queue"))
    monkeypatch.setattr(queue_module, "redis_client", _Fake("shared"))

    with pytest.raises((asyncio.CancelledError, asyncio.TimeoutError)):
        await asyncio.wait_for(worker_module.run_translation_worker(provider=object()), 2)

    assert used == ["queue"]


async def test_the_worker_asks_for_the_shared_block_timeout(monkeypatch):
    seen: list[float] = []

    class _Fake:
        async def blmove(self, source, destination, timeout, src, dest):
            seen.append(timeout)
            raise asyncio.CancelledError

    monkeypatch.setattr(worker_module, "BLOCKING_POP_TIMEOUT_SECONDS", 7)
    monkeypatch.setattr(queue_module, "queue_redis_client", _Fake())
    with pytest.raises((asyncio.CancelledError, asyncio.TimeoutError)):
        await asyncio.wait_for(worker_module.run_translation_worker(provider=object()), 2)

    assert seen == [7]


async def test_an_idle_claim_returns_empty_handed_instead_of_raising():
    await queue_redis_client.delete(queue_module.TRANSLATION_QUEUE)

    assert await queue_module.claim_translation(timeout=1) is None

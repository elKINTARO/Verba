import asyncio
import time
import uuid

from sqlalchemy import func, select

from app.core.redis import redis_client
from app.models import Chat, ChatMember, Message, MessageTranslation, User
from app.services.queue import (
    TRANSLATION_QUEUE,
    enqueue_translation,
    pending_translation_ids,
)
from app.services.translation import service as translation_service
from app.services.translation.base import TranslationResult
from app.services.translation.worker import push, run_translation_worker

BURST = 100
FAKE_LATENCY = 0.02
BUDGET_SECONDS = 8


class _SleepyProvider:
    def __init__(self, latency: float = FAKE_LATENCY) -> None:
        self.latency = latency
        self.inflight = 0
        self.peak = 0
        self.done = 0

    async def translate(self, req) -> TranslationResult:
        self.inflight += 1
        self.peak = max(self.peak, self.inflight)
        try:
            await asyncio.sleep(self.latency)
            return TranslationResult(
                text=f"[{req.target_lang}] {req.text}",
                provider="fake",
                model="m",
                input_tokens=1,
                output_tokens=1,
            )
        finally:
            self.inflight -= 1
            self.done += 1


async def _seed_burst(session, n: int) -> list[uuid.UUID]:
    tag = uuid.uuid4().hex[:8]
    a = User(display_name=f"A-{tag}", reading_language="uk")
    b = User(display_name=f"B-{tag}", reading_language="fr")
    session.add_all([a, b])
    await session.flush()
    chat = Chat(type="direct", direct_key=":".join(sorted([str(a.id), str(b.id)])))
    session.add(chat)
    await session.flush()
    session.add_all(
        [ChatMember(chat_id=chat.id, user_id=a.id), ChatMember(chat_id=chat.id, user_id=b.id)]
    )
    msgs = [
        Message(
            chat_id=chat.id,
            sender_id=a.id,
            source_lang="uk",
            original_text=f"burst message {i} {uuid.uuid4().hex}",
        )
        for i in range(n)
    ]
    session.add_all(msgs)
    await session.flush()
    await session.commit()
    return [m.id for m in msgs]


async def _drain(pool_size: int, ids: list[uuid.UUID], provider: _SleepyProvider) -> float:
    await redis_client.delete(TRANSLATION_QUEUE)  # point-wise: only our own queue
    for mid in ids:
        await enqueue_translation(mid)

    workers = [asyncio.create_task(run_translation_worker(provider)) for _ in range(pool_size)]
    start = time.monotonic()
    try:
        while await pending_translation_ids(ids):
            if time.monotonic() - start > 30:
                raise AssertionError(f"drain stalled at {provider.done}/{len(ids)}")
            await asyncio.sleep(0.01)
    finally:
        for w in workers:
            w.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
    return time.monotonic() - start


async def test_a_worker_pool_drains_a_100_message_burst_within_budget(session, monkeypatch):
    async def _always_target(text, req):
        return True

    monkeypatch.setattr(translation_service, "_is_target_language", _always_target)
    monkeypatch.setattr(push, "notify_offline_later", lambda *a, **k: None)

    ids = await _seed_burst(session, BURST)
    provider = _SleepyProvider()
    pool = 8

    elapsed = await _drain(pool, ids, provider)

    assert provider.peak > 1, "no concurrency — the workers ran serially"
    assert provider.peak <= pool
    assert elapsed < BUDGET_SECONDS, f"{BURST} messages took {elapsed:.1f}s"
    assert provider.done == BURST
    persisted = await session.scalar(
        select(func.count()).select_from(MessageTranslation).where(
            MessageTranslation.message_id.in_(ids)
        )
    )
    assert persisted == BURST


async def test_a_single_worker_serializes_and_would_slip_the_budget(session, monkeypatch):
    async def _always_target(text, req):
        return True

    monkeypatch.setattr(translation_service, "_is_target_language", _always_target)
    monkeypatch.setattr(push, "notify_offline_later", lambda *a, **k: None)

    ids = await _seed_burst(session, BURST)
    provider = _SleepyProvider()

    elapsed = await _drain(1, ids, provider)

    assert provider.peak == 1
    assert elapsed >= BURST * FAKE_LATENCY * 0.7

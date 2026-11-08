import asyncio
import time
import uuid

import pytest

from app.core.tasks import supervise
from app.services import presence as presence_module
from app.services.presence import PresenceHub
from conftest import settle


class _GoodSocket:
    def __init__(self):
        self.frames = []

    async def send_json(self, frame):
        self.frames.append(frame)

    async def close(self, code: int = 1000):
        pass


class _WedgedSocket:

    def __init__(self):
        self.closed = False

    async def send_json(self, frame):
        await asyncio.sleep(3600)

    async def close(self, code: int = 1000):
        self.closed = True


async def test_one_wedged_socket_does_not_stall_delivery_to_others(monkeypatch):
    monkeypatch.setattr(presence_module, "_SEND_TIMEOUT_SECONDS", 0.2)
    hub = PresenceHub()
    stuck_user, ok_user = uuid.uuid4(), uuid.uuid4()
    wedged, good = _WedgedSocket(), _GoodSocket()
    hub._conns[stuck_user].add(wedged)
    hub._conns[ok_user].add(good)

    started = time.monotonic()
    await hub._deliver_local([stuck_user, ok_user], {"type": "message.new", "payload": {}})
    await hub._outboxes[good][0].join()
    elapsed = time.monotonic() - started

    assert elapsed < 0.1, f"delivery waited {elapsed:.1f}s on a wedged peer"
    assert good.frames == [{"type": "message.new", "payload": {}}]
    await settle(hub)
    assert stuck_user not in hub._conns
    await asyncio.sleep(0)
    assert wedged.closed, "a wedged socket should be closed so the client reconnects"


async def test_delivery_survives_a_socket_that_raises():
    hub = PresenceHub()
    bad_user, ok_user = uuid.uuid4(), uuid.uuid4()

    class _Broken:
        async def send_json(self, frame):
            raise RuntimeError("connection reset")

        async def close(self, code: int = 1000):
            pass

    hub._conns[bad_user].add(_Broken())
    good = _GoodSocket()
    hub._conns[ok_user].add(good)

    await hub._deliver_local([bad_user, ok_user], {"type": "x", "payload": {}})
    await settle(hub)

    assert good.frames
    assert bad_user not in hub._conns


async def test_supervise_restarts_a_task_that_crashes():
    runs = []

    async def flaky():
        runs.append("run")
        if len(runs) < 3:
            raise RuntimeError("redis went away")
        await asyncio.sleep(3600)

    task = asyncio.create_task(supervise("flaky", flaky, restart_delay=0.01))
    await asyncio.sleep(0.25)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(runs) >= 3, f"supervisor stopped restarting after {len(runs)} attempts"


async def test_supervise_restarts_a_task_that_returns_quietly():
    runs = []

    async def quietly_exits():
        runs.append("run")
        return

    task = asyncio.create_task(supervise("quiet", quietly_exits, restart_delay=0.01))
    await asyncio.sleep(0.15)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(runs) > 1, "a task that returns must be restarted, not left dead"


async def test_supervise_lets_cancellation_through():
    async def forever():
        await asyncio.sleep(3600)

    task = asyncio.create_task(supervise("forever", forever, restart_delay=0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_worker_backs_off_when_the_queue_read_fails(monkeypatch):
    from app.services.translation import worker as worker_module

    calls = {"n": 0}

    async def failing_read(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("redis down")
        raise asyncio.CancelledError

    slept: list[float] = []

    async def fake_sleep(delay):
        slept.append(delay)

    from app.services import queue as queue_module

    monkeypatch.setattr(queue_module.queue_redis_client, "blmove", failing_read)
    monkeypatch.setattr(worker_module.asyncio, "sleep", fake_sleep)

    with pytest.raises(asyncio.CancelledError):
        await worker_module.run_translation_worker(provider=object())

    assert slept == [worker_module._ERROR_BACKOFF_SECONDS], "no backoff — the loop would spin"


async def test_worker_does_not_back_off_on_an_idle_read_timeout(monkeypatch):
    from redis.exceptions import TimeoutError as RedisTimeoutError

    from app.services.translation import worker as worker_module

    calls = {"n": 0}

    async def timing_out_read(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RedisTimeoutError("Timeout reading from redis:6379")
        raise asyncio.CancelledError

    slept: list[float] = []

    async def fake_sleep(delay):
        slept.append(delay)

    from app.services import queue as queue_module

    monkeypatch.setattr(queue_module.queue_redis_client, "blmove", timing_out_read)
    monkeypatch.setattr(worker_module.asyncio, "sleep", fake_sleep)

    with pytest.raises(asyncio.CancelledError):
        await worker_module.run_translation_worker(provider=object())

    assert slept == [], "an idle BLPOP timeout must not trigger the error backoff"
    assert calls["n"] == 2, "it must loop again immediately, not stall"


class _SlowSocket(_GoodSocket):
    def __init__(self, seconds_per_frame: float):
        super().__init__()
        self.seconds_per_frame = seconds_per_frame
        self.closed_with = None

    async def send_json(self, frame):
        await asyncio.sleep(self.seconds_per_frame)
        self.frames.append(frame)

    async def close(self, code: int = 1000):
        self.closed_with = code


class _Frames:
    def __init__(self, messages):
        self.messages = messages

    async def listen(self):
        for message in self.messages:
            yield message

    async def aclose(self):
        pass


def _published(user_ids, frame):
    import json

    return {"type": "message", "data": json.dumps({"user_ids": [str(u) for u in user_ids], "frame": frame})}


async def test_a_slow_reader_does_not_hold_back_anyone_elses_frames(monkeypatch):
    hub = PresenceHub()
    monkeypatch.setattr(presence_module, "hub", hub)
    slow_user, other_user = uuid.uuid4(), uuid.uuid4()
    slow, other = _SlowSocket(seconds_per_frame=1.0), _GoodSocket()
    hub._conns[slow_user].add(slow)
    hub._conns[other_user].add(other)
    frames = [_published([slow_user], {"type": "typing", "n": n}) for n in range(3)]
    frames.append(_published([other_user], {"type": "message.new"}))

    started = time.monotonic()
    await presence_module.consume_fanout(_Frames(frames))
    await hub._outboxes[other][0].join()
    elapsed = time.monotonic() - started

    assert other.frames == [{"type": "message.new"}]
    assert elapsed < 0.1, f"a stranger's message waited {elapsed:.2f}s behind a slow reader"
    hub._close_outbox(slow)


async def test_a_socket_gets_its_frames_in_the_order_they_were_sent():
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _SlowSocket(seconds_per_frame=0.01)
    hub._conns[user].add(ws)

    for n in range(5):
        await hub._deliver_local([user], {"type": "x", "n": n})
    await settle(hub)

    assert [frame["n"] for frame in ws.frames] == [0, 1, 2, 3, 4]
    hub._close_outbox(ws)


async def test_a_reader_that_falls_too_far_behind_is_disconnected(monkeypatch):
    monkeypatch.setattr(presence_module, "_OUTBOX_LIMIT", 2)
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _SlowSocket(seconds_per_frame=1.0)
    hub._conns[user].add(ws)

    for n in range(4):
        await hub._deliver_local([user], {"type": "x", "n": n})
    await asyncio.sleep(0)

    assert user not in hub._conns
    assert ws not in hub._outboxes
    assert ws.closed_with == 1000


async def test_a_writer_does_not_outlive_its_socket():
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _GoodSocket()
    await hub.connect(user, ws)
    await hub._deliver_local([user], {"type": "x"})
    writer = hub._outboxes[ws][1]

    await hub.disconnect(user, ws)
    await asyncio.sleep(0)

    assert ws not in hub._outboxes
    assert writer.cancelled()


async def test_a_revoked_session_is_cut_off_at_once_however_slowly_it_reads():
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _SlowSocket(seconds_per_frame=1.0)
    hub._conns[user].add(ws)
    for n in range(3):
        await hub._deliver_local([user], {"type": "message.new", "n": n})

    await hub._deliver_local([user], {"type": presence_module.REVOKED_FRAME, "payload": {}})

    assert user not in hub._conns
    assert ws not in hub._outboxes
    await asyncio.sleep(1.1)
    assert ws.frames == [{"type": "session.revoked", "payload": {}}]
    assert ws.closed_with == 4401

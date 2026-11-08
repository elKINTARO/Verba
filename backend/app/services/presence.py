import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections import defaultdict

import sentry_sdk

from app.core.redis import redis_client

logger = logging.getLogger(__name__)

_CONNS_PREFIX = "presence:conns:"
_TTL_SECONDS = 45
_HEARTBEAT_SECONDS = 15
_SEND_TIMEOUT_SECONDS = 5
_OUTBOX_LIMIT = 256
"""How many frames one socket may have waiting before it counts as not keeping up.

Every socket reads its frames off a queue of its own, written by a task of its own,
so the fanout never waits on anybody. It used to: the one consumer per instance sent
each frame to every recipient and waited for all of them before reading the next, so
a phone on a train taking a second per frame delayed every frame for every person on
the instance by a second — and the five-second timeout never fired, because a second
is not five. Measured: three frames for one slow reader held a stranger's message
back three seconds.

A full queue ends the socket rather than dropping frames from it. A client that has
missed frames believes a state that is no longer true, while a client that was
disconnected reconnects and loads what it missed — that path already exists.

256 is far past any live reader: a person in twenty busy groups gets a few frames a
second, and the writer clears them as fast as the network does.
"""
FANOUT_CHANNEL = "ws:fanout"

MAX_CONNECTIONS_PER_USER = 10
"""How many sockets one account may hold at once, counting every instance.

The rate limits next door count frames, and a socket that never sends one is not
free: each carries a task that revalidates the session every minute, a place in the
presence sweep — which queries the database once per connection it finds — and a
member of its own in Redis. Nothing refused the thousandth, so a client stuck in a
reconnect loop was the cheapest way to exhaust the connection pool, and an ordinary
account was all it took.

Ten, because a person has a phone, a laptop and a habit of leaving tabs open, while
nothing legitimate needs an eleventh. A socket frees its slot the moment it closes,
so this does not punish reconnecting — only opening faster than closing.
"""


class TooManyConnections(Exception):
    """This account is already holding as many sockets as it may.

    An exception rather than a third return value, because the caller does something
    else entirely with it — closes the socket — and a bool that sometimes means
    "refused" is the kind of thing a later reader gets wrong.
    """


REVOKED_FRAME = "session.revoked"
"""The frame that ends a session, and the one frame this hub acts on as well as delivers.

Delivering it used to be all: the socket stayed open, and whoever held it kept
receiving the company's messages and could keep sending until the watcher in
`ws/routes.py` next asked the database — up to a minute later. The revocation was
already real by then, and the frame said so; nothing made the socket agree.

So the socket is closed right after the frame goes out, on whichever instance holds
it — and the frame does not wait in the socket's outbox behind frames it has not read
yet. It jumps the queue, and the queue is thrown away: otherwise a revoked client that
simply reads slowly keeps its socket, and with it the ability to send, for as long as
it takes to drain. A client that ignores the frame is disconnected anyway, and 4401 is the same code
the watcher uses, so reconnecting with the dead token is refused the ordinary way.

ponytail: this still depends on the fanout reaching the instance. If the publish is
lost the watcher remains the backstop, and its minute is the ceiling.
"""


_closing: set[asyncio.Task] = set()


async def _close(ws, code: int, last_frame: dict | None) -> None:
    if last_frame is not None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(ws.send_json(last_frame), timeout=_SEND_TIMEOUT_SECONDS)
    with contextlib.suppress(Exception):
        await ws.close(code=code)


def _conns_key(user_id) -> str:
    return f"{_CONNS_PREFIX}{user_id}"


def _now() -> float:
    """Module-level so tests can advance the clock instead of sleeping 45 s."""
    return time.time()


class PresenceHub:
    def __init__(self) -> None:
        self._conns: dict[uuid.UUID, set] = defaultdict(set)
        self._conn_ids: dict = {}
        self._outboxes: dict = {}

    async def connect(self, user_id: uuid.UUID, ws) -> bool:
        """Register the socket. True when this took the user offline→online
        globally — the caller broadcasts presence only on that transition.

        Raises `TooManyConnections` when the account is at its ceiling. The count is
        the one Redis already keeps for presence, taken after the stale members have
        been pruned in the same transaction — so the ceiling costs no extra round
        trip and sees the sockets held by every other instance too.

        The socket is registered locally only once it is allowed. A refused one is
        taken back out of Redis rather than left to age out, or a reconnect loop
        would hold its own slots for the full TTL and lock the account out of the
        app for forty-five seconds at a time.
        """
        conn_id = uuid.uuid4().hex
        key, now = _conns_key(user_id), _now()
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(key, "-inf", now - _TTL_SECONDS)
            pipe.zcard(key)
            pipe.zadd(key, {conn_id: now})
            pipe.expire(key, _TTL_SECONDS)
            _, live_before, _, _ = await pipe.execute()
        if live_before >= MAX_CONNECTIONS_PER_USER:
            await redis_client.zrem(key, conn_id)
            raise TooManyConnections
        self._conns[user_id].add(ws)
        self._conn_ids[ws] = conn_id
        return live_before == 0

    async def disconnect(self, user_id: uuid.UUID, ws) -> bool:
        """Unregister the socket. True when the user went online→offline
        globally — i.e. no live connection remains on ANY instance."""
        conns = self._conns.get(user_id)
        if conns is not None:
            conns.discard(ws)
            if not conns:
                del self._conns[user_id]
        self._close_outbox(ws)
        conn_id = self._conn_ids.pop(ws, None)
        if conn_id is None:
            return False
        key, now = _conns_key(user_id), _now()
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.zrem(key, conn_id)
            pipe.zremrangebyscore(key, "-inf", now - _TTL_SECONDS)
            pipe.zcard(key)
            results = await pipe.execute()
        return results[2] == 0

    async def send_to_users(self, user_ids, frame: dict) -> None:
        await redis_client.publish(
            FANOUT_CHANNEL,
            json.dumps({"user_ids": [str(u) for u in user_ids], "frame": frame}),
        )

    def _drop(
        self, user_id: uuid.UUID, ws, code: int = 1000, last_frame: dict | None = None
    ) -> None:
        """Forget a socket that can no longer take frames, and close it.

        Closing matters: otherwise the client keeps a socket it believes is live
        while we've stopped delivering to it. Closing makes it reconnect and
        resync through the normal path.
        """
        conns = self._conns.get(user_id)
        if conns is not None:
            conns.discard(ws)
            if not conns:
                del self._conns[user_id]
        self._close_outbox(ws)
        task = asyncio.get_running_loop().create_task(_close(ws, code, last_frame))
        _closing.add(task)
        task.add_done_callback(_closing.discard)

    def _close_outbox(self, ws) -> None:
        outbox = self._outboxes.pop(ws, None)
        if outbox is not None and outbox[1] is not asyncio.current_task():
            outbox[1].cancel()

    def _outbox_for(self, user_id: uuid.UUID, ws) -> asyncio.Queue:
        outbox = self._outboxes.get(ws)
        if outbox is None:
            queue: asyncio.Queue = asyncio.Queue(maxsize=_OUTBOX_LIMIT)
            outbox = (queue, asyncio.get_running_loop().create_task(self._write(user_id, ws, queue)))
            self._outboxes[ws] = outbox
        return outbox[0]

    async def _write(self, user_id: uuid.UUID, ws, queue: asyncio.Queue) -> None:
        """One socket's frames, in order, at whatever pace that socket can take them."""
        while True:
            frame = await queue.get()
            try:
                await asyncio.wait_for(ws.send_json(frame), timeout=_SEND_TIMEOUT_SECONDS)
            except Exception:
                self._drop(user_id, ws)
                return
            finally:
                queue.task_done()

    async def _deliver_local(self, user_ids, frame: dict) -> None:
        revoked = frame.get("type") == REVOKED_FRAME
        for uid in user_ids:
            key = uid if isinstance(uid, uuid.UUID) else uuid.UUID(str(uid))
            for ws in list(self._conns.get(key, ())):
                if revoked:
                    self._drop(key, ws, code=4401, last_frame=frame)
                    continue
                try:
                    self._outbox_for(key, ws).put_nowait(frame)
                except asyncio.QueueFull:
                    self._drop(key, ws)

    def local_connections(self) -> list[tuple[uuid.UUID, object]]:
        """A snapshot of every (user_id, ws) held on THIS instance. Used to re-push
        presence periodically: a crashed instance broadcasts no offline transition,
        so its users' ZSET members only age out on TTL and a still-connected partner
        keeps showing them online until it reconnects. Re-sending the snapshot heals
        that from Redis ground-truth."""
        return [(uid, ws) for uid, conns in self._conns.items() for ws in list(conns)]

    async def online_among(self, user_ids) -> set[str]:
        ids = [str(u) for u in user_ids]
        if not ids:
            return set()
        cutoff = _now() - _TTL_SECONDS
        async with redis_client.pipeline(transaction=False) as pipe:
            for i in ids:
                pipe.zcount(_conns_key(i), cutoff, "+inf")
            counts = await pipe.execute()
        return {i for i, count in zip(ids, counts) if count > 0}

    async def refresh_ttls(self) -> None:
        """Heartbeat: re-score every local connection and push the key expiry out.
        A connection whose instance dies stops being refreshed, ages past the
        cutoff within the TTL, and is ignored — no sweeper task needed."""
        now = _now()
        for user_id, conns in list(self._conns.items()):
            members = {self._conn_ids[ws]: now for ws in list(conns) if ws in self._conn_ids}
            if not members:
                continue
            key = _conns_key(user_id)
            async with redis_client.pipeline(transaction=True) as pipe:
                pipe.zadd(key, members)
                pipe.expire(key, _TTL_SECONDS)
                await pipe.execute()


hub = PresenceHub()


async def presence_heartbeat() -> None:
    while True:
        await asyncio.sleep(_HEARTBEAT_SECONDS)
        try:
            await hub.refresh_ttls()
        except Exception:
            logger.exception("presence heartbeat refresh failed")
            sentry_sdk.capture_exception()


async def make_fanout_subscriber():
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(FANOUT_CHANNEL)
    return pubsub


async def consume_fanout(pubsub) -> None:
    try:
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue
            try:
                data = json.loads(message["data"])
                await hub._deliver_local(data["user_ids"], data["frame"])
            except Exception:
                logger.exception("fanout delivery failed for a frame; dropping it")
                sentry_sdk.capture_exception()
    finally:
        await pubsub.aclose()


async def run_fanout() -> None:
    """Subscribe and consume. Errors from `listen()` itself escape on purpose so
    the supervisor restarts it — with a brand-new subscriber, since `consume_fanout`
    closes the old one on the way out."""
    pubsub = await make_fanout_subscriber()
    await consume_fanout(pubsub)

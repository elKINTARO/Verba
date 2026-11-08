import asyncio
import contextlib
import json
import uuid

from app.services import presence
from app.services.presence import PresenceHub
from conftest import settle


class _FakeWS:
    def __init__(self):
        self.sent: list[dict] = []

    async def send_json(self, frame):
        self.sent.append(frame)


class _FakePubSub:
    def __init__(self, messages):
        self._messages = messages
        self.closed = False

    async def listen(self):
        for m in self._messages:
            yield m

    async def aclose(self):
        self.closed = True


async def test_presence_transitions_and_delivery():
    hub = PresenceHub()
    u1, u2 = uuid.uuid4(), uuid.uuid4()
    ws1a, ws1b, ws2 = _FakeWS(), _FakeWS(), _FakeWS()

    assert await hub.connect(u1, ws1a) is True
    assert await hub.connect(u1, ws1b) is False
    assert await hub.connect(u2, ws2) is True

    await hub._deliver_local([str(u1), str(u2)], {"type": "x"})
    await settle(hub)
    assert len(ws1a.sent) == 1 and len(ws1b.sent) == 1 and len(ws2.sent) == 1

    assert await hub.online_among([u1, u2]) == {str(u1), str(u2)}

    assert await hub.disconnect(u1, ws1a) is False
    assert await hub.disconnect(u1, ws1b) is True
    assert await hub.online_among([u1, u2]) == {str(u2)}
    await hub.disconnect(u2, ws2)


async def test_two_instances_one_user_no_bogus_offline():
    hub_a, hub_b = PresenceHub(), PresenceHub()
    user = uuid.uuid4()
    phone, web = _FakeWS(), _FakeWS()

    assert await hub_a.connect(user, phone) is True
    assert await hub_b.connect(user, web) is False

    assert await hub_a.disconnect(user, phone) is False
    assert await hub_b.online_among([user]) == {str(user)}

    assert await hub_b.disconnect(user, web) is True
    assert await hub_a.online_among([user]) == set()


async def test_crashed_instance_members_age_out_and_do_not_block_transitions(monkeypatch):
    hub = PresenceHub()
    user = uuid.uuid4()
    dead_ws = _FakeWS()
    t0 = presence._now()
    await hub.connect(user, dead_ws)

    monkeypatch.setattr(presence, "_now", lambda: t0 + 60)
    assert await hub.online_among([user]) == set()

    hub2 = PresenceHub()
    ws = _FakeWS()
    assert await hub2.connect(user, ws) is True
    assert await hub2.online_among([user]) == {str(user)}
    assert await hub2.disconnect(user, ws) is True


async def test_heartbeat_keeps_a_live_connection_online_past_the_ttl(monkeypatch):
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _FakeWS()
    t0 = presence._now()
    await hub.connect(user, ws)

    monkeypatch.setattr(presence, "_now", lambda: t0 + 60)
    assert await hub.online_among([user]) == set()

    await hub.refresh_ttls()
    assert await hub.online_among([user]) == {str(user)}
    await hub.disconnect(user, ws)


async def test_heartbeat_leaves_disconnected_users_offline():
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _FakeWS()
    await hub.connect(user, ws)
    await hub.disconnect(user, ws)

    await hub.refresh_ttls()
    assert await hub.online_among([user]) == set()


async def test_fanout_reports_a_bad_frame_and_keeps_delivering(monkeypatch):
    delivered = []

    async def fake_deliver(user_ids, frame):
        delivered.append((user_ids, frame))

    captured = []
    monkeypatch.setattr(presence.hub, "_deliver_local", fake_deliver)
    monkeypatch.setattr(presence.sentry_sdk, "capture_exception", lambda *a: captured.append(1))

    bad = {"type": "message", "data": "{not json"}
    good = {"type": "message", "data": json.dumps({"user_ids": ["u"], "frame": {"type": "x"}})}
    pubsub = _FakePubSub([bad, good])

    await presence.consume_fanout(pubsub)

    assert delivered == [(["u"], {"type": "x"})]
    assert len(captured) == 1
    assert pubsub.closed


async def test_periodic_snapshot_heals_a_crashed_users_stale_online(monkeypatch):
    from app.api.ws import routes as ws_routes
    from app.core.redis import redis_client
    from app.services.presence import _conns_key, hub

    a, b = uuid.uuid4(), uuid.uuid4()
    ws_a, ws_b = _FakeWS(), _FakeWS()
    await hub.connect(a, ws_a)
    await hub.connect(b, ws_b)

    async def partners(session, uid):
        return [b] if uid == a else [a]

    monkeypatch.setattr(ws_routes.chat_service, "chat_partner_ids", partners)
    try:
        await ws_routes._refresh_snapshots_once()
        assert ws_b.sent[-1] == {"type": "presence.snapshot", "payload": {"online": [str(a)]}}

        await redis_client.delete(_conns_key(a))
        ws_b.sent.clear()

        await ws_routes._refresh_snapshots_once()
        assert ws_b.sent[-1] == {"type": "presence.snapshot", "payload": {"online": []}}
    finally:
        await hub.disconnect(a, ws_a)
        await hub.disconnect(b, ws_b)


async def test_heartbeat_reports_a_refresh_failure_instead_of_swallowing_it(monkeypatch):
    monkeypatch.setattr(presence, "_HEARTBEAT_SECONDS", 0.01)

    async def boom():
        raise RuntimeError("redis blip")

    seen = asyncio.Event()
    monkeypatch.setattr(presence.hub, "refresh_ttls", boom)
    monkeypatch.setattr(presence.sentry_sdk, "capture_exception", lambda *a: seen.set())

    task = asyncio.create_task(presence.presence_heartbeat())
    try:
        await asyncio.wait_for(seen.wait(), timeout=2)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    assert seen.is_set()


async def test_an_account_may_not_hold_more_than_its_share_of_sockets():
    import pytest

    from app.core.redis import redis_client
    from app.services.presence import MAX_CONNECTIONS_PER_USER, TooManyConnections, _conns_key

    hub = PresenceHub()
    user = uuid.uuid4()
    held = [_FakeWS() for _ in range(MAX_CONNECTIONS_PER_USER)]
    try:
        for ws in held:
            await hub.connect(user, ws)

        with pytest.raises(TooManyConnections):
            await hub.connect(user, _FakeWS())

        assert await redis_client.zcard(_conns_key(user)) == MAX_CONNECTIONS_PER_USER

        await hub.disconnect(user, held[0])
        spare = _FakeWS()
        await hub.connect(user, spare)
        held = held[1:] + [spare]
    finally:
        for ws in held:
            await hub.disconnect(user, ws)
        await redis_client.delete(_conns_key(user))


async def test_a_refused_socket_is_not_delivered_to():
    import pytest

    from app.core.redis import redis_client
    from app.services.presence import MAX_CONNECTIONS_PER_USER, TooManyConnections, _conns_key

    hub = PresenceHub()
    user = uuid.uuid4()
    held = [_FakeWS() for _ in range(MAX_CONNECTIONS_PER_USER)]
    refused = _FakeWS()
    try:
        for ws in held:
            await hub.connect(user, ws)
        with pytest.raises(TooManyConnections):
            await hub.connect(user, refused)

        await hub._deliver_local([str(user)], {"type": "x"})
        await settle(hub)

        assert refused.sent == []
        assert all(ws.sent == [{"type": "x"}] for ws in held)
    finally:
        for ws in held:
            await hub.disconnect(user, ws)
        await redis_client.delete(_conns_key(user))


class _ClosableWS(_FakeWS):
    def __init__(self):
        super().__init__()
        self.closed_with: int | None = None

    async def close(self, code: int = 1000):
        self.closed_with = code


async def test_a_revoked_session_is_closed_right_after_it_is_told():
    hub = PresenceHub()
    user = uuid.uuid4()
    phone, web = _ClosableWS(), _ClosableWS()
    await hub.connect(user, phone)
    await hub.connect(user, web)

    await hub._deliver_local([str(user)], {"type": presence.REVOKED_FRAME, "payload": {}})
    await settle(hub)
    await asyncio.sleep(0)

    assert phone.sent == web.sent == [{"type": "session.revoked", "payload": {}}]
    assert phone.closed_with == web.closed_with == 4401
    assert hub.local_connections() == []
    await hub.disconnect(user, phone)
    await hub.disconnect(user, web)


async def test_an_ordinary_frame_leaves_the_socket_open():
    hub = PresenceHub()
    user = uuid.uuid4()
    ws = _ClosableWS()
    await hub.connect(user, ws)

    await hub._deliver_local([str(user)], {"type": "message.new", "payload": {}})
    await settle(hub)

    assert ws.closed_with is None
    assert hub.local_connections() == [(user, ws)]
    await hub.disconnect(user, ws)

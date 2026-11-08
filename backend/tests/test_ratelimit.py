import pytest

from app.api import deps
from app.core.errors import RateLimitError


class _FakePipeline:

    def __init__(self, redis):
        self._redis = redis
        self._queued = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def incr(self, key: str):
        self._queued.append(("incr", key, None))
        return self

    def expire(self, key: str, seconds: int, nx: bool = False):
        self._queued.append(("expire", key, (seconds, nx)))
        return self

    async def execute(self):
        results = []
        for op, key, args in self._queued:
            if op == "incr":
                self._redis.counts[key] = self._redis.counts.get(key, 0) + 1
                results.append(self._redis.counts[key])
            else:
                seconds, nx = args
                if nx and key in self._redis.ttls:
                    results.append(False)
                else:
                    self._redis.ttls[key] = seconds
                    results.append(True)
        self._queued.clear()
        return results


class _FakeRedis:
    def __init__(self):
        self.counts: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    def pipeline(self, transaction: bool = False):
        return _FakePipeline(self)


class _Req:
    client = type("C", (), {"host": "1.2.3.4"})()


async def test_code_requests_trip_after_the_limit(monkeypatch):
    monkeypatch.setattr(deps, "redis_client", _FakeRedis())
    for _ in range(deps.PHONE_REQUEST_MAX):
        await deps.rate_limit_phone_request(_Req())
    # ...the next one is blocked.
    with pytest.raises(RateLimitError):
        await deps.rate_limit_phone_request(_Req())


async def test_counter_always_gets_a_ttl(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(deps, "redis_client", fake)

    await deps.rate_limit_phone_verify(_Req())
    key = next(iter(fake.counts))
    assert fake.ttls[key] == deps.PHONE_VERIFY_WINDOW_SECONDS

    fake.ttls[key] = 5
    await deps.rate_limit_phone_verify(_Req())
    assert fake.ttls[key] == 5


async def test_rate_limit_fails_closed_when_redis_is_down(monkeypatch):

    class _BrokenRedis:
        def pipeline(self, transaction: bool = False):
            raise ConnectionError("redis down")

    monkeypatch.setattr(deps, "redis_client", _BrokenRedis())

    with pytest.raises(RateLimitError):
        await deps.rate_limit_phone_verify(_Req())
    with pytest.raises(RateLimitError):
        await deps.rate_limit_phone_request(_Req())
    with pytest.raises(RateLimitError):
        await deps.rate_limit_translation_request("some-user-id")


async def test_broken_redis_does_not_leak_the_caller_into_logs(monkeypatch, caplog):
    class _BrokenRedis:
        def pipeline(self, transaction: bool = False):
            raise ConnectionError("redis down")

    monkeypatch.setattr(deps, "redis_client", _BrokenRedis())
    with caplog.at_level("ERROR"):
        with pytest.raises(RateLimitError):
            await deps.rate_limit_phone_verify(_Req())

    logged = caplog.text
    assert "phone_vfy" in logged
    assert "1.2.3.4" not in logged


async def test_search_is_rate_limited_per_user(monkeypatch):
    monkeypatch.setattr(deps, "redis_client", _FakeRedis())

    for _ in range(deps.SEARCH_MAX):
        await deps.rate_limit_search("user-a")
    with pytest.raises(RateLimitError):
        await deps.rate_limit_search("user-a")

    await deps.rate_limit_search("user-b")


async def test_the_chat_list_and_history_share_one_ceiling(monkeypatch):
    monkeypatch.setattr(deps, "redis_client", _FakeRedis())

    for _ in range(deps.HISTORY_MAX):
        await deps.rate_limit_history("reader")
    with pytest.raises(RateLimitError):
        await deps.rate_limit_history("reader")

    await deps.rate_limit_history("somebody-else")

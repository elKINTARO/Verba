import pytest
from pydantic import ValidationError

from app.api.deps import _client_ip
from app.core.config import Settings, settings


class _FakeRequest:
    def __init__(self, peer, headers=None):
        self.client = type("C", (), {"host": peer})() if peer else None
        self.headers = headers or {}


def test_the_header_is_ignored_from_an_untrusted_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.1"])
    req = _FakeRequest("203.0.113.9", {"x-forwarded-for": "1.2.3.4"})
    assert _client_ip(req) == "203.0.113.9", "a spoofed header must not mint a new bucket"


def test_the_header_is_used_from_a_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.1"])
    req = _FakeRequest("10.0.0.1", {"x-forwarded-for": "1.2.3.4"})
    assert _client_ip(req) == "1.2.3.4"


def test_the_leftmost_entry_wins(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.1"])
    req = _FakeRequest("10.0.0.1", {"x-forwarded-for": "1.2.3.4, 10.0.0.9"})
    assert _client_ip(req) == "1.2.3.4"


def test_two_users_behind_one_proxy_get_separate_buckets(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.1"])
    a = _client_ip(_FakeRequest("10.0.0.1", {"x-forwarded-for": "1.2.3.4"}))
    b = _client_ip(_FakeRequest("10.0.0.1", {"x-forwarded-for": "5.6.7.8"}))
    assert a != b


def test_no_proxy_configured_falls_back_to_the_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", [])
    assert _client_ip(_FakeRequest("203.0.113.9", {"x-forwarded-for": "1.2.3.4"})) == "203.0.113.9"


def test_an_empty_header_from_a_proxy_falls_back_to_the_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.1"])
    assert _client_ip(_FakeRequest("10.0.0.1", {"x-forwarded-for": "  "})) == "10.0.0.1"


def test_a_missing_client_does_not_crash(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", [])
    assert _client_ip(_FakeRequest(None)) == "unknown"


def test_a_cidr_block_covers_a_platform_proxy_whose_address_moves(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.0/8"])
    a = _client_ip(_FakeRequest("10.201.7.33", {"x-forwarded-for": "1.2.3.4"}))
    b = _client_ip(_FakeRequest("10.14.221.6", {"x-forwarded-for": "5.6.7.8"}))
    assert (a, b) == ("1.2.3.4", "5.6.7.8")


def test_a_peer_outside_the_block_is_still_untrusted(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.0/8"])
    req = _FakeRequest("203.0.113.9", {"x-forwarded-for": "1.2.3.4"})
    assert _client_ip(req) == "203.0.113.9"


def test_a_bare_ip_entry_still_works_as_before(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.1"])
    assert _client_ip(_FakeRequest("10.0.0.1", {"x-forwarded-for": "1.2.3.4"})) == "1.2.3.4"
    assert _client_ip(_FakeRequest("10.0.0.2", {"x-forwarded-for": "1.2.3.4"})) == "10.0.0.2"


def test_a_malformed_entry_is_skipped_rather_than_crashing(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["not-an-ip", "10.0.0.0/8"])
    assert _client_ip(_FakeRequest("10.1.2.3", {"x-forwarded-for": "1.2.3.4"})) == "1.2.3.4"
    assert _client_ip(_FakeRequest("203.0.113.9", {"x-forwarded-for": "1.2.3.4"})) == "203.0.113.9"


def test_an_unparseable_peer_is_never_trusted(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.0/8"])
    assert _client_ip(_FakeRequest("unknown", {"x-forwarded-for": "1.2.3.4"})) == "unknown"


@pytest.mark.parametrize("wildcard", ["*", "0.0.0.0/0", "::/0"])
def test_a_wildcard_proxy_list_is_refused(wildcard):
    with pytest.raises(ValidationError, match="never a wildcard"):
        Settings(
            database_url="postgresql+asyncpg://u:p@localhost/db",
            redis_url="redis://localhost:6379/0",
            trusted_proxies=f"10.0.0.1,{wildcard}",
        )


def test_the_list_is_parsed_from_a_comma_separated_env_value():
    s = Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost:6379/0",
        trusted_proxies="10.0.0.1, 10.0.0.2",
    )
    assert s.trusted_proxies == ["10.0.0.1", "10.0.0.2"]

from pathlib import Path

import pytest
import yaml

_COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load(_COMPOSE.read_text())


def _published_ports(service: dict) -> list[str]:
    return [str(p) for p in service.get("ports") or []]


@pytest.mark.parametrize("service", ["redis", "db"])
def test_datastores_are_not_published_to_the_network(compose, service):
    for mapping in _published_ports(compose["services"][service]):
        assert mapping.startswith("127.0.0.1:"), (
            f"{service} port {mapping!r} is reachable off-host; bind it to 127.0.0.1"
        )


def test_no_datastore_password_has_a_shipped_default(compose):
    raw = _COMPOSE.read_text()
    for var in ("POSTGRES_PASSWORD", "APP_DB_PASSWORD", "REDIS_PASSWORD"):
        assert f"${{{var}:-" not in raw, f"{var} has a fallback default; use ${{{var}:?...}}"
        assert f"${{{var}:?" in raw, f"{var} must be required via ${{{var}:?...}}"


def test_postgres_credentials_come_from_env(compose):
    db = compose["services"]["db"]
    assert "${POSTGRES_PASSWORD" in db["environment"]["POSTGRES_PASSWORD"], (
        "POSTGRES_PASSWORD is a literal in the compose file"
    )
    url = compose["services"]["backend"]["environment"]["DATABASE_URL"]
    assert "${POSTGRES_PASSWORD" in url, "DATABASE_URL embeds a literal password"


def test_redis_requires_a_password(compose):
    redis = compose["services"]["redis"]
    command = " ".join(redis.get("command") or [])
    assert "--requirepass" in command, "redis must start with --requirepass"
    assert "${REDIS_PASSWORD" in command, "the password must come from env, never a literal"


def test_the_backend_authenticates_to_redis(compose):
    url = compose["services"]["backend"]["environment"]["REDIS_URL"]
    assert "${REDIS_PASSWORD" in url, "backend REDIS_URL must carry the password from env"
    assert not url.startswith("redis://redis:"), "backend REDIS_URL has no credentials"


@pytest.mark.parametrize("service", ["db", "redis", "backend"])
def test_every_service_restarts_after_a_crash(compose, service):
    assert compose["services"][service].get("restart") == "unless-stopped"


@pytest.mark.parametrize("service", ["db", "redis", "backend"])
def test_every_service_has_a_memory_limit(compose, service):
    limits = (compose["services"][service].get("deploy") or {}).get("resources", {}).get(
        "limits", {}
    )
    assert limits.get("memory"), f"{service} can grow until it OOMs the host"


def test_redis_evicts_only_expiring_keys(compose):
    command = " ".join(compose["services"]["redis"]["command"])
    assert "--maxmemory-policy volatile-lru" in command, (
        "redis must evict only keys with a TTL, never the translation queue"
    )
    assert "--maxmemory " in command, "redis needs a ceiling to evict against"

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, missing_variables
from app.main import app, background_plan, runs_workers, serves_api

_PROVIDER = object()


def _names(role, provider=_PROVIDER) -> list[str]:
    return [name for name, _ in background_plan(role, provider)]


class TestWhoOwnsWhichLoop:
    def test_the_api_half_owns_the_socket_loops_and_no_translation(self):
        names = _names("api")

        assert "fanout" in names
        assert "presence_heartbeat" in names
        assert not [n for n in names if n.startswith("translation")]

    def test_the_worker_half_owns_translation_and_no_sockets(self):
        names = _names("worker")

        assert "translation_reaper" in names
        assert [n for n in names if n.startswith("translation_worker_")]
        assert "fanout" not in names
        assert "presence_heartbeat" not in names
        assert "presence_snapshots" not in names

    def test_all_still_runs_everything_in_one_process(self):
        names = _names("all")

        assert "fanout" in names
        assert "translation_reaper" in names

    def test_a_worker_with_no_provider_starts_no_translation(self):
        assert not [n for n in _names("worker", provider=None) if n.startswith("translation")]

    def test_push_receipts_are_read_by_the_worker_alone(self):
        assert "push_receipts" in _names("worker")
        assert "push_receipts" in _names("worker", provider=None)
        assert "push_receipts" in _names("all")
        assert "push_receipts" not in _names("api")

    def test_the_reaper_of_abandoned_uploads_belongs_to_the_worker(self):
        assert "attachment_reaper" in _names("worker")
        assert "attachment_reaper" in _names("all")
        assert "attachment_reaper" not in _names("api")

    def test_it_still_runs_where_translation_could_not_be_configured(self):
        assert "attachment_reaper" in _names("worker", provider=None)

    def test_no_reaper_where_attachments_are_switched_off(self, monkeypatch):
        from app.core.config import settings as live

        monkeypatch.setattr(live, "storage_provider", "")

        assert "attachment_reaper" not in _names("worker")

    def test_the_reaper_runs_wherever_the_workers_do(self):
        for role in ("all", "worker"):
            names = _names(role)
            assert ("translation_reaper" in names) == bool(
                [n for n in names if n.startswith("translation_worker_")]
            )


class TestWhatEachHalfExposes:
    def test_the_api_half_answers_its_routes(self):
        assert serves_api("api") and serves_api("all")

    def test_the_worker_half_exposes_only_health(self, monkeypatch):
        assert not serves_api("worker")
        assert runs_workers("worker")

        assert TestClient(app).get("/health").status_code == 200


class TestSecretsFollowTheRoleThatNeedsThem:
    BASE = dict(
        environment="production",
        jwt_secret="x" * 40,
        database_url="postgresql+asyncpg://u:a-long-enough-password@h/db",
        redis_url="redis://:a-long-enough-password@h:6379/0",
        cors_origins="https://verba.example",
        storage_provider="",
    )

    def test_an_api_needs_no_translation_key(self):
        Settings(**self.BASE, role="api", sms_provider="twilio",
                 twilio_account_sid="a", twilio_auth_token="b", twilio_from_number="c")

    def test_a_worker_needs_no_sms_gateway(self):
        Settings(**self.BASE, role="worker", translation_provider="claude",
                 anthropic_api_key="k")

    def test_a_worker_without_a_translation_key_is_refused(self):
        with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
            Settings(**self.BASE, role="worker", translation_provider="claude",
                     anthropic_api_key="")

    def test_an_api_without_a_real_sms_gateway_is_still_refused(self):
        with pytest.raises(ValidationError, match="SMS_PROVIDER"):
            Settings(**self.BASE, role="api", sms_provider="console")

    def test_a_single_process_deployment_still_needs_both(self):
        with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
            Settings(**self.BASE, role="all", sms_provider="twilio",
                     twilio_account_sid="a", twilio_auth_token="b", twilio_from_number="c",
                     translation_provider="claude", anthropic_api_key="")

    def test_the_signing_secret_is_demanded_of_both(self):
        for role in ("api", "worker"):
            with pytest.raises(ValidationError, match="JWT_SECRET"):
                Settings(**{**self.BASE, "jwt_secret": "short"}, role=role,
                         sms_provider="twilio", twilio_account_sid="a",
                         twilio_auth_token="b", twilio_from_number="c",
                         translation_provider="claude", anthropic_api_key="k")


class TestAMisconfiguredDeploymentSaysSoInOneLine:

    def _error(self, **overrides) -> ValidationError:
        with pytest.raises(ValidationError) as caught:
            Settings(**overrides)
        return caught.value

    def test_it_names_the_variables_that_are_absent(self, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("REDIS_URL", raising=False)

        exc = self._error(_env_file=None, _env_file_encoding=None)

        assert missing_variables(exc) == ["DATABASE_URL", "REDIS_URL"]

    def test_a_failure_that_is_not_absence_is_left_alone(self):
        exc = self._error(
            environment="production",
            jwt_secret="short",
            database_url="postgresql+asyncpg://u:a-long-enough-password@h/db",
            redis_url="redis://:a-long-enough-password@h:6379/0",
            cors_origins="https://verba.example",
            sms_provider="twilio",
            twilio_account_sid="a",
            twilio_auth_token="b",
            twilio_from_number="c",
            translation_provider="claude",
            anthropic_api_key="k",
        )

        assert missing_variables(exc) == []
        assert "JWT_SECRET" in str(exc)

    def test_a_variable_that_is_present_but_wrong_is_not_called_missing(self):
        exc = self._error(
            database_url="postgresql+asyncpg://u:p@h/db",
            redis_url="redis://h:6379/0",
            demo_verification_code="12",
        )

        assert missing_variables(exc) == []
        assert "DEMO_VERIFICATION_CODE" in str(exc)


def test_health_says_only_that_the_process_is_alive():
    from starlette.testclient import TestClient

    from app.main import app

    body = TestClient(app).get("/health").json()

    assert body == {"status": "ok"}

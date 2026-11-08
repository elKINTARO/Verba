import sentry_sdk

from app.core import observability


def _reset_sentry():
    sentry_sdk.init()


def test_init_sentry_noop_without_dsn(monkeypatch):
    monkeypatch.setattr(observability.settings, "sentry_dsn", "")
    observability.init_sentry()
    assert not sentry_sdk.get_client().is_active()


def test_init_sentry_applies_safe_options(monkeypatch):
    monkeypatch.setattr(
        observability.settings, "sentry_dsn", "https://public@example.ingest.sentry.io/1"
    )
    monkeypatch.setattr(observability.settings, "environment", "test")
    try:
        observability.init_sentry()
        client = sentry_sdk.get_client()
        assert client.is_active()
        assert client.options["send_default_pii"] is False
        assert client.options["max_request_body_size"] == "never"
        assert client.options["traces_sample_rate"] == 0.0
    finally:
        _reset_sentry()


class _Captured(sentry_sdk.transport.Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.sent: list[str] = []

    def capture_envelope(self, envelope):
        self.sent.append(envelope.serialize().decode("utf-8", "replace"))


PRIVATE_TEXT = "таємний " + "контракт"
PRIVATE_PHONE = "+380" + "501234567"
PRIVATE_CODE = "4815" + "16"


def _fail_translating(original_text, phone):
    code = PRIVATE_CODE
    raise RuntimeError(f"provider timed out after {len(code)} tries")


def test_sentry_event_carries_no_local_variables(monkeypatch):
    monkeypatch.setattr(
        observability.settings, "sentry_dsn", "https://public@example.ingest.sentry.io/1"
    )
    try:
        observability.init_sentry()
        client = sentry_sdk.get_client()
        captured = _Captured(client.options)
        client.transport = captured
        try:
            _fail_translating(PRIVATE_TEXT, PRIVATE_PHONE)
        except RuntimeError as exc:
            sentry_sdk.capture_exception(exc)
        sentry_sdk.flush()

        sent = "".join(captured.sent)
        assert "provider timed out" in sent
        for private in (PRIVATE_TEXT, PRIVATE_PHONE, PRIVATE_CODE):
            assert private not in sent
    finally:
        _reset_sentry()


async def test_database_errors_do_not_echo_query_parameters():
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from app.db.session import engine

    async with engine.connect() as conn:
        try:
            await conn.execute(
                text("SELECT 1 / 0 WHERE CAST(:phone AS text) IS NOT NULL"),
                {"phone": PRIVATE_PHONE},
            )
        except DBAPIError as exc:
            error = str(exc)
        else:
            raise AssertionError("division by zero did not fail")

    assert "division by zero" in error
    assert PRIVATE_PHONE not in error

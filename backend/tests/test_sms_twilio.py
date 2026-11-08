import logging

import httpx
import pytest

from app.services.sms.base import SmsDeliveryError
from app.services.sms.factory import create_sms_sender
from app.services.sms.providers.twilio import TwilioSmsSender

PHONE = "+380671234567"
CODE_MESSAGE = "Verba: your verification code is 123456"


@pytest.fixture
def fake_twilio(monkeypatch):
    requests: list[httpx.Request] = []
    real_client = httpx.AsyncClient

    def install(responder):
        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return responder(request)

        def factory(**kwargs):
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", factory)
        return requests

    return install


def _sender() -> TwilioSmsSender:
    return TwilioSmsSender("AC_sid", "auth_token", "+15005550006")


async def test_sends_the_message_to_twilio(fake_twilio):
    requests = fake_twilio(lambda _: httpx.Response(201, json={"sid": "SM1"}))

    await _sender().send(PHONE, CODE_MESSAGE)

    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://api.twilio.com/2010-04-01/Accounts/AC_sid/Messages.json"
    assert request.headers["authorization"].startswith("Basic ")
    form = httpx.QueryParams(request.content.decode())
    assert form["To"] == PHONE
    assert form["From"] == "+15005550006"
    assert form["Body"] == CODE_MESSAGE


async def test_unverified_trial_number_says_so(fake_twilio):
    fake_twilio(lambda _: httpx.Response(400, json={"code": 21608, "message": "unverified"}))

    with pytest.raises(SmsDeliveryError) as excinfo:
        await _sender().send(PHONE, CODE_MESSAGE)
    assert "not verified" in str(excinfo.value)


async def test_other_rejections_stay_generic(fake_twilio):
    fake_twilio(lambda _: httpx.Response(400, json={"code": 21211, "message": "bad number"}))

    with pytest.raises(SmsDeliveryError) as excinfo:
        await _sender().send(PHONE, CODE_MESSAGE)
    assert "could not send" in str(excinfo.value)


async def test_network_failure_does_not_leak_the_transport_error(fake_twilio):
    def boom(_):
        raise httpx.ConnectError("connection refused to api.twilio.com")

    fake_twilio(boom)

    with pytest.raises(SmsDeliveryError) as excinfo:
        await _sender().send(PHONE, CODE_MESSAGE)
    assert "twilio" not in str(excinfo.value).lower()


async def test_failures_never_log_the_phone_number_or_the_code(fake_twilio, caplog):
    fake_twilio(
        lambda _: httpx.Response(
            400, json={"code": 21608, "message": f"The number {PHONE} is unverified"}
        )
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SmsDeliveryError):
            await _sender().send(PHONE, CODE_MESSAGE)

    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "21608" in logged, "the operator still needs the Twilio error code"
    assert PHONE not in logged
    assert "123456" not in logged


def test_factory_refuses_twilio_without_credentials(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "twilio_account_sid", "AC_sid")
    monkeypatch.setattr(settings, "twilio_auth_token", "")
    monkeypatch.setattr(settings, "twilio_from_number", "")

    with pytest.raises(ValueError) as excinfo:
        create_sms_sender("twilio")
    assert "TWILIO_AUTH_TOKEN" in str(excinfo.value)
    assert "TWILIO_FROM_NUMBER" in str(excinfo.value)
    assert "AC_sid" not in str(excinfo.value), "never echo a credential in an error"


def test_factory_builds_twilio_when_configured(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "twilio_account_sid", "AC_sid")
    monkeypatch.setattr(settings, "twilio_auth_token", "auth_token")
    monkeypatch.setattr(settings, "twilio_from_number", "+15005550006")

    assert isinstance(create_sms_sender("twilio"), TwilioSmsSender)

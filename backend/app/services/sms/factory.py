from app.core.config import settings
from app.services.sms.base import SmsSender
from app.services.sms.providers.console import ConsoleSmsSender
from app.services.sms.providers.twilio import TwilioSmsSender


def create_sms_sender(name: str | None = None) -> SmsSender:
    provider = (name or settings.sms_provider).lower()
    if provider == "console":
        return ConsoleSmsSender()
    if provider == "twilio":
        missing = [
            field
            for field, value in (
                ("TWILIO_ACCOUNT_SID", settings.twilio_account_sid),
                ("TWILIO_AUTH_TOKEN", settings.twilio_auth_token),
                ("TWILIO_FROM_NUMBER", settings.twilio_from_number),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"SMS_PROVIDER=twilio needs {', '.join(missing)}")
        return TwilioSmsSender(
            settings.twilio_account_sid,
            settings.twilio_auth_token,
            settings.twilio_from_number,
        )
    raise ValueError(f"unknown sms provider: {provider!r}")

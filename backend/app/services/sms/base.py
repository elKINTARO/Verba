from typing import Protocol, runtime_checkable

from app.core.errors import AppError


class SmsDeliveryError(AppError):
    """The gateway would not take the message.

    502, not 500: the request itself was fine, an upstream we depend on refused
    it. Providers raise this instead of letting the HTTP client's own exception
    escape — those carry the request URL (which embeds the account id) into the
    central handler and from there into Sentry.

    ponytail: as an AppError this is answered, not reported — so a gateway outage
    (nobody can log in) shows up only as an ERROR line on the host. Decide the
    reporting policy for 5xx AppErrors once, in milestone 5.4, not per provider.
    """

    status = 502
    code = "sms_unavailable"


@runtime_checkable
class SmsSender(Protocol):
    async def send(self, phone: str, message: str) -> None: ...

import logging

import httpx

from app.services.sms.base import SmsDeliveryError

logger = logging.getLogger(__name__)

_API_ROOT = "https://api.twilio.com/2010-04-01"
_TIMEOUT_SECONDS = 10

_UNVERIFIED_RECIPIENT = 21608


class TwilioSmsSender:
    """Twilio's REST API over httpx, not the official `twilio` package.

    That package's client is synchronous, and this runs inside the request path —
    a blocking HTTP call there stalls the event loop for every other connection
    on the process. The API is one form POST with basic auth, so the SDK would
    buy us nothing for the dependency.
    """

    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self._url = f"{_API_ROOT}/Accounts/{account_sid}/Messages.json"
        self._auth = (account_sid, auth_token)
        self._from = from_number

    async def send(self, phone: str, message: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    self._url,
                    auth=self._auth,
                    data={"To": phone, "From": self._from, "Body": message},
                )
        except Exception as exc:
            logger.error("twilio unreachable: %s", type(exc).__name__)
            raise SmsDeliveryError("could not send the verification code") from None

        if response.is_success:
            return

        try:
            code = response.json().get("code")
        except ValueError:
            code = None
        logger.error("twilio rejected the SMS: http=%s code=%s", response.status_code, code)
        if code == _UNVERIFIED_RECIPIENT:
            raise SmsDeliveryError("this number is not verified for the trial account")
        raise SmsDeliveryError("could not send the verification code")

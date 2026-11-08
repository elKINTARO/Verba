import logging

logger = logging.getLogger("verba.sms")


class ConsoleSmsSender:
    async def send(self, phone: str, message: str) -> None:
        logger.warning("[DEV SMS] to %s: %s", phone, message)

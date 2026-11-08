import redis.asyncio as aioredis

from app.core.config import settings

redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)


BLOCKING_POP_TIMEOUT_SECONDS = 5

_BLOCKING_SOCKET_TIMEOUT_SECONDS = BLOCKING_POP_TIMEOUT_SECONDS * 3

queue_redis_client = aioredis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_timeout=_BLOCKING_SOCKET_TIMEOUT_SECONDS,
)

import asyncio

from redis.asyncio import Redis

from app.core.config import settings

# Async Redis connections are bound to the event loop that created them, so keep one client per loop.
_clients: dict[asyncio.AbstractEventLoop, Redis] = {}


def get_redis() -> Redis:
    loop = asyncio.get_running_loop()
    client = _clients.get(loop)
    if client is not None:
        return client
    for stale_loop in [known for known in _clients if known.is_closed()]:
        _clients.pop(stale_loop, None)
    client = Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=1.0,
        socket_timeout=1.0,
        decode_responses=True,
    )
    _clients[loop] = client
    return client

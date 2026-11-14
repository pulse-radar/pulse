import logging
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger("pulse.redis")


class RedisManager:
    """
    Manages the async Redis client.

    Follows PULSE Golden Rule #26:
    The backend must continue operating even if Redis is temporarily unavailable.
    """

    def __init__(self) -> None:
        self._client: Redis | None = None

    def get_client(self) -> Redis | None:
        if self._client is None:
            settings = get_settings()
            try:
                self._client = Redis.from_url(
                    settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=2.0,
                    socket_timeout=2.0,
                )
            except Exception as exc:  # pragma: no cover - defensive init
                logger.warning("Failed to initialize Redis client: %s", exc)
                self._client = None
        return self._client

    async def ping(self) -> bool:
        client = self.get_client()
        if client is None:
            return False
        try:
            return bool(await client.ping())
        except (RedisError, OSError, RuntimeError) as exc:
            logger.warning("Redis ping failed: %s", exc)
            self._client = None
            return False

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


redis_manager = RedisManager()


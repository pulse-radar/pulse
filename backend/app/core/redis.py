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
            if not settings.redis_url:
                return None  # Redis disabled by configuration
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

    async def revoke_token(self, jti: str, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        client = self.get_client()
        if client is None:
            return
        try:
            await client.set(f"revoked_jwt:{jti}", "1", ex=ttl_seconds)
        except (RedisError, OSError, RuntimeError) as exc:
            logger.warning("Redis revoke_token failed: %s", exc)

    async def is_token_revoked(self, jti: str) -> bool:
        client = self.get_client()
        if client is None:
            return False
        try:
            return bool(await client.exists(f"revoked_jwt:{jti}"))
        except (RedisError, OSError, RuntimeError) as exc:
            logger.warning("Redis is_token_revoked failed: %s", exc)
            return False

    async def incr_window(self, key: str, ttl_seconds: int) -> int | None:
        """Fixed-window counter for rate limiting. Returns None (fail-open) if Redis is down."""
        client = self.get_client()
        if client is None:
            return None
        try:
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, ttl_seconds)
            return int(count)
        except (RedisError, OSError, RuntimeError) as exc:
            logger.warning("Redis incr_window failed: %s", exc)
            return None

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


redis_manager = RedisManager()


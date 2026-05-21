"""Redis-backed OAuth token TTL cache. The only operational state in Phase 1."""

from __future__ import annotations

from redis.asyncio import Redis

from onerecord_mcp.config import settings


class RedisTokenCache:
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def get(self, key: str) -> str | None:
        value = await self._client.get(key)
        if value is None:
            return None
        return value.decode() if isinstance(value, bytes) else value

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._client.setex(key, ttl_seconds, value)

    async def close(self) -> None:
        await self._client.aclose()


async def make_cache() -> RedisTokenCache:
    client = Redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=False)
    return RedisTokenCache(client)

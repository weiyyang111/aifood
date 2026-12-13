"""Redis cache client with automatic in-memory TTL fallback for local dev/tests."""

from __future__ import annotations

import json
import time
from typing import Any

import redis.asyncio as aioredis

from app.core.config import settings


class CacheClient:
    """Async JSON cache backed by Redis when reachable, or in-process TTL store."""

    def __init__(self) -> None:
        self._redis: aioredis.Redis | None = None
        self._memory: dict[str, tuple[float, str]] = {}
        self._redis_checked: bool = False

    async def init(self) -> None:
        """Attempt Redis connection; silently degrade to memory store unless required."""
        if self._redis_checked:
            return
        self._redis_checked = True
        try:
            client = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            await client.ping()
            self._redis = client
        except Exception:
            if settings.REDIS_REQUIRED:
                raise
            self._redis = None

    async def ping(self) -> str:
        """Return backend cache mode health string."""
        await self.init()
        if self._redis is not None:
            try:
                await self._redis.ping()
                return "redis"
            except Exception:
                if settings.REDIS_REQUIRED:
                    raise
                self._redis = None
        return "memory"

    async def get_json(self, key: str) -> Any | None:
        """Fetch and deserialize a cached JSON payload if present and unexpired."""
        await self.init()
        if self._redis is not None:
            try:
                raw = await self._redis.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception:
                if settings.REDIS_REQUIRED:
                    raise

        entry = self._memory.get(key)
        if entry is None:
            return None
        expires_at, raw = entry
        if expires_at <= time.monotonic():
            self._memory.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: int = 21600) -> None:
        """Serialize and store a JSON payload with TTL."""
        await self.init()
        raw = json.dumps(value, ensure_ascii=False)
        if self._redis is not None:
            try:
                await self._redis.set(key, raw, ex=ttl_seconds)
                return
            except Exception:
                if settings.REDIS_REQUIRED:
                    raise

        self._memory[key] = (time.monotonic() + ttl_seconds, raw)

    async def delete(self, key: str) -> None:
        """Remove a key from cache."""
        await self.init()
        if self._redis is not None:
            try:
                await self._redis.delete(key)
            except Exception:
                if settings.REDIS_REQUIRED:
                    raise
        self._memory.pop(key, None)

    def clear_memory(self) -> None:
        """Clear in-memory fallback entries (primarily for tests)."""
        self._memory.clear()

    async def close(self) -> None:
        """Close underlying Redis pool if connected."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
        self._redis_checked = False


cache_client = CacheClient()

"""Redis-backed cache and locks with a transparent in-process fallback.

The fallback keeps the platform usable on a laptop without Redis; /health reports which backend is active.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("cache")


class _MemoryBackend:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            exp, val = item
            if exp and exp < time.time():
                self._data.pop(key, None)
                return None
            return val

    def set(self, key: str, value: str, ex: int | None = None, nx: bool = False) -> bool:
        with self._lock:
            if nx:
                cur = self._data.get(key)
                if cur and (not cur[0] or cur[0] > time.time()):
                    return False
            self._data[key] = ((time.time() + ex) if ex else 0, value)
            return True

    def delete(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._data.pop(k, None)

    def scan_delete(self, prefix: str) -> None:
        with self._lock:
            for k in [k for k in self._data if k.startswith(prefix)]:
                self._data.pop(k, None)

    def ping(self) -> bool:
        return True


class Cache:
    def __init__(self) -> None:
        self.backend_name = "memory"
        self._redis = None
        self._mem = _MemoryBackend()
        if settings.redis_url:
            try:
                import redis

                client = redis.Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2, decode_responses=True)
                client.ping()
                self._redis = client
                self.backend_name = "redis"
            except Exception as exc:  # pragma: no cover - depends on environment
                logger.warning("redis_unavailable_falling_back_to_memory", extra={"extra_fields": {"error": type(exc).__name__}})

    @property
    def _b(self):
        return self._redis or self._mem

    def get_json(self, key: str) -> Any | None:
        try:
            raw = self._b.get(key)
            return json.loads(raw) if raw else None
        except Exception:
            return None

    def set_json(self, key: str, value: Any, ttl: int = 60) -> None:
        try:
            self._b.set(key, json.dumps(value, default=str), ex=ttl)
        except Exception:
            pass

    def invalidate_prefix(self, prefix: str) -> None:
        try:
            if self._redis:
                for k in self._redis.scan_iter(f"{prefix}*"):
                    self._redis.delete(k)
            else:
                self._mem.scan_delete(prefix)
        except Exception:
            pass

    def acquire_lock(self, key: str, ttl: int = 300) -> bool:
        try:
            return bool(self._b.set(f"lock:{key}", "1", ex=ttl, nx=True))
        except Exception:
            return True

    def release_lock(self, key: str) -> None:
        try:
            self._b.delete(f"lock:{key}")
        except Exception:
            pass

    def health(self) -> dict:
        if not settings.redis_url:
            return {"status": "not_configured", "backend": "memory", "detail": "REDIS_URL not set; using in-process cache"}
        if not self._redis:
            return {"status": "down", "backend": "memory", "detail": "Redis unreachable; using in-process fallback"}
        try:
            self._redis.ping()
            return {"status": "ok", "backend": "redis"}
        except Exception as exc:
            return {"status": "down", "backend": "redis", "detail": type(exc).__name__}


cache = Cache()


def org_cache_key(org_id, name: str) -> str:
    return f"org:{org_id}:{name}"


def invalidate_org(org_id) -> None:
    cache.invalidate_prefix(f"org:{org_id}:")

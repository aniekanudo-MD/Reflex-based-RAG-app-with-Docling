"""TTL-bounded asset storage for extracted document images.

Production runs parsing in a separate Celery worker process, so the default
backend is Redis when available. That makes worker-produced assets visible to
the Reflex backend that serves ``/api/assets/{asset_id}``. An in-memory store is
used for tests/local setups without Redis.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

from .config import get_settings
from .logging_config import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class StoredAsset:
    data: bytes
    media_type: str
    created_at: float


class AssetStore:
    """Thread-safe in-memory asset store (single process only)."""

    def __init__(
        self,
        ttl_seconds: float | None = None,
        max_bytes: int | None = None,
        max_total_bytes: int | None = None,
        clock=time.monotonic,
    ) -> None:
        settings = get_settings()
        self._ttl = ttl_seconds if ttl_seconds is not None else settings.asset_ttl_seconds
        self._max_bytes = max_bytes if max_bytes is not None else settings.asset_max_bytes
        self._max_total_bytes = (
            max_total_bytes if max_total_bytes is not None else settings.asset_max_total_bytes
        )
        self._clock = clock
        self._assets: dict[str, StoredAsset] = {}
        self._total_bytes = 0
        self._lock = threading.RLock()

    def put(self, data: bytes, media_type: str = "application/octet-stream") -> str:
        if not data:
            raise ValueError("Cannot store an empty asset")
        if len(data) > self._max_bytes:
            raise ValueError(f"Asset exceeds maximum size of {self._max_bytes} bytes")
        if self._total_bytes + len(data) > self._max_total_bytes:
            self.purge_expired()
        with self._lock:
            if self._total_bytes + len(data) > self._max_total_bytes:
                raise ValueError("Asset store total size limit exceeded")
            asset_id = uuid.uuid4().hex
            self._assets[asset_id] = StoredAsset(
                data=data, media_type=media_type, created_at=self._clock()
            )
            self._total_bytes += len(data)
            return asset_id

    def get(self, asset_id: str) -> StoredAsset | None:
        with self._lock:
            asset = self._assets.get(asset_id)
            if asset is None:
                return None
            if self._clock() - asset.created_at >= self._ttl:
                self._assets.pop(asset_id, None)
                self._total_bytes -= len(asset.data)
                return None
            return asset

    def delete(self, asset_id: str) -> None:
        with self._lock:
            asset = self._assets.pop(asset_id, None)
            if asset is not None:
                self._total_bytes -= len(asset.data)

    def purge_expired(self) -> int:
        now = self._clock()
        with self._lock:
            expired = [
                aid
                for aid, asset in self._assets.items()
                if now - asset.created_at >= self._ttl
            ]
            for aid in expired:
                asset = self._assets.pop(aid, None)
                if asset is not None:
                    self._total_bytes -= len(asset.data)
        return len(expired)

    def clear(self) -> None:
        with self._lock:
            self._assets.clear()
            self._total_bytes = 0


class RedisAssetStore:
    """Redis-backed asset store shared by Celery workers and the Reflex backend."""

    def __init__(
        self,
        redis_url: str | None = None,
        ttl_seconds: int | None = None,
        max_bytes: int | None = None,
        client: Any | None = None,
    ) -> None:
        settings = get_settings()
        self._url = redis_url or settings.redis_url
        self._ttl = int(ttl_seconds if ttl_seconds is not None else settings.asset_ttl_seconds)
        self._max_bytes = max_bytes if max_bytes is not None else settings.asset_max_bytes
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            import redis

            self._client = redis.Redis.from_url(
                self._url,
                decode_responses=False,
                socket_connect_timeout=1,
                socket_timeout=2,
            )
        return self._client

    @staticmethod
    def _key(asset_id: str) -> str:
        return f"rag:asset:{asset_id}"

    def put(self, data: bytes, media_type: str = "application/octet-stream") -> str:
        if not data:
            raise ValueError("Cannot store an empty asset")
        if len(data) > self._max_bytes:
            raise ValueError(f"Asset exceeds maximum size of {self._max_bytes} bytes")
        asset_id = uuid.uuid4().hex
        key = self._key(asset_id)
        pipe = self.client.pipeline()
        pipe.hset(
            key,
            mapping={
                "data": data,
                "media_type": media_type,
                "created_at": str(time.time()),
            },
        )
        pipe.expire(key, self._ttl)
        pipe.execute()
        return asset_id

    def get(self, asset_id: str) -> StoredAsset | None:
        payload = self.client.hgetall(self._key(asset_id))
        if not payload:
            return None
        try:
            data = payload[b"data"] if b"data" in payload else payload["data"]
            media_type = (
                payload[b"media_type"] if b"media_type" in payload else payload["media_type"]
            )
            created = payload[b"created_at"] if b"created_at" in payload else payload["created_at"]
            return StoredAsset(
                data=bytes(data),
                media_type=bytes(media_type).decode("utf-8", errors="replace"),
                created_at=float(created),
            )
        except (KeyError, TypeError, ValueError):
            self.delete(asset_id)
            return None

    def delete(self, asset_id: str) -> None:
        self.client.delete(self._key(asset_id))

    def purge_expired(self) -> int:
        # Redis TTL handles expiration; nothing else required.
        return 0

    def clear(self) -> None:
        keys = list(self.client.scan_iter(match="rag:asset:*", count=100))
        if keys:
            self.client.delete(*keys)


_fallback_signing_secret = secrets.token_hex(32)


def get_signing_secret(secret: str | None = None) -> str:
    if secret:
        return secret
    settings = get_settings()
    if settings.asset_signing_secret:
        return settings.asset_signing_secret
    if settings.google_api_key:
        return hashlib.sha256(
            f"rag-asset:{settings.google_api_key}".encode()
        ).hexdigest()
    return _fallback_signing_secret


def sign_asset_query(
    asset_id: str,
    ttl_seconds: int = 300,
    secret: str | None = None,
    now: float | None = None,
) -> str:
    """Return a short-lived HMAC-signed query string for an asset URL."""
    expires = int((time.time() if now is None else now) + ttl_seconds)
    key = get_signing_secret(secret)
    signature = hmac.new(
        key.encode(), f"{asset_id}:{expires}".encode(), hashlib.sha256
    ).hexdigest()
    return f"expires={expires}&signature={signature}"


def verify_asset_signature(
    asset_id: str,
    expires: str | int | None,
    signature: str | None,
    secret: str | None = None,
    now: float | None = None,
) -> bool:
    if not expires or not signature:
        return False
    try:
        expires_int = int(expires)
    except (TypeError, ValueError):
        return False
    current = time.time() if now is None else now
    if expires_int < int(current):
        return False
    key = get_signing_secret(secret)
    expected = hmac.new(
        key.encode(), f"{asset_id}:{expires_int}".encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, str(signature))


_asset_store: AssetStore | RedisAssetStore | None = None
_store_lock = threading.Lock()


def _redis_available(url: str) -> bool:
    try:
        import redis

        client = redis.Redis.from_url(
            url,
            decode_responses=False,
            socket_connect_timeout=0.25,
            socket_timeout=0.5,
        )
        return bool(client.ping())
    except Exception:
        return False


def get_asset_store() -> AssetStore | RedisAssetStore:
    global _asset_store
    with _store_lock:
        if _asset_store is not None:
            return _asset_store

        settings = get_settings()
        backend = os.getenv("ASSET_BACKEND", "auto").lower()
        if backend == "memory":
            _asset_store = AssetStore()
        elif backend == "redis":
            _asset_store = RedisAssetStore()
        elif _redis_available(settings.redis_url):
            _asset_store = RedisAssetStore()
            logger.info("asset_store_selected", backend="redis")
        else:
            _asset_store = AssetStore()
            logger.warning("asset_store_selected", backend="memory", reason="redis unavailable")
        return _asset_store


def set_asset_store(store: AssetStore | RedisAssetStore) -> None:
    global _asset_store
    with _store_lock:
        _asset_store = store


def reset_asset_store() -> None:
    global _asset_store
    with _store_lock:
        _asset_store = None

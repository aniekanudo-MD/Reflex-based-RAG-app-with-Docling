"""In-memory, TTL-bounded asset store for extracted document images.

Assets are keyed by unguessable UUIDs and served over the backend asset
endpoint instead of being embedded as huge base64 strings in Reflex state.
"""
from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from .config import get_settings


@dataclass(frozen=True)
class StoredAsset:
    data: bytes
    media_type: str
    created_at: float


class AssetStore:
    def __init__(
        self,
        ttl_seconds: float | None = None,
        max_bytes: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        settings = get_settings()
        self._ttl = ttl_seconds if ttl_seconds is not None else settings.asset_ttl_seconds
        self._max_bytes = max_bytes if max_bytes is not None else settings.asset_max_bytes
        self._clock = clock
        self._assets: dict[str, StoredAsset] = {}
        self._lock = threading.RLock()

    def put(self, data: bytes, media_type: str = "application/octet-stream") -> str:
        if not data:
            raise ValueError("Cannot store an empty asset")
        if len(data) > self._max_bytes:
            raise ValueError(f"Asset exceeds maximum size of {self._max_bytes} bytes")
        self.purge_expired()
        asset_id = uuid.uuid4().hex
        with self._lock:
            self._assets[asset_id] = StoredAsset(
                data=data, media_type=media_type, created_at=self._clock()
            )
        return asset_id

    def get(self, asset_id: str) -> StoredAsset | None:
        with self._lock:
            asset = self._assets.get(asset_id)
            if asset is None:
                return None
            if self._clock() - asset.created_at >= self._ttl:
                self._assets.pop(asset_id, None)
                return None
            return asset

    def delete(self, asset_id: str) -> None:
        with self._lock:
            self._assets.pop(asset_id, None)

    def purge_expired(self) -> int:
        now = self._clock()
        with self._lock:
            expired = [
                aid
                for aid, asset in self._assets.items()
                if now - asset.created_at >= self._ttl
            ]
            for aid in expired:
                self._assets.pop(aid, None)
        return len(expired)

    def clear(self) -> None:
        with self._lock:
            self._assets.clear()


_asset_store: AssetStore | None = None
_store_lock = threading.Lock()


def get_asset_store() -> AssetStore:
    global _asset_store
    with _store_lock:
        if _asset_store is None:
            _asset_store = AssetStore()
        return _asset_store


def set_asset_store(store: AssetStore) -> None:
    global _asset_store
    with _store_lock:
        _asset_store = store


def reset_asset_store() -> None:
    global _asset_store
    with _store_lock:
        _asset_store = None

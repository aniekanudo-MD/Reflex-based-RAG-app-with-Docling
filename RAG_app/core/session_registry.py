"""Session-scoped registry with locking, TTL, and cleanup.

Keeps non-serializable backend objects (vector stores, agents, uploads, parsed
structures) out of Reflex state while guaranteeing per-session isolation.
"""
from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .config import get_settings
from .logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class _SessionEntry:
    created_at: float
    last_accessed: float
    data: dict[str, Any] = field(default_factory=dict)
    generation: int = 0


class SessionRegistry:
    """Thread-safe in-memory session store."""

    def __init__(
        self,
        ttl_seconds: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds if ttl_seconds is not None else get_settings().session_ttl_seconds
        self._clock = clock
        self._store: dict[str, _SessionEntry] = {}
        self._lock = threading.RLock()

    def create_session(self, session_id: str | None = None) -> str:
        sid = session_id or str(uuid.uuid4())
        now = self._clock()
        with self._lock:
            self._store[sid] = _SessionEntry(created_at=now, last_accessed=now)
        return sid

    def _entry(self, session_id: str, touch: bool = True) -> _SessionEntry | None:
        entry = self._store.get(session_id)
        if entry is not None and touch:
            entry.last_accessed = self._clock()
        return entry

    def contains(self, session_id: str) -> bool:
        with self._lock:
            return self._entry(session_id) is not None

    def touch(self, session_id: str) -> None:
        with self._lock:
            self._entry(session_id)

    def get(self, session_id: str) -> dict[str, Any]:
        """Return a shallow snapshot; mutating it does not mutate the registry."""
        with self._lock:
            entry = self._entry(session_id)
            return dict(entry.data) if entry is not None else {}

    def get_value(self, session_id: str, key: str, default: Any = None) -> Any:
        with self._lock:
            entry = self._entry(session_id)
            if entry is None:
                return default
            return entry.data.get(key, default)

    def lock(self, session_id: str) -> threading.RLock:
        """Return a per-session re-entrant lock for vector-store operations."""
        now = self._clock()
        with self._lock:
            entry = self._store.get(session_id)
            if entry is None:
                entry = _SessionEntry(created_at=now, last_accessed=now)
                self._store[session_id] = entry
            lock = entry.data.get("vector_lock")
            if lock is None:
                lock = threading.RLock()
                entry.data["vector_lock"] = lock
            return lock

    def set_value(self, session_id: str, key: str, value: Any, touch: bool = True) -> None:
        now = self._clock()
        with self._lock:
            entry = self._store.get(session_id)
            if entry is None:
                entry = _SessionEntry(created_at=now, last_accessed=now)
                self._store[session_id] = entry
            elif touch:
                entry.last_accessed = now
            entry.data[key] = value

    def update_values(self, session_id: str, values: dict[str, Any]) -> None:
        now = self._clock()
        with self._lock:
            entry = self._store.get(session_id)
            if entry is None:
                entry = _SessionEntry(created_at=now, last_accessed=now)
                self._store[session_id] = entry
            else:
                entry.last_accessed = now
            entry.data.update(values)

    def delete_value(self, session_id: str, key: str) -> None:
        with self._lock:
            entry = self._store.get(session_id)
            if entry is not None:
                entry.data.pop(key, None)
                entry.last_accessed = self._clock()

    def generation(self, session_id: str) -> int:
        with self._lock:
            entry = self._entry(session_id)
            return entry.generation if entry is not None else 0

    def bump_generation(self, session_id: str) -> int:
        with self._lock:
            entry = self._entry(session_id)
            if entry is None:
                return 0
            entry.generation += 1
            return entry.generation

    def clear(self, session_id: str) -> None:
        with self._lock:
            entry = self._entry(session_id)
            if entry is None:
                return
            vectorstore = entry.data.get("vectorstore")
            vector_lock = entry.data.get("vector_lock")
            entry.generation += 1
            entry.data = {}
        if vectorstore is not None:
            try:
                if vector_lock is not None:
                    with vector_lock:
                        vectorstore.delete_collection()
                else:
                    vectorstore.delete_collection()
            except Exception as exc:
                logger.warning(
                    "vectorstore_cleanup_failed",
                    session_id=session_id,
                    error=str(exc),
                )

    def delete(self, session_id: str) -> None:
        self.clear(session_id)
        with self._lock:
            self._store.pop(session_id, None)

    def purge_expired(self, now: float | None = None) -> int:
        current = self._clock() if now is None else now
        with self._lock:
            candidates = [
                sid
                for sid, entry in self._store.items()
                if current - entry.last_accessed >= self._ttl
                and not entry.data.get("active_work", False)
            ]
        removed = 0
        for sid in candidates:
            with self._lock:
                entry = self._store.get(sid)
                if (
                    entry is None
                    or entry.data.get("active_work", False)
                    or current - entry.last_accessed < self._ttl
                ):
                    continue
            self.delete(sid)
            removed += 1
        return removed

    def total_upload_bytes(self) -> int:
        """Total staged upload bytes across all live sessions."""
        with self._lock:
            return sum(
                sum(len(v) for v in entry.data.get("uploads", {}).values())
                for entry in self._store.values()
            )

    def session_count(self) -> int:
        with self._lock:
            return len(self._store)


_registry = SessionRegistry()
_registry_lock = threading.Lock()


def get_registry() -> SessionRegistry:
    return _registry


def reset_registry(ttl_seconds: float | None = None) -> SessionRegistry:
    """Test helper: replace the global registry with a fresh instance."""
    global _registry
    with _registry_lock:
        _registry = SessionRegistry(ttl_seconds=ttl_seconds)
    return _registry

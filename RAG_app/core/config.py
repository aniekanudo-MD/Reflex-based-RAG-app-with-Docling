"""Typed, validated runtime configuration."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache


class ConfigurationError(ValueError):
    """Raised when application configuration is invalid."""


def _parse_int(env: Mapping[str, str], name: str, default: int, minimum: int = 0) -> int:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigurationError(f"{name} must be >= {minimum}, got {value}")
    return value


def _parse_bool(env: Mapping[str, str], name: str, default: bool = False) -> bool:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number, got {raw!r}") from exc
    if value <= 0:
        raise ConfigurationError(f"{name} must be > 0, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    google_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    embedding_model: str = "gemini-embedding-2-preview"
    embedding_batch_size: int = 100
    embedding_rpm_limit: float = 5.0
    embedding_max_retries: int = 5
    redis_url: str = "redis://localhost:6379/0"
    max_upload_bytes: int = 50 * 1024 * 1024
    max_files_per_session: int = 10
    session_ttl_seconds: int = 86400
    asset_ttl_seconds: int = 3600
    asset_max_bytes: int = 25 * 1024 * 1024
    asset_max_total_bytes: int = 100 * 1024 * 1024
    max_session_upload_bytes: int = 100 * 1024 * 1024
    max_total_upload_bytes: int = 512 * 1024 * 1024
    asset_signing_secret: str | None = None
    docling_force_full_page_ocr: bool = False
    celery_queue: str = "rag_tasks"

    def __post_init__(self) -> None:
        if not (1 <= self.embedding_batch_size <= 100):
            raise ConfigurationError("EMBEDDING_BATCH_SIZE must be between 1 and 100")
        if self.embedding_rpm_limit <= 0:
            raise ConfigurationError("EMBEDDING_RPM_LIMIT must be > 0")
        if self.embedding_max_retries < 1:
            raise ConfigurationError("EMBEDDING_MAX_RETRIES must be >= 1")
        if self.max_upload_bytes <= 0:
            raise ConfigurationError("MAX_UPLOAD_BYTES must be > 0")
        if self.max_files_per_session < 1:
            raise ConfigurationError("MAX_FILES_PER_SESSION must be >= 1")
        if self.session_ttl_seconds <= 0:
            raise ConfigurationError("SESSION_TTL_SECONDS must be > 0")
        if self.asset_max_bytes <= 0:
            raise ConfigurationError("ASSET_MAX_BYTES must be > 0")
        if self.asset_max_total_bytes < self.asset_max_bytes:
            raise ConfigurationError("ASSET_MAX_TOTAL_BYTES must be >= ASSET_MAX_BYTES")
        if self.max_session_upload_bytes < self.max_upload_bytes:
            raise ConfigurationError(
                "MAX_SESSION_UPLOAD_MB must be >= MAX_UPLOAD_MB"
            )
        if self.max_total_upload_bytes < self.max_session_upload_bytes:
            raise ConfigurationError(
                "MAX_TOTAL_UPLOAD_MB must be >= MAX_SESSION_UPLOAD_MB"
            )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        values = os.environ if env is None else env
        max_upload_mb = _parse_int(values, "MAX_UPLOAD_MB", 50, minimum=1)
        return cls(
            google_api_key=values.get("GOOGLE_API_KEY") or None,
            gemini_model=values.get("GEMINI_MODEL", "gemini-2.5-flash"),
            embedding_model=values.get("EMBEDDING_MODEL", "gemini-embedding-2-preview"),
            embedding_batch_size=_parse_int(values, "EMBEDDING_BATCH_SIZE", 100, minimum=1),
            embedding_rpm_limit=_parse_float(values, "EMBEDDING_RPM_LIMIT", 5.0),
            embedding_max_retries=_parse_int(values, "EMBEDDING_MAX_RETRIES", 5, minimum=1),
            redis_url=values.get("REDIS_URL", "redis://localhost:6379/0"),
            max_upload_bytes=max_upload_mb * 1024 * 1024,
            max_files_per_session=_parse_int(values, "MAX_FILES_PER_SESSION", 10, minimum=1),
            session_ttl_seconds=_parse_int(values, "SESSION_TTL_SECONDS", 86400, minimum=1),
            asset_ttl_seconds=_parse_int(values, "ASSET_TTL_SECONDS", 3600, minimum=1),
            asset_max_bytes=_parse_int(values, "ASSET_MAX_BYTES", 25 * 1024 * 1024, minimum=1),
            asset_max_total_bytes=_parse_int(
                values, "ASSET_MAX_TOTAL_BYTES", 100 * 1024 * 1024, minimum=1
            ),
            max_session_upload_bytes=_parse_int(
                values,
                "MAX_SESSION_UPLOAD_MB",
                100,
                minimum=1,
            )
            * 1024
            * 1024,
            max_total_upload_bytes=_parse_int(
                values,
                "MAX_TOTAL_UPLOAD_MB",
                512,
                minimum=1,
            )
            * 1024
            * 1024,
            asset_signing_secret=values.get("ASSET_SIGNING_SECRET") or None,
            docling_force_full_page_ocr=_parse_bool(
                values, "DOCLING_FORCE_FULL_PAGE_OCR", False
            ),
            celery_queue=values.get("CELERY_QUEUE", "rag_tasks"),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()


def reset_settings_cache() -> None:
    get_settings.cache_clear()

"""Google Gemini embedding client that bypasses the langchain-google-genai
batch embedding bug (Issue #1704).

Uses the official ``google-genai`` SDK directly for correct batch embedding and
provides async wrappers so rate-limit sleeps never block the Reflex event loop.
"""
from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from typing import Any

from google import genai
from google.genai import types
from google.genai.errors import APIError

from .config import get_settings
from .logging_config import get_logger

logger = get_logger(__name__)
_rate_lock = threading.Lock()
_next_slot_at = 0.0


def reset_rate_limiter() -> None:
    global _next_slot_at
    with _rate_lock:
        _next_slot_at = 0.0


class GeminiEmbedder:
    """Batches, embeds, and retries with injectable client/sleep for testability."""

    def __init__(
        self,
        model: str | None = None,
        dimensionality: int | None = None,
        batch_size: int | None = None,
        rpm_limit: float | None = None,
        max_retries: int | None = None,
        client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        settings = get_settings()
        self._client = client
        self.model = model or settings.embedding_model
        self.dimensionality = dimensionality
        self.batch_size = batch_size or settings.embedding_batch_size
        self.rpm_limit = rpm_limit or settings.embedding_rpm_limit
        self.max_retries = max_retries or settings.embedding_max_retries
        self._sleep = sleep_fn

    @property
    def client(self) -> Any:
        if self._client is None:
            settings = get_settings()
            if not settings.google_api_key:
                raise RuntimeError(
                    "GOOGLE_API_KEY is not configured; cannot call the embedding API"
                )
            self._client = genai.Client()
        return self._client

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        all_embeddings: list[list[float]] = []
        total = len(texts)
        total_batches = (total + self.batch_size - 1) // self.batch_size

        for batch_idx in range(total_batches):
            start = batch_idx * self.batch_size
            batch = texts[start : start + self.batch_size]
            batch_num = batch_idx + 1
            self._acquire_rate_slot()
            logger.info(
                "embedding_batch_start",
                batch_num=batch_num,
                total_batches=total_batches,
                batch_size=len(batch),
                model=self.model,
            )
            embeddings = self._embed_batch(batch)
            all_embeddings.extend(embeddings)
            logger.info(
                "embedding_batch_complete",
                batch_num=batch_num,
                total_batches=total_batches,
                embeddings_returned=len(embeddings),
            )

        return all_embeddings

    def _acquire_rate_slot(self) -> None:
        """Process-wide pacing so concurrent embedders respect the same RPM.

        The module lock intentionally spans the sleep to serialize requests from
        all threads/embedders in this process; callers invoke it from worker
        threads (``asyncio.to_thread``) so the event loop is never blocked.
        """
        global _next_slot_at
        interval = 60.0 / self.rpm_limit
        with _rate_lock:
            now = time.monotonic()
            wait = max(0.0, _next_slot_at - now)
            if wait > 0:
                logger.info("embedding_rate_limit_wait", seconds=round(wait, 3))
                self._sleep(wait)
                now += wait
            _next_slot_at = max(_next_slot_at, now) + interval

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        """Async wrapper that runs blocking SDK/rate-limit logic off-loop."""
        return await asyncio.to_thread(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        embeddings = await self.aembed_documents([text])
        if not embeddings:
            raise RuntimeError("Empty embedding returned for query")
        return embeddings[0]

    def embed_query(self, text: str) -> list[float]:
        embeddings = self.embed_documents([text])
        if not embeddings:
            raise RuntimeError("Empty embedding returned for query")
        return embeddings[0]

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        # Wrap each text in its own Content object to avoid the upstream
        # langchain-google-genai batch bug (#1704).
        contents = [types.Content(parts=[types.Part(text=t)]) for t in texts]
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                config = None
                if self.dimensionality is not None:
                    config = types.EmbedContentConfig(output_dimensionality=self.dimensionality)
                response = self.client.models.embed_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
                embeddings = [emb.values for emb in response.embeddings]
                if len(embeddings) != len(texts):
                    raise RuntimeError(
                        f"Embedding count mismatch: got {len(embeddings)}, expected {len(texts)}"
                    )
                return embeddings
            except APIError as exc:
                last_error = exc
                error_msg = str(exc)
                is_rate_limit = getattr(exc, "code", None) == 429 or "429" in error_msg
                if is_rate_limit and attempt < self.max_retries:
                    wait = min(2 ** (attempt - 1), 30)
                    logger.warning(
                        "embedding_rate_limit_retry",
                        attempt=attempt,
                        max_retries=self.max_retries,
                        wait_seconds=wait,
                        error=error_msg,
                    )
                    self._sleep(wait)
                else:
                    logger.error("embedding_api_error", attempt=attempt, error=error_msg)
                    raise RuntimeError(
                        f"Embedding failed after {attempt} attempts: {error_msg}"
                    ) from exc

        raise RuntimeError(
            f"Embedding failed after {self.max_retries} attempts: {last_error}"
        ) from last_error

"""State management for per-document ingestion and vectorization."""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any
from uuid import uuid4

import reflex as rx
from pydantic import BaseModel

from ..core.celery_app import celery_app
from ..core.celery_tasks import process_document_task
from ..core.config import get_settings
from ..core.indexing import (
    SessionChangedError,
    delete_chunks_for_session,
    index_chunks_for_session,
)
from ..core.logging_config import get_logger
from ..core.pipeline import (
    PROCESSING_STATUSES,
    encode_upload,
    interpret_task_snapshot,
    update_document_stats,
)
from ..core.session_registry import get_registry
from ..core.validation import UploadValidationError, validate_upload
from .base_state import BaseState
from .structure_state import StructureState

logger = get_logger(__name__)

MAX_CONSECUTIVE_BROKER_FAILURES = 3
STALE_TASK_SECONDS = 900


class DocumentItem(BaseModel):
    doc_id: str = ""
    filename: str = ""
    size_mb: float = 0.0
    size_display: str = "0.00 MB"
    status: str = "uploaded"
    progress: int = 0
    message: str = "Ready"
    pages: int = 0
    chunks: int = 0
    task_id: str = ""
    error_message: str = ""
    failure_count: int = 0
    queued_at: float = 0.0


class DocumentStats(BaseModel):
    total_files: int = 0
    total_size_mb: float = 0.0
    total_size_display: str = "0.00 MB"
    total_pages: int = 0
    vector_count: int = 0


def _fetch_task_snapshots(task_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Read Celery task states in a worker thread (never on the event loop)."""
    snapshots: dict[str, dict[str, Any]] = {}
    for task_id in task_ids:
        try:
            result = celery_app.AsyncResult(task_id)
            snapshots[task_id] = {
                "state": result.state,
                "info": result.info,
                "result": result.result,
            }
        except ValueError as exc:
            if "Exception information must include" in str(exc):
                snapshots[task_id] = {
                    "state": "SUCCESS",
                    "info": None,
                    "result": {
                        "success": False,
                        "error": "Task failed (Celery result corrupted)",
                    },
                }
            else:
                snapshots[task_id] = {"state": "PENDING", "error": str(exc)}
        except Exception as exc:
            snapshots[task_id] = {"state": "PENDING", "error": str(exc)}
    return snapshots


class UploadState(BaseState):
    """Per-session document ingestion state."""

    documents: list[DocumentItem] = []
    document_stats: DocumentStats = DocumentStats()
    broker_degraded: bool = False
    confirm_clear: bool = False
    mobile_drawer_open: bool = False

    @rx.var
    def is_processing_any(self) -> bool:
        return any(d.status in PROCESSING_STATUSES for d in self.documents)

    @rx.var
    def has_documents(self) -> bool:
        return len(self.documents) > 0

    @rx.var
    def has_completed_documents(self) -> bool:
        return any(d.status == "completed" for d in self.documents)

    @rx.var
    def completed_document_count(self) -> int:
        return sum(1 for d in self.documents if d.status == "completed")

    @rx.var
    def pending_document_count(self) -> int:
        return sum(
            1 for d in self.documents if d.status in ("uploaded", "error", "stopped")
        )

    @rx.var
    def has_pending_documents(self) -> bool:
        return self.pending_document_count > 0

    @rx.event
    def set_mobile_drawer_open(self, open: bool):
        self.mobile_drawer_open = open

    def _get_uploads(self) -> dict[str, bytes]:
        return dict(get_registry().get_value(self.session_id, "uploads", {}) or {})

    def _save_upload(self, doc_id: str, data: bytes) -> None:
        uploads = self._get_uploads()
        uploads[doc_id] = data
        get_registry().set_value(self.session_id, "uploads", uploads)

    def _drop_upload(self, doc_id: str) -> None:
        uploads = self._get_uploads()
        if doc_id in uploads:
            uploads.pop(doc_id, None)
            get_registry().set_value(self.session_id, "uploads", uploads)

    @rx.event
    async def handle_upload(self, files: list[rx.UploadFile]):
        """Validate uploaded files and stage them in session-scoped storage."""
        self._ensure_session()
        logger.info(
            "handle_upload_called",
            file_count=len(files) if files else 0,
            session_id=self.session_id,
        )
        if not files:
            return

        settings = get_settings()
        for file in files:
            doc = DocumentItem(
                doc_id=str(uuid4()),
                filename="upload",
                status="reading",
                message="Reading file...",
            )
            self.documents = [*self.documents, doc]
            try:
                raw_name = getattr(file, "filename", None) or "upload"
                doc.filename = str(raw_name).replace("\\", "/").split("/")[-1] or "upload"
                declared_size = getattr(file, "size", None)
                if declared_size is not None and declared_size > settings.max_upload_bytes:
                    max_mb = settings.max_upload_bytes / (1024 * 1024)
                    raise UploadValidationError(f"File exceeds the {max_mb:.1f} MB limit")
                data = await file.read()
                safe_name, data = validate_upload(
                    raw_name,
                    data,
                    settings,
                    existing_count=len(self.documents) - 1,
                )
                current_upload_bytes = sum(len(v) for v in self._get_uploads().values())
                if current_upload_bytes + len(data) > settings.max_session_upload_bytes:
                    raise UploadValidationError(
                        "Session upload limit exceeded; clear documents and try again"
                    )
                registry = get_registry()
                if (
                    registry.total_upload_bytes() + len(data)
                    > settings.max_total_upload_bytes
                ):
                    raise UploadValidationError(
                        "Server upload memory budget reached; clear documents or retry later"
                    )
                doc.filename = safe_name
                doc.size_mb = round(len(data) / (1024 * 1024), 4)
                doc.size_display = f"{len(data) / (1024 * 1024):.2f} MB"
                doc.status = "uploaded"
                doc.message = "Ready to process"
                self._save_upload(doc.doc_id, data)
                logger.info(
                    "file_added",
                    doc_id=doc.doc_id,
                    filename=doc.filename,
                    size_mb=doc.size_mb,
                )
            except UploadValidationError as exc:
                doc.status = "error"
                doc.message = "Rejected"
                doc.error_message = str(exc)
                logger.warning(
                    "upload_rejected",
                    filename=doc.filename,
                    error=str(exc),
                    session_id=self.session_id,
                )
            except Exception as exc:
                doc.status = "error"
                doc.message = "Failed to read file"
                doc.error_message = str(exc)
                logger.error(
                    "file_read_error",
                    filename=doc.filename,
                    error=str(exc),
                    session_id=self.session_id,
                )
            self.documents = [DocumentItem(**d.model_dump()) for d in self.documents]

        self._update_stats()

    def _update_stats(self) -> None:
        stats = update_document_stats(self.documents)
        stats["total_size_display"] = f"{float(stats.get('total_size_mb', 0.0)):.2f} MB"
        self.document_stats = DocumentStats(**stats)

    def _touch_documents(self) -> None:
        self.documents = [DocumentItem(**d.model_dump()) for d in self.documents]

    @rx.event
    async def process_document(self, doc_id: str):
        """Queue a single document for parsing in Celery without blocking the loop."""
        self._ensure_session()
        data = self._get_uploads().get(doc_id)
        if data is None:
            logger.warning("process_no_data", doc_id=doc_id, session_id=self.session_id)
            doc = self._get_doc(doc_id)
            if doc is not None:
                doc.status = "error"
                doc.message = "File data not available"
                doc.error_message = "Please upload the file again"
                self._touch_documents()
            return None

        doc = self._get_doc(doc_id)
        if doc is None or doc.status in PROCESSING_STATUSES:
            return None

        doc.status = "queued"
        doc.progress = 5
        doc.message = "Queued for processing..."
        doc.error_message = ""
        doc.task_id = ""
        doc.failure_count = 0
        doc.queued_at = time.time()
        try:
            result = await asyncio.to_thread(
                process_document_task.apply_async,
                args=[encode_upload(data), doc.filename, doc_id],
                queue=get_settings().celery_queue,
            )
            doc.task_id = result.id
            logger.info(
                "process_queued",
                doc_id=doc_id,
                task_id=result.id,
                filename=doc.filename,
                session_id=self.session_id,
            )
        except Exception as exc:
            doc.status = "error"
            doc.error_message = f"Could not queue task: {exc}"
            doc.message = "Failed"
            logger.error("process_enqueue_failed", doc_id=doc_id, error=str(exc))
            self._touch_documents()
            return None
        self._touch_documents()
        return self._arm_polling()

    def _arm_polling(self):
        """Arm a fresh polling generation; stale loops exit on token mismatch."""
        registry = get_registry()
        self._ensure_session()
        token = uuid.uuid4().hex
        registry.update_values(
            self.session_id, {"polling": True, "poll_token": token}
        )
        return UploadState.poll_document_tasks(token)

    @rx.event
    def ensure_polling(self):
        self._ensure_session()
        if any(d.status in PROCESSING_STATUSES for d in self.documents):
            return self._arm_polling()

    async def _poll_once(self) -> bool:
        """Process one polling tick; returns True if work was observed."""
        registry = get_registry()
        async with self:
            docs_snapshot = [
                (d.doc_id, d.task_id)
                for d in self.documents
                if d.status in ("queued", "processing") and d.task_id
            ]
            session_id = self.session_id

        if not docs_snapshot:
            return False

        generation = registry.generation(session_id)
        task_ids = [task_id for _, task_id in docs_snapshot]
        snapshots = await asyncio.to_thread(_fetch_task_snapshots, task_ids)

        ready_chunks: list[dict[str, Any]] = []
        pending_docs: list[dict[str, Any]] = []
        pending_structures: dict[str, Any] = {}
        updated = False
        broker_error = False

        async with self:
            for doc_id, task_id in docs_snapshot:
                doc = self._get_doc(doc_id)
                if doc is None or doc.task_id != task_id:
                    continue
                if doc.status not in ("queued", "processing"):
                    continue
                if (
                    doc.queued_at
                    and time.time() - doc.queued_at > STALE_TASK_SECONDS
                ):
                    doc.status = "error"
                    doc.progress = 0
                    doc.message = "Failed"
                    doc.error_message = "Processing task timed out. Please retry."
                    updated = True
                    continue
                snapshot = snapshots.get(task_id)
                if snapshot is None:
                    continue
                if snapshot.get("error"):
                    broker_error = True
                    updated = True
                    doc.failure_count = (doc.failure_count or 0) + 1
                    if doc.failure_count >= MAX_CONSECUTIVE_BROKER_FAILURES:
                        doc.status = "error"
                        doc.progress = 0
                        doc.message = "Failed"
                        doc.error_message = (
                            "Background worker unavailable. Check Redis/Celery and retry."
                        )
                    else:
                        doc.message = (
                            f"Waiting for worker (attempt {doc.failure_count}/"
                            f"{MAX_CONSECUTIVE_BROKER_FAILURES})..."
                        )
                    continue

                doc.failure_count = 0
                update = interpret_task_snapshot(
                    snapshot.get("state", "PENDING"),
                    snapshot.get("info"),
                    snapshot.get("result"),
                )
                action = update["action"]
                updated = True
                if action == "wait":
                    doc.message = update.get("message", "Waiting for worker...")
                elif action == "progress":
                    doc.status = "processing"
                    doc.progress = update.get("progress", 10)
                    doc.message = update.get("message", "Processing...")
                elif action == "error":
                    doc.status = "error"
                    doc.error_message = update.get("error_message", "Unknown error")
                    doc.message = "Failed"
                    doc.progress = 0
                    doc.pages = 0
                    doc.chunks = 0
                    logger.error(
                        "task_failed",
                        doc_id=doc_id,
                        error=doc.error_message,
                        session_id=session_id,
                    )
                elif action == "complete":
                    chunks_data = update.get("chunks_data", [])
                    doc.status = "indexing"
                    doc.progress = 85
                    doc.message = "Embedding and indexing..."
                    doc.pages = update.get("pages", 0)
                    doc.chunks = update.get("chunks", 0)
                    pending_docs.append(
                        {
                            "doc_id": doc_id,
                            "chunks_count": len(chunks_data),
                            "pages": update.get("pages", 0),
                        }
                    )
                    ready_chunks.extend(chunks_data)
                    pending_structures.update(update.get("doc_structures", {}))
            self.broker_degraded = broker_error or any(
                (d.failure_count or 0) > 0 for d in self.documents
            )
            self._touch_documents()

        if not pending_docs:
            return updated

        if not ready_chunks:
            async with self:
                for item in pending_docs:
                    doc = self._get_doc(item["doc_id"])
                    if doc is not None and doc.status == "indexing":
                        doc.status = "error"
                        doc.message = "Failed"
                        doc.error_message = "No chunks were produced for document"
                self._touch_documents()
            return True

        index_error: str | None = None
        session_changed = False
        try:
            await asyncio.to_thread(
                index_chunks_for_session,
                session_id,
                ready_chunks,
                expected_generation=generation,
            )
        except SessionChangedError as exc:
            session_changed = True
            index_error = str(exc)
            logger.info("indexing_discarded_session_changed", session_id=session_id)
        except Exception as exc:
            index_error = str(exc)
            logger.error(
                "indexing_failed",
                session_id=session_id,
                error=index_error,
                exc_info=True,
            )

        missing_doc_ids: list[str] = []
        async with self:
            registry = get_registry()
            if index_error is None and registry.generation(session_id) != generation:
                session_changed = True
                index_error = "Session changed during indexing"
            if index_error is not None:
                for item in pending_docs:
                    doc = self._get_doc(item["doc_id"])
                    if doc is not None and doc.status == "indexing":
                        doc.status = "error"
                        doc.progress = 0
                        doc.message = "Failed"
                        doc.pages = 0
                        doc.chunks = 0
                        doc.error_message = (
                            "Session was reset during processing; please retry."
                            if session_changed
                            else f"Indexing failed: {index_error}"
                        )
            else:
                survivors = []
                for item in pending_docs:
                    doc = self._get_doc(item["doc_id"])
                    if doc is None:
                        missing_doc_ids.append(item["doc_id"])
                    elif doc.status == "indexing":
                        survivors.append(item)
                if survivors:
                    survivor_ids = {item["doc_id"] for item in survivors}
                    structures = dict(
                        registry.get_value(session_id, "doc_structures", {}) or {}
                    )
                    structures.update(
                        {
                            key: value
                            for key, value in pending_structures.items()
                            if isinstance(value, dict) and value.get("doc_id") in survivor_ids
                        }
                    )
                    registry.set_value(session_id, "doc_structures", structures)
                    registry.set_value(
                        session_id, "available_documents", sorted(structures.keys())
                    )
                for item in survivors:
                    doc = self._get_doc(item["doc_id"])
                    if doc is None:
                        continue
                    doc.status = "completed"
                    doc.progress = 100
                    doc.pages = item["pages"]
                    doc.chunks = item["chunks_count"]
                    doc.message = f"Done — {item['chunks_count']} chunks"
                self._touch_documents()
                self._update_stats()

        if missing_doc_ids:
            try:
                await asyncio.to_thread(
                    delete_chunks_for_session, session_id, missing_doc_ids
                )
            except Exception as exc:
                logger.warning(
                    "cleanup_deleted_doc_failed", session_id=session_id, error=str(exc)
                )
        return True

    @rx.event(background=True)
    async def poll_document_tasks(self, token: str = ""):
        """Self-limiting polling loop with idle backoff and generation token.

        The loop exits when there are no active documents, when the session has
        been cleared/purged, or when a newer token supersedes this loop. New
        work re-arms a loop explicitly from ``process_document``.
        """
        registry = get_registry()
        session_id = self.session_id
        my_token = token or registry.get_value(session_id, "poll_token", "")
        try:
            while True:
                if registry.get_value(session_id, "poll_token", "") != my_token:
                    break
                registry.purge_expired()
                async with self:
                    active = any(d.status in PROCESSING_STATUSES for d in self.documents)
                if not active:
                    registry.set_value(session_id, "active_work", False)
                    if registry.get_value(session_id, "poll_token", "") == my_token:
                        registry.set_value(session_id, "polling", False)
                    async with self:
                        active_now = any(
                            d.status in PROCESSING_STATUSES for d in self.documents
                        )
                    if active_now:
                        my_token = uuid.uuid4().hex
                        registry.update_values(
                            session_id, {"polling": True, "poll_token": my_token}
                        )
                        continue
                    break
                registry.update_values(session_id, {"active_work": True})
                registry.touch(session_id)
                did_work = False
                try:
                    did_work = await self._poll_once()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.error(
                        "poll_error",
                        session_id=getattr(self, "session_id", ""),
                        error=str(exc),
                    )
                await asyncio.sleep(1.0 if did_work else 4.0)
        except asyncio.CancelledError:
            logger.info("poll_loop_cancelled", session_id=session_id)
            raise
        finally:
            registry.set_value(session_id, "active_work", False)
            if registry.get_value(session_id, "poll_token", "") == my_token:
                registry.set_value(session_id, "polling", False)

    @rx.event
    async def stop_processing(self, doc_id: str):
        doc = self._get_doc(doc_id)
        if doc is None or not doc.task_id:
            return
        if doc.status == "indexing":
            return
        try:
            await asyncio.to_thread(celery_app.control.revoke, doc.task_id, terminate=True)
            doc.status = "stopped"
            doc.message = "Stopped by user"
            doc.progress = 0
            logger.info("process_stopped", doc_id=doc_id, task_id=doc.task_id)
        except Exception as exc:
            doc.error_message = f"Could not stop task: {exc}"
            logger.error("stop_failed", doc_id=doc_id, error=str(exc))
        self._touch_documents()

    @rx.event
    async def retry_document(self, doc_id: str):
        doc = self._get_doc(doc_id)
        if doc is None or doc.status in PROCESSING_STATUSES:
            return None
        doc.status = "uploaded"
        doc.error_message = ""
        doc.progress = 0
        doc.message = "Ready"
        doc.task_id = ""
        doc.pages = 0
        doc.chunks = 0
        doc.failure_count = 0
        doc.queued_at = 0.0
        self._touch_documents()
        return await self.process_document(doc_id)

    @rx.event
    async def clear_document(self, doc_id: str):
        self._ensure_session()
        logger.info("clear_document", doc_id=doc_id, session_id=self.session_id)
        self._drop_upload(doc_id)

        doc = self._get_doc(doc_id)
        if doc is not None and doc.task_id and doc.status in PROCESSING_STATUSES:
            try:
                await asyncio.to_thread(
                    celery_app.control.revoke, doc.task_id, terminate=True
                )
            except Exception as exc:
                logger.warning("revoke_failed", doc_id=doc_id, error=str(exc))

        registry = get_registry()
        try:
            await asyncio.to_thread(
                delete_chunks_for_session,
                self.session_id,
                [doc_id],
                registry=registry,
            )
        except Exception as exc:
            logger.warning("chunk_delete_failed", doc_id=doc_id, error=str(exc))

        structures = dict(registry.get_value(self.session_id, "doc_structures", {}) or {})
        structures = {
            key: value
            for key, value in structures.items()
            if not isinstance(value, dict) or value.get("doc_id") != doc_id
        }
        if structures or registry.get_value(self.session_id, "doc_structures"):
            registry.set_value(self.session_id, "doc_structures", structures)
            registry.set_value(
                self.session_id, "available_documents", sorted(structures.keys())
            )

        self.documents = [d for d in self.documents if d.doc_id != doc_id]
        self._update_stats()

        if not self.documents:
            registry.clear(self.session_id)
            return StructureState.clear_structure()
        return StructureState.load_available_documents

    @rx.event
    async def process_all_documents(self):
        pending_docs = [
            d for d in self.documents if d.status in ("uploaded", "error", "stopped")
        ]
        if not pending_docs:
            return None
        poll_event = None
        for doc in pending_docs:
            if doc.status in ("error", "stopped"):
                doc.status = "uploaded"
                doc.error_message = ""
                doc.progress = 0
                doc.message = "Ready"
                doc.task_id = ""
                doc.failure_count = 0
                doc.queued_at = 0.0
                self._touch_documents()
            event = await self.process_document(doc.doc_id)
            if event is not None:
                poll_event = event
        return poll_event

    @rx.event
    def request_clear_all(self):
        self.confirm_clear = True

    @rx.event
    def cancel_clear_all(self):
        self.confirm_clear = False

    @rx.event
    async def clear_all_documents(self):
        self._ensure_session()
        logger.info("clear_all_documents", session_id=self.session_id)
        registry = get_registry()
        for doc in self.documents:
            if doc.task_id and doc.status in PROCESSING_STATUSES:
                try:
                    await asyncio.to_thread(
                        celery_app.control.revoke, doc.task_id, terminate=True
                    )
                except Exception as exc:
                    logger.warning("revoke_failed", doc_id=doc.doc_id, error=str(exc))

        registry.clear(self.session_id)
        self.confirm_clear = False
        self.broker_degraded = False
        self.documents = []
        stats = update_document_stats([])
        stats["total_size_display"] = "0.00 MB"
        self.document_stats = DocumentStats(**stats)
        return StructureState.clear_structure()

    def _get_doc(self, doc_id: str) -> DocumentItem | None:
        for doc in self.documents:
            if doc.doc_id == doc_id:
                return doc
        return None

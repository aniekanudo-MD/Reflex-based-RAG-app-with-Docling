"""Pure helpers for ingestion lifecycle, task payloads, and state projections."""
from __future__ import annotations

import base64
import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from langchain_core.documents import Document

PROCESSING_STATUSES = ("queued", "processing", "indexing")


def new_document(
    doc_id: str = "",
    filename: str = "",
    size_mb: float = 0.0,
    status: str = "uploaded",
    progress: int = 0,
    message: str = "Ready",
    pages: int = 0,
    chunks: int = 0,
    task_id: str = "",
    error_message: str = "",
) -> dict[str, Any]:
    return {
        "doc_id": doc_id,
        "filename": filename,
        "size_mb": size_mb,
        "status": status,
        "progress": progress,
        "message": message,
        "pages": pages,
        "chunks": chunks,
        "task_id": task_id,
        "error_message": error_message,
    }


def _field_value(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def update_document_stats(documents: Iterable[Any]) -> dict[str, Any]:
    docs = list(documents)
    accepted = [d for d in docs if _field_value(d, "status", "") != "error"]
    completed = [d for d in docs if _field_value(d, "status", "") == "completed"]
    completed_pages = sum(int(_field_value(d, "pages", 0) or 0) for d in completed)
    completed_chunks = sum(int(_field_value(d, "chunks", 0) or 0) for d in completed)
    return {
        "total_files": len(accepted),
        "total_size_mb": round(
            sum(float(_field_value(d, "size_mb", 0.0) or 0.0) for d in accepted), 2
        ),
        "total_pages": completed_pages,
        "vector_count": completed_chunks,
    }


def encode_upload(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def decode_upload(payload: str | bytes) -> bytes:
    if isinstance(payload, bytes):
        return payload
    if not isinstance(payload, str):
        raise TypeError("Task payload must be base64 text")
    return base64.b64decode(payload.encode("ascii"), validate=True)


def serialize_chunks(chunks: Iterable[Any], doc_id: str) -> list[dict[str, Any]]:
    serialized = []
    for chunk in chunks:
        metadata = dict(getattr(chunk, "metadata", {}) or {})
        metadata["doc_id"] = doc_id
        serialized.append(
            {
                "page_content": chunk.page_content,
                "metadata": metadata,
            }
        )
    return serialized


def deserialize_chunks(data: Iterable[dict[str, Any]]) -> list[Document]:
    return [
        Document(
            page_content=str(item.get("page_content", "")),
            metadata=dict(item.get("metadata", {}) or {}),
        )
        for item in data
        if str(item.get("page_content", "")).strip()
    ]


_BATCH_SUFFIX_RE = re.compile(r" \(Pages \d+-\d+\)$")


def group_docling_docs(docling_docs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for batch in docling_docs:
        full_name = str(batch.get("filename", ""))
        base_name = _BATCH_SUFFIX_RE.sub("", full_name)
        grouped[base_name].append(batch)
    return dict(grouped)


def _clean_error_text(raw: Any) -> str:
    message = str(raw or "Task failed")
    if "Exception(" in message:
        start = message.rfind("Exception(")
        inner = message[start + len("Exception(") :].rstrip(")")
        if inner:
            message = inner
    if len(message) > 200:
        message = message[:200] + "..."
    return message


def interpret_task_snapshot(
    state: str,
    info: Any = None,
    result: Any = None,
) -> dict[str, Any]:
    """Translate a Celery task snapshot into a UI/action update.

    Returns a dict with ``action`` in {"wait", "progress", "complete", "error"}.
    """
    if state == "PENDING":
        return {"action": "wait", "message": "Waiting for worker..."}
    if state == "STARTED":
        meta = info if isinstance(info, dict) else {}
        return {
            "action": "progress",
            "progress": int(meta.get("progress", 10) or 10),
            "message": str(meta.get("message", "Processing...")),
        }
    if state == "SUCCESS":
        data = result if isinstance(result, dict) else {}
        if data.get("success"):
            stats = data.get("stats")
            if not isinstance(stats, dict):
                stats = {}
            chunks = data.get("chunks")
            if not isinstance(chunks, list):
                chunks = []
            structures = data.get("doc_structures")
            if not isinstance(structures, dict):
                structures = {}
            available = data.get("available_documents")
            if not isinstance(available, list):
                available = []
            return {
                "action": "complete",
                "pages": int(stats.get("pages", 0) or 0),
                "chunks": int(stats.get("chunks", 0) or 0),
                "chunks_data": list(chunks),
                "doc_structures": dict(structures),
                "available_documents": list(available),
            }
        return {
            "action": "error",
            "error_message": str(data.get("error") or "Unknown error"),
        }
    if state in ("FAILURE", "REVOKED"):
        return {"action": "error", "error_message": _clean_error_text(result)}
    return {"action": "wait", "message": f"Task state: {state}"}

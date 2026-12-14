"""Celery tasks for document parsing and chunking.

Returns plain JSON-serializable dicts for all outcomes and never manually sets
FAILURE state or stores raw exceptions (avoids Celery Redis result corruption).
Embedding/indexing happens in the backend without blocking the event loop.
"""
from __future__ import annotations

from typing import Any

from .celery_app import celery_app
from .document_processor import (
    DocumentProcessingError,
    count_extracted_pages,
    get_document_processor,
)
from .logging_config import get_logger
from .pipeline import (
    decode_upload,
    group_docling_docs,
    serialize_chunks,
)
from .structure import DocumentStructureVisualizer
from .vector_store import VectorStoreManager

logger = get_logger(__name__)


def _failure(doc_id: str, error: str, pages: int = 0, chunks: int = 0) -> dict[str, Any]:
    return {
        "success": False,
        "error": error,
        "doc_id": doc_id,
        "pages": pages,
        "chunks": chunks,
    }


@celery_app.task(bind=True, name="RAG_app.core.celery_tasks.process_document_task")
def process_document_task(self, file_data: str, filename: str, doc_id: str) -> dict[str, Any]:
    """Parse one document with Docling and prepare chunk/structure data."""
    self.update_state(
        state="STARTED",
        meta={"progress": 10, "message": "Parsing document with Docling..."},
    )

    try:
        raw_bytes = decode_upload(file_data)
        processor = get_document_processor()
        documents, docling_docs = processor.process_uploaded_files([(filename, raw_bytes)])
        if not documents:
            return _failure(doc_id, "No text content extracted from document")

        total_pages = count_extracted_pages(documents)
        self.update_state(
            state="STARTED",
            meta={
                "progress": 45,
                "message": f"Extracted {total_pages} pages. Chunking...",
            },
        )

        vs_manager = VectorStoreManager()
        chunks = vs_manager.chunk_documents(documents)
        serialized_chunks = serialize_chunks(chunks, doc_id)

        self.update_state(
            state="STARTED",
            meta={
                "progress": 75,
                "message": f"Prepared {len(serialized_chunks)} chunks. Building structure...",
            },
        )

        doc_structures: dict[str, Any] = {}
        grouped = group_docling_docs(docling_docs)
        for base_name, batches in sorted(grouped.items()):
            visualizer = DocumentStructureVisualizer(batches)
            key = f"{base_name} [{doc_id[:8]}]"
            doc_structures[key] = {
                "filename": base_name,
                "doc_id": doc_id,
                **visualizer.export_full_structure(),
            }

        return {
            "success": True,
            "doc_id": doc_id,
            "chunks": serialized_chunks,
            "doc_structures": doc_structures,
            "available_documents": sorted(doc_structures.keys()),
            "stats": {
                "pages": total_pages,
                "chunks": len(serialized_chunks),
            },
        }
    except DocumentProcessingError as exc:
        logger.error(
            "document_processing_failed",
            error=str(exc),
            doc_id=doc_id,
            filename=filename,
        )
        return _failure(doc_id, str(exc))
    except Exception as exc:
        logger.error(
            "processing_task_failed",
            error=str(exc),
            doc_id=doc_id,
            filename=filename,
            exc_info=True,
        )
        return _failure(doc_id, f"Processing failed: {exc}")

"""Vector store management with deterministic IDs and session isolation."""
from __future__ import annotations

import re
import uuid
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .embeddings import GeminiEmbedder
from .logging_config import get_logger

logger = get_logger(__name__)

_SAFE_COLLECTION_RE = re.compile(r"[^a-zA-Z0-9_-]")


def build_chunk_id(doc_id: str, index: int) -> str:
    return f"{doc_id}:{index}"


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Convert metadata into Chroma-safe primitive values."""
    result: dict[str, Any] = {}
    for key, value in (metadata or {}).items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            result[str(key)] = value
        else:
            result[str(key)] = str(value)
    return result


class VectorStoreManager:
    """Chunking, embedding, and vector-store operations."""

    def __init__(self, embedder: Any | None = None) -> None:
        self._embedder = embedder
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=100,
            length_function=len,
        )

    @property
    def embedder(self) -> Any:
        # Lazily create the Gemini client so chunking/parsing never requires
        # API credentials (e.g. inside the parsing Celery worker).
        if self._embedder is None:
            self._embedder = GeminiEmbedder()
        return self._embedder

    def chunk_documents(self, documents: list[Document]) -> list[Document]:
        logger.info("chunking_documents", document_count=len(documents))
        chunks = self.text_splitter.split_documents(documents)
        chunks = [c for c in chunks if c.page_content and c.page_content.strip()]
        logger.info("chunks_created", chunk_count=len(chunks))
        return chunks

    def _collection_name(self, session_id: str | None) -> str:
        safe = _SAFE_COLLECTION_RE.sub("_", session_id or "default")[:40]
        return f"rag_{safe}_{uuid.uuid4().hex[:8]}"

    def create_vectorstore(self, chunks: list[Document], session_id: str | None = None) -> Chroma:
        logger.info("creating_vectorstore", chunk_count=len(chunks), session_id=session_id)
        vectorstore = Chroma(
            collection_name=self._collection_name(session_id),
            embedding_function=self.embedder,
        )
        if chunks:
            self.add_documents(vectorstore, chunks)
        logger.info("vectorstore_created", chunk_count=len(chunks))
        return vectorstore

    def add_documents(self, vectorstore: Chroma, chunks: list[Document]) -> None:
        """Idempotently add/replace chunks using deterministic doc-scoped IDs."""
        if not chunks:
            return

        # Group IDs per document so IDs never collide across documents.
        doc_ids: list[str] = []
        ids: list[str] = []
        counters: dict[str, int] = {}
        texts: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for chunk in chunks:
            metadata = dict(chunk.metadata or {})
            doc_id = str(metadata.get("doc_id") or metadata.get("filename") or "document")
            metadata["doc_id"] = doc_id
            index = counters.get(doc_id, 0)
            counters[doc_id] = index + 1
            if doc_id not in doc_ids:
                doc_ids.append(doc_id)
            ids.append(build_chunk_id(doc_id, index))
            texts.append(chunk.page_content)
            metadatas.append(sanitize_metadata(metadata))

        # Replacing a document must not leave stale chunks behind.
        for doc_id in doc_ids:
            self.delete_document(vectorstore, doc_id)

        vectorstore.add_texts(texts=texts, metadatas=metadatas, ids=ids)
        logger.info("vectorstore_documents_added", chunk_count=len(ids))

    def delete_document(self, vectorstore: Chroma, doc_id: str) -> int:
        """Delete all chunks belonging to ``doc_id`` using public APIs when possible."""
        deleted = 0
        try:
            existing = vectorstore.get(where={"doc_id": doc_id})
            existing_ids = existing.get("ids") or []
            if existing_ids:
                vectorstore.delete(ids=existing_ids)
                deleted = len(existing_ids)
            return deleted
        except AttributeError:
            pass
        except Exception as exc:
            logger.warning("vectorstore_get_failed", doc_id=doc_id, error=str(exc))
            return 0

        # Compatibility fallback for older LangChain Chroma wrappers.
        try:
            collection = getattr(vectorstore, "_collection", None)
            if collection is not None:
                collection.delete(where={"doc_id": doc_id})
        except Exception as exc:
            logger.warning("vectorstore_delete_failed", doc_id=doc_id, error=str(exc))
        return deleted

    def search_similar(
        self,
        vectorstore: Chroma,
        query: str,
        k: int = 8,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[Document]:
        try:
            if metadata_filter:
                return vectorstore.similarity_search(query, k=k, filter=metadata_filter)
            return vectorstore.similarity_search(query, k=k)
        except Exception as exc:
            logger.error("vectorstore_search_error", error=str(exc))
            return []

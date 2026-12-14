"""Session-scoped indexing operations decoupled from Reflex state."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from .agent import create_documentation_agent
from .logging_config import get_logger
from .pipeline import deserialize_chunks
from .session_registry import SessionRegistry, get_registry
from .tools import create_search_tool
from .vector_store import VectorStoreManager

logger = get_logger(__name__)


class SessionChangedError(RuntimeError):
    """Raised when a session is cleared while indexing is in flight."""


def index_chunks_for_session(
    session_id: str,
    chunks_data: Iterable[dict[str, Any]],
    registry: SessionRegistry | None = None,
    manager: VectorStoreManager | None = None,
    tool_factory: Callable[..., Any] = create_search_tool,
    agent_factory: Callable[..., Any] = create_documentation_agent,
    expected_generation: int | None = None,
) -> int:
    """Embed and index chunks for a session; create the agent only once.

    The agent/search tool holds a reference to the same vector store, so adding
    more documents does not require recreating the agent or its memory.
    """
    registry = registry or get_registry()
    chunk_docs = deserialize_chunks(chunks_data)
    if not chunk_docs:
        return 0

    lock = registry.lock(session_id)
    with lock:
        if (
            expected_generation is not None
            and registry.generation(session_id) != expected_generation
        ):
            raise SessionChangedError("Session was cleared during indexing")
        manager = manager or registry.get_value(session_id, "vector_store_manager")
        if manager is None:
            manager = VectorStoreManager()
            registry.set_value(session_id, "vector_store_manager", manager)

        vectorstore = registry.get_value(session_id, "vectorstore")
        if vectorstore is None:
            vectorstore = manager.create_vectorstore(chunk_docs, session_id=session_id)
        else:
            manager.add_documents(vectorstore, chunk_docs)
        registry.set_value(session_id, "vectorstore", vectorstore)

        if registry.get_value(session_id, "agent") is None:
            try:
                search_tool = tool_factory(vectorstore, lock=lock)
            except TypeError:
                search_tool = tool_factory(vectorstore)
            agent = agent_factory([search_tool])
            registry.set_value(session_id, "agent", agent)

    logger.info(
        "indexing_complete",
        session_id=session_id,
        chunk_count=len(chunk_docs),
    )
    return len(chunk_docs)


def delete_chunks_for_session(
    session_id: str,
    doc_ids: Iterable[str],
    registry: SessionRegistry | None = None,
    manager: VectorStoreManager | None = None,
) -> int:
    registry = registry or get_registry()
    vectorstore = registry.get_value(session_id, "vectorstore")
    if vectorstore is None:
        return 0
    manager = manager or registry.get_value(session_id, "vector_store_manager")
    if manager is None:
        manager = VectorStoreManager()
    deleted = 0
    with registry.lock(session_id):
        for doc_id in doc_ids:
            deleted += manager.delete_document(vectorstore, doc_id)
    return deleted

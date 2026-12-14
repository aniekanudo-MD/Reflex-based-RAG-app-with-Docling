"""Agent tools for document search and retrieval."""
from __future__ import annotations

import asyncio
from typing import Annotated

from langchain_core.tools import tool

from .logging_config import get_logger

logger = get_logger(__name__)


def create_search_tool(vectorstore, k: int = 8, lock=None):
    """Create an async, non-blocking search tool bound to a vector store."""

    @tool
    async def search_documents(
        query: Annotated[str, "The search query or question about the documents"],
    ) -> str:
        """Search the uploaded documents for relevant information.

        Use this tool when you need to find specific information from the
        uploaded documents.
        """
        def _search():
            if lock is None:
                return vectorstore.similarity_search(query, k=k)
            with lock:
                return vectorstore.similarity_search(query, k=k)

        try:
            results = await asyncio.to_thread(_search)
            if not results:
                return "No relevant information found in the documents for this query."

            context_parts = []
            for index, doc in enumerate(results, 1):
                metadata = getattr(doc, "metadata", {}) or {}
                source = metadata.get("filename", metadata.get("source", "Unknown source"))
                page = metadata.get("page", "Unknown Page")
                content = str(getattr(doc, "page_content", "")).strip()
                context_parts.append(
                    f"[Source {index}: {source} (Page {page})]\n"
                    f"Content: {content}\n"
                )
            return "\n---\n".join(context_parts)
        except Exception as exc:
            logger.error("search_tool_error", error=str(exc))
            return f"Error searching documents: {exc}"

    return search_documents

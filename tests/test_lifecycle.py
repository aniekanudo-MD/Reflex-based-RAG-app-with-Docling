import base64
import json
from types import SimpleNamespace

from langchain_core.documents import Document

from RAG_app.core import celery_tasks
from RAG_app.core.indexing import delete_chunks_for_session, index_chunks_for_session
from RAG_app.core.pipeline import deserialize_chunks
from RAG_app.core.session_registry import SessionRegistry
from RAG_app.core.tools import create_search_tool
from RAG_app.core.vector_store import VectorStoreManager


class FakeEmbedder:
    def embed_documents(self, texts):
        return [[float(i + 1), float(len(t) or 1)] for i, t in enumerate(texts)]

    def embed_query(self, text):
        return [1.0, float(len(text) or 1)]


class FakeProcessor:
    def process_uploaded_files(self, file_data):
        return (
            [
                Document(
                    page_content="RAG pipelines parse documents before indexing them.",
                    metadata={
                        "filename": "guide.pdf",
                        "source": "guide.pdf",
                        "page": 2,
                        "total_pages": 5,
                    },
                )
            ],
            [
                {
                    "filename": "guide.pdf (Pages 1-5)",
                    "doc": SimpleNamespace(
                        pages={1: object(), 2: object(), 3: object(), 4: object(), 5: object()},
                        texts=[],
                        tables=[],
                        pictures=[],
                    ),
                    "page_offset": 0,
                }
            ],
        )


async def test_full_core_lifecycle_parse_index_search_delete(monkeypatch):
    registry = SessionRegistry(ttl_seconds=60)
    sid = registry.create_session()
    manager = VectorStoreManager(embedder=FakeEmbedder())

    # 1. Parse/chunk task returns JSON-safe payload.
    monkeypatch.setattr(celery_tasks.process_document_task, "update_state", lambda *a, **k: None)
    monkeypatch.setattr(celery_tasks, "get_document_processor", lambda: FakeProcessor())
    payload = base64.b64encode(b"%PDF-1.4\ncontent").decode()
    task_result = celery_tasks.process_document_task.run(payload, "guide.pdf", "doc-guide")
    json.dumps(task_result)
    assert task_result["success"] is True
    assert task_result["stats"] == {"pages": 5, "chunks": 1}

    # 2. Index into the session vector store and create agent once.
    agent_calls = []
    index_chunks_for_session(
        sid,
        task_result["chunks"],
        registry=registry,
        manager=manager,
        agent_factory=lambda tools: agent_calls.append(tools) or object(),
    )
    assert len(agent_calls) == 1
    vs = registry.get_value(sid, "vectorstore")
    assert vs is not None
    assert len(deserialize_chunks(task_result["chunks"])) == 1

    # 3. Search tool returns cited document content.
    tool = create_search_tool(vs)
    output = await tool.ainvoke({"query": "parse documents"})
    assert "guide.pdf" in output
    assert "(Page 2)" in output

    # 4. Delete removes only that document's chunks.
    delete_chunks_for_session(sid, ["doc-guide"], registry=registry, manager=manager)
    assert vs.get()["ids"] == []
    assert vs.get()["documents"] == []

    # 5. Clearing session deletes collection and removes session data.
    registry.clear(sid)
    assert registry.get(sid) == {}

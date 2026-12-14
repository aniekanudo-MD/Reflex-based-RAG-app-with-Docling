from langchain_core.documents import Document

from RAG_app.core.vector_store import (
    VectorStoreManager,
    build_chunk_id,
    sanitize_metadata,
)


class FakeEmbedder:
    def embed_documents(self, texts):
        return [[float(i + 1), float(len(t))] for i, t in enumerate(texts)]

    def embed_query(self, text):
        return [1.0, float(len(text))]


def test_build_chunk_id_is_deterministic_and_doc_scoped():
    assert build_chunk_id("doc-a", 0) == "doc-a:0"
    assert build_chunk_id("doc-a", 1) == "doc-a:1"
    assert build_chunk_id("doc-b", 0) == "doc-b:0"
    assert build_chunk_id("doc-a", 0) != build_chunk_id("doc-b", 0)


def test_sanitize_metadata_drops_none_and_stringifies_objects():
    meta = {
        "filename": "a.pdf",
        "page": 2,
        "none_value": None,
        "nested": {"x": 1},
        "flag": True,
        "score": 1.5,
    }
    result = sanitize_metadata(meta)
    assert result["filename"] == "a.pdf"
    assert result["page"] == 2
    assert "none_value" not in result
    assert result["nested"] == "{'x': 1}"
    assert result["flag"] is True
    assert result["score"] == 1.5


def test_incremental_add_does_not_collide_with_previous_doc_ids():
    manager = VectorStoreManager(embedder=FakeEmbedder())
    chunks_a = [
        Document(page_content="alpha one", metadata={"doc_id": "doc-a", "filename": "a.pdf", "page": 1}),
        Document(page_content="alpha two", metadata={"doc_id": "doc-a", "filename": "a.pdf", "page": 2}),
    ]
    chunks_b = [
        Document(page_content="beta one", metadata={"doc_id": "doc-b", "filename": "b.pdf", "page": 1}),
    ]

    vs = manager.create_vectorstore(chunks_a, session_id="session-1")
    ids_after_a = set(vs.get()["ids"])
    assert ids_after_a == {"doc-a:0", "doc-a:1"}

    manager.add_documents(vs, chunks_b)
    ids_after_b = set(vs.get()["ids"])
    assert ids_after_b == {"doc-a:0", "doc-a:1", "doc-b:0"}
    assert len(vs.get()["documents"]) == 3

    # Re-adding the same doc replaces its chunks idempotently (no duplicate ids).
    manager.add_documents(vs, chunks_a)
    all_data = vs.get()
    assert len(all_data["ids"]) == len(set(all_data["ids"]))
    assert set(all_data["ids"]) == {"doc-a:0", "doc-a:1", "doc-b:0"}


def test_delete_document_only_removes_matching_chunks():
    manager = VectorStoreManager(embedder=FakeEmbedder())
    chunks = [
        Document(page_content="a1", metadata={"doc_id": "doc-a", "filename": "a.pdf", "page": 1}),
        Document(page_content="a2", metadata={"doc_id": "doc-a", "filename": "a.pdf", "page": 2}),
        Document(page_content="b1", metadata={"doc_id": "doc-b", "filename": "b.pdf", "page": 1}),
    ]
    vs = manager.create_vectorstore(chunks, session_id="session-2")
    manager.delete_document(vs, "doc-a")
    data = vs.get()
    assert set(data["ids"]) == {"doc-b:0"}
    assert data["documents"] == ["b1"]


def test_unique_collections_per_session_do_not_leak():
    manager = VectorStoreManager(embedder=FakeEmbedder())
    chunks_a = [Document(page_content="secret a", metadata={"doc_id": "da", "filename": "a.pdf", "page": 1})]
    chunks_b = [Document(page_content="secret b", metadata={"doc_id": "db", "filename": "b.pdf", "page": 1})]
    vs_a = manager.create_vectorstore(chunks_a, session_id="session-a")
    vs_b = manager.create_vectorstore(chunks_b, session_id="session-b")

    assert vs_a._collection.name != vs_b._collection.name
    results_a = vs_a.similarity_search("secret", k=5)
    results_b = vs_b.similarity_search("secret", k=5)
    assert [d.page_content for d in results_a] == ["secret a"]
    assert [d.page_content for d in results_b] == ["secret b"]

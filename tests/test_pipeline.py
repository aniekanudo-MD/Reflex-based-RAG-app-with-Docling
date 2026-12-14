import base64

from langchain_core.documents import Document

from RAG_app.core.document_processor import count_extracted_pages
from RAG_app.core.pipeline import (
    decode_upload,
    deserialize_chunks,
    encode_upload,
    group_docling_docs,
    interpret_task_snapshot,
    new_document,
    serialize_chunks,
    update_document_stats,
)


def test_upload_encoding_roundtrip_is_json_safe():
    payload = encode_upload(b"%PDF-1.4\x00\xffdata")
    assert isinstance(payload, str)
    assert base64.b64decode(payload) == b"%PDF-1.4\x00\xffdata"
    assert decode_upload(payload) == b"%PDF-1.4\x00\xffdata"


def test_document_stats_use_completed_values_only():
    docs = [
        new_document(doc_id="a", filename="a.pdf", size_mb=1.234, status="completed", pages=3, chunks=5),
        new_document(doc_id="b", filename="b.pdf", size_mb=2.0, status="uploaded"),
    ]
    stats = update_document_stats(docs)
    assert stats["total_files"] == 2
    assert stats["total_size_mb"] == 3.23
    assert stats["total_pages"] == 3
    assert stats["vector_count"] == 5


def test_serialize_and_deserialize_chunks_attach_doc_id():
    chunks = [Document(page_content="hello", metadata={"filename": "a.pdf", "page": 1})]
    serialized = serialize_chunks(chunks, "doc-1")
    assert serialized[0]["metadata"]["doc_id"] == "doc-1"
    restored = deserialize_chunks(serialized)
    assert restored[0].page_content == "hello"
    assert restored[0].metadata["doc_id"] == "doc-1"


def test_interpret_task_snapshot_progress_and_failure():
    wait = interpret_task_snapshot("PENDING")
    assert wait["action"] == "wait"

    started = interpret_task_snapshot(
        "STARTED", {"progress": 45, "message": "Chunking"}
    )
    assert started == {"action": "progress", "progress": 45, "message": "Chunking"}

    failed = interpret_task_snapshot("SUCCESS", result={"success": False, "error": "bad pdf"})
    assert failed == {"action": "error", "error_message": "bad pdf"}

    exception = interpret_task_snapshot(
        "FAILURE", result=ValueError("Exception(something broke)")
    )
    assert exception["action"] == "error"
    assert "something broke" in exception["error_message"]


def test_interpret_task_snapshot_success_payload():
    snapshot = interpret_task_snapshot(
        "SUCCESS",
        result={
            "success": True,
            "chunks": [{"page_content": "x", "metadata": {"doc_id": "d"}}],
            "doc_structures": {"a.pdf": {"summary": {}}},
            "available_documents": ["a.pdf"],
            "stats": {"pages": 4, "chunks": 1},
        },
    )
    assert snapshot["action"] == "complete"
    assert snapshot["pages"] == 4
    assert snapshot["chunks"] == 1
    assert snapshot["available_documents"] == ["a.pdf"]


def test_count_extracted_pages_does_not_multiply_pages():
    docs = [
        Document(page_content=f"page {i}", metadata={"filename": "a.pdf", "page": i, "total_pages": 10})
        for i in range(1, 11)
    ]
    assert count_extracted_pages(docs) == 10
    fallback = [Document(page_content="x", metadata={"filename": "a", "page": 1})]
    assert count_extracted_pages(fallback) == 1


def test_group_docling_docs_strips_only_real_batch_suffix():
    batches = [
        {"filename": "report.pdf (Pages 1-50)"},
        {"filename": "report.pdf (Pages 51-80)"},
        {"filename": "Notes (Pages 3).pdf (Pages 1-5)"},
    ]
    grouped = group_docling_docs(batches)
    assert sorted(grouped.keys()) == ["Notes (Pages 3).pdf", "report.pdf"]
    assert len(grouped["report.pdf"]) == 2


def test_interpret_task_snapshot_handles_malformed_stats_and_collections():
    snapshot = interpret_task_snapshot(
        "SUCCESS",
        result={
            "success": True,
            "stats": "not-a-dict",
            "chunks": "not-a-list",
            "doc_structures": [],
            "available_documents": "nope",
        },
    )
    assert snapshot["action"] == "complete"
    assert snapshot["pages"] == 0
    assert snapshot["chunks"] == 0
    assert snapshot["chunks_data"] == []
    assert snapshot["doc_structures"] == {}
    assert snapshot["available_documents"] == []

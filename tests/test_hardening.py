from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from pypdf import PdfWriter

from RAG_app.core.citations import filter_citations
from RAG_app.core.document_processor import DocumentProcessingError, DocumentProcessor
from RAG_app.core.indexing import SessionChangedError, index_chunks_for_session
from RAG_app.core.session_registry import SessionRegistry
from RAG_app.core.structure import DocumentStructureVisualizer
from RAG_app.core.validation import UploadValidationError, validate_upload
from RAG_app.core.vector_store import VectorStoreManager


def test_chat_markdown_disables_raw_html():
    source = (
        __import__("pathlib").Path("RAG_app/components/chat.py").read_text()
    )
    assert "use_raw=False" in source


def test_filter_citations_rejects_unknown_or_out_of_range_sources():
    allowed = {"Book.pdf": 10, "Guide.docx": 3}
    citations = [
        {"filename": "Book.pdf", "page": 2, "label": "Book.pdf (Page 2)"},
        {"filename": "Payroll.pdf", "page": 1, "label": "Payroll.pdf (Page 1)"},
        {"filename": "Guide.docx", "page": 99, "label": "Guide.docx (Page 99)"},
    ]
    assert filter_citations(citations, allowed) == [citations[0]]


def test_ooxml_container_is_validated(tmp_path):
    import zipfile

    from RAG_app.core.config import Settings

    settings = Settings(max_upload_bytes=10_000_000)
    valid = BytesIO()
    with zipfile.ZipFile(valid, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    name, data = validate_upload(
        "doc.docx", valid.getvalue(), settings
    )
    assert name == "doc.docx"
    assert data

    broken = BytesIO()
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    with pytest.raises(UploadValidationError):
        validate_upload("broken.docx", broken.getvalue(), settings)

    with pytest.raises(UploadValidationError):
        validate_upload("x.html", b"<a href='file:///etc/passwd'>x</a>", settings)


def test_partial_pdf_batch_fails_instead_of_reporting_success():
    writer = PdfWriter()
    for _ in range(5):
        writer.add_blank_page(width=100, height=100)
    stream = BytesIO()
    writer.write(stream)

    class FlakyConverter:
        calls = 0

        def convert(self, source):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError("batch exploded")
            return SimpleNamespace(
                document=SimpleNamespace(
                    texts=[
                        SimpleNamespace(
                            label="text",
                            text="content",
                            prov=[SimpleNamespace(page_no=1)],
                        )
                    ]
                )
            )

    processor = DocumentProcessor(converter=FlakyConverter())
    processor.PDF_BATCH_SIZE = 2
    with pytest.raises(DocumentProcessingError, match="incomplete"):
        processor._process_pdf("a.pdf", stream.getvalue())


def test_delete_failure_aborts_replacement_instead_of_silent_corruption():
    manager = VectorStoreManager(embedder=object())

    class BrokenVectorStore:
        def get(self, **_kwargs):
            raise RuntimeError("chroma down")

        def delete(self, **_kwargs):
            raise AssertionError("must not delete after lookup failure")

    with pytest.raises(RuntimeError, match="chroma down"):
        manager.add_documents(
            BrokenVectorStore(),
            [Document(page_content="x", metadata={"doc_id": "doc-a"})],
        )


def test_indexing_rejects_cleared_generation():
    registry = SessionRegistry(ttl_seconds=60)
    sid = registry.create_session()
    generation = registry.generation(sid)
    registry.clear(sid)
    with pytest.raises(SessionChangedError):
        index_chunks_for_session(
            sid,
            [{"page_content": "x", "metadata": {"doc_id": "d"}}],
            registry=registry,
            expected_generation=generation,
        )
    assert registry.get_value(sid, "vectorstore") is None


def test_purge_skips_active_work():
    now = [0.0]
    registry = SessionRegistry(ttl_seconds=10, clock=lambda: now[0])
    sid = registry.create_session()
    registry.set_value(sid, "active_work", True)
    now[0] = 20.0
    assert registry.purge_expired() == 0
    registry.set_value(sid, "active_work", False)
    now[0] = 35.0
    assert registry.purge_expired() == 1


def test_caption_receives_doc_argument():
    class CaptionItem:
        prov = []

        def caption_text(self, doc):
            assert doc == "DOC"
            return "Real caption"

    vis = DocumentStructureVisualizer([])
    assert vis._get_caption(CaptionItem(), "DOC") == "Real caption"


def test_stats_ignore_non_completed_documents():
    from RAG_app.core.pipeline import new_document, update_document_stats

    docs = [
        new_document(doc_id="a", status="completed", pages=3, chunks=4),
        new_document(doc_id="b", status="error", pages=120, chunks=99),
        new_document(doc_id="c", status="stopped", pages=10, chunks=8),
    ]
    stats = update_document_stats(docs)
    assert stats["total_pages"] == 3
    assert stats["vector_count"] == 4


def test_signed_asset_urls_expire_and_reject_tampering():
    from RAG_app.core.assets import sign_asset_query, verify_asset_signature

    query = sign_asset_query("asset123", ttl_seconds=60, secret="test-secret", now=1000.0)
    params = dict(part.split("=", 1) for part in query.split("&"))
    expires = params["expires"]
    signature = params["signature"]

    assert verify_asset_signature("asset123", expires, signature, secret="test-secret", now=1010.0)
    assert not verify_asset_signature("asset123", expires, signature, secret="test-secret", now=2000.0)
    assert not verify_asset_signature("other", expires, signature, secret="test-secret", now=1010.0)
    assert not verify_asset_signature("asset123", expires, "bad", secret="test-secret", now=1010.0)
    assert not verify_asset_signature("asset123", None, None, secret="test-secret", now=1010.0)

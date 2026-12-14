import base64
import json
from types import SimpleNamespace

from RAG_app.core import celery_tasks
from RAG_app.core.document_processor import DocumentProcessingError


class FakeProc:
    def __init__(self, docs=None, structures=None, error=None):
        self.docs = docs or []
        self.structures = structures or []
        self.error = error

    def process_uploaded_files(self, file_data):
        if self.error:
            raise self.error
        return self.docs, self.structures


def _fake_doc(text="hello", page=1, total_pages=3, filename="a.pdf"):
    doc = SimpleNamespace(
        page_content=text,
        metadata={"filename": filename, "source": filename, "page": page, "total_pages": total_pages},
    )
    return doc


def _fake_docling(page_count=3):
    return SimpleNamespace(
        pages={i: object() for i in range(1, page_count + 1)},
        texts=[],
        tables=[],
        pictures=[],
    )


def _run_task(monkeypatch, payload, filename="a.pdf", doc_id="doc-1"):
    monkeypatch.setattr(celery_tasks.process_document_task, "update_state", lambda *a, **k: None)
    return celery_tasks.process_document_task.run(payload, filename, doc_id)


def test_task_returns_json_safe_success_with_correct_page_count(monkeypatch):
    fake_processor = FakeProc(
        docs=[_fake_doc(total_pages=3)],
        structures=[
            {
                "filename": "a.pdf (Pages 1-3)",
                "doc": _fake_docling(3),
                "page_offset": 0,
            }
        ],
    )
    monkeypatch.setattr(celery_tasks, "get_document_processor", lambda: fake_processor)
    payload = base64.b64encode(b"%PDF-1.4\ncontent").decode()

    result = _run_task(monkeypatch, payload)

    assert result["success"] is True
    assert result["stats"] == {"pages": 3, "chunks": 1}
    assert result["chunks"][0]["metadata"]["doc_id"] == "doc-1"
    assert "a.pdf [doc-1]" in result["doc_structures"]
    assert result["doc_structures"]["a.pdf [doc-1]"]["doc_id"] == "doc-1"
    # Must be JSON serializable for the Celery JSON backend.
    json.dumps(result)


def test_task_returns_plain_failure_dict_on_processing_error(monkeypatch):
    fake_processor = FakeProc(error=DocumentProcessingError("invalid pdf"))
    monkeypatch.setattr(celery_tasks, "get_document_processor", lambda: fake_processor)
    payload = base64.b64encode(b"%PDF-1.4").decode()

    result = _run_task(monkeypatch, payload)

    assert result["success"] is False
    assert "invalid pdf" in result["error"]
    json.dumps(result)


def test_task_handles_bad_base64_without_raising(monkeypatch):
    result = _run_task(monkeypatch, "not-valid-base64!!")
    assert result["success"] is False
    assert result["error"]
    json.dumps(result)

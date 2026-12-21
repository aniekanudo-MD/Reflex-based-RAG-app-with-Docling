import asyncio
import threading
from types import SimpleNamespace

import pytest

from RAG_app.core.session_registry import reset_registry
from RAG_app.state.base_state import BaseState
from RAG_app.state.chat_state import ChatState
from RAG_app.state.upload_state import DocumentItem, UploadState


@pytest.fixture
def registry():
    reg = reset_registry(ttl_seconds=60)
    return reg


def make_state(cls):
    parent = BaseState(_reflex_internal_init=True)
    parent.session_id = "state-test-session"
    state = cls(parent_state=parent, _reflex_internal_init=True)
    return state


async def test_handle_upload_stages_session_scoped_bytes(registry):
    state = make_state(UploadState)

    class FakeFile:
        filename = "../report.pdf"

        async def read(self):
            return b"%PDF-1.4\ncontent"

    await UploadState.handle_upload.fn(state, [FakeFile()])
    assert len(state.documents) == 1
    assert state.documents[0].filename == "report.pdf"
    assert state.documents[0].status == "uploaded"
    assert registry.get_value(state.session_id, "uploads")[state.documents[0].doc_id] == (
        b"%PDF-1.4\ncontent"
    )


async def test_poll_transition_sets_indexing_then_completed_only_after_index(
    registry, monkeypatch
):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="processing", task_id="t1")
    ]
    indexed = []

    monkeypatch.setattr(
        "RAG_app.state.upload_state._fetch_task_snapshots",
        lambda task_ids: {
            "t1": {
                "state": "SUCCESS",
                "info": None,
                "result": {
                    "success": True,
                    "stats": {"pages": 4, "chunks": 2},
                    "chunks": [
                        {"page_content": "a", "metadata": {"doc_id": "doc-1"}},
                        {"page_content": "b", "metadata": {"doc_id": "doc-1"}},
                    ],
                    "doc_structures": {
                        "a.pdf [doc-1]": {"summary": {}, "doc_id": "doc-1"}
                    },
                    "available_documents": ["a.pdf [doc-1]"],
                },
            }
        },
    )

    def fake_index(session_id, chunks, **kwargs):
        assert state.documents[0].status == "indexing"
        indexed.append((session_id, len(chunks)))
        return len(chunks)

    monkeypatch.setattr(
        "RAG_app.state.upload_state.index_chunks_for_session", fake_index
    )

    did_work = await state._poll_once()

    assert did_work is True
    assert indexed == [("state-test-session", 2)]
    assert state.documents[0].status == "completed"
    assert state.documents[0].pages == 4
    assert state.documents[0].chunks == 2
    assert "a.pdf [doc-1]" in registry.get_value(state.session_id, "doc_structures")


async def test_poll_failure_surfaces_error(registry, monkeypatch):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="processing", task_id="t1")
    ]
    monkeypatch.setattr(
        "RAG_app.state.upload_state._fetch_task_snapshots",
        lambda task_ids: {
            "t1": {
                "state": "SUCCESS",
                "info": None,
                "result": {"success": False, "error": "bad pdf"},
            }
        },
    )
    await state._poll_once()
    assert state.documents[0].status == "error"
    assert state.documents[0].error_message == "bad pdf"


async def test_clear_document_removes_upload_chunks_and_structure(registry, monkeypatch):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="completed", task_id="t1"),
        DocumentItem(doc_id="doc-2", filename="b.pdf", status="completed", task_id="t2"),
    ]
    registry.set_value(state.session_id, "uploads", {"doc-1": b"bytes", "doc-2": b"bytes2"})
    registry.set_value(
        state.session_id,
        "doc_structures",
        {"a.pdf [doc-1]": {"doc_id": "doc-1"}, "b.pdf [doc-2]": {"doc_id": "doc-2"}},
    )
    deleted = []
    monkeypatch.setattr(
        "RAG_app.state.upload_state.delete_chunks_for_session",
        lambda session_id, doc_ids, registry=None: deleted.extend(doc_ids) or 1,
    )

    await UploadState.clear_document.fn(state, "doc-1")

    assert [d.doc_id for d in state.documents] == ["doc-2"]
    assert registry.get_value(state.session_id, "uploads") == {"doc-2": b"bytes2"}
    assert deleted == ["doc-1"]
    structures = registry.get_value(state.session_id, "doc_structures")
    assert structures is None or "a.pdf [doc-1]" not in structures
    assert "b.pdf [doc-2]" in structs_or_empty(structures)


def structs_or_empty(value):
    return value or {}


async def test_chat_streaming_adds_citations(registry):
    state = make_state(ChatState)
    state.current_question = "What does it say?"

    class FakeAgent:
        async def astream(self, payload, config, stream_mode):
            yield (
                SimpleNamespace(content="It says hello. Source: a.pdf (Page 2)"),
                {"langgraph_node": "agent"},
            )

    registry.set_value(state.session_id, "agent", FakeAgent())
    registry.set_value(
        state.session_id,
        "doc_structures",
        {"a.pdf [doc-1]": {"filename": "a.pdf", "summary": {"num_pages": 5}}},
    )
    await ChatState.process_question.fn(state)

    assert state.is_streaming is False
    assert state.chat_history[-2].role == "user"
    assert "hello" in state.chat_history[-1].content
    assert state.chat_history[-1].citations[0].filename == "a.pdf"
    assert state.chat_history[-1].citations[0].page == 2


async def test_chat_cancel_path(registry):
    state = make_state(ChatState)
    state.current_question = "Question"
    registry.set_value(state.session_id, "chat_cancel", True)

    class FakeAgent:
        async def astream(self, payload, config, stream_mode):
            registry.set_value("state-test-session", "chat_cancel", True)
            yield (SimpleNamespace(content="partial"), {"langgraph_node": "agent"})
            yield (SimpleNamespace(content="more"), {"langgraph_node": "agent"})

    registry.set_value(state.session_id, "agent", FakeAgent())
    await ChatState.process_question.fn(state)
    assert state.is_streaming is False
    assert state.chat_history[-1].content == "partial"


async def test_clear_all_then_rearm_polling_works(registry):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="completed", task_id="t1")
    ]
    registry.update_values(
        state.session_id, {"polling": True, "poll_token": "old-token"}
    )
    await UploadState.clear_all_documents.fn(state)
    assert registry.get_value(state.session_id, "poll_token") is None
    assert not registry.get_value(state.session_id, "polling", False)
    event = state._arm_polling()
    assert event is not None
    assert registry.get_value(state.session_id, "polling") is True
    assert registry.get_value(state.session_id, "poll_token")


async def test_process_document_runs_celery_off_event_loop(registry, monkeypatch):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="uploaded")
    ]
    registry.set_value(state.session_id, "uploads", {"doc-1": b"%PDF-1.4"})
    seen_threads = []

    def fake_apply_async(*args, **kwargs):
        seen_threads.append(threading.current_thread())
        return SimpleNamespace(id="task-1")

    monkeypatch.setattr(
        "RAG_app.state.upload_state.process_document_task.apply_async",
        fake_apply_async,
    )
    event = await UploadState.process_document.fn(state, "doc-1")
    assert event is not None
    assert seen_threads and seen_threads[0] is not threading.main_thread()
    assert state.documents[0].status == "queued"
    assert state.documents[0].task_id == "task-1"


async def test_broker_failure_eventually_surfaces_error(registry, monkeypatch):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="queued", task_id="t1")
    ]
    monkeypatch.setattr(
        "RAG_app.state.upload_state._fetch_task_snapshots",
        lambda task_ids: {"t1": {"state": "PENDING", "error": "redis refused"}},
    )
    for _ in range(3):
        await state._poll_once()
    assert state.documents[0].status == "error"
    assert "Background worker unavailable" in state.documents[0].error_message
    assert state.broker_degraded is True


async def test_clear_during_indexing_discards_late_writes(registry, monkeypatch):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="processing", task_id="t1")
    ]
    monkeypatch.setattr(
        "RAG_app.state.upload_state._fetch_task_snapshots",
        lambda task_ids: {
            "t1": {
                "state": "SUCCESS",
                "info": None,
                "result": {
                    "success": True,
                    "stats": {"pages": 1, "chunks": 1},
                    "chunks": [{"page_content": "a", "metadata": {"doc_id": "doc-1"}}],
                    "doc_structures": {
                        "a.pdf [doc-1]": {"doc_id": "doc-1", "summary": {}}
                    },
                    "available_documents": ["a.pdf [doc-1]"],
                },
            }
        },
    )

    def fake_index(session_id, chunks, **kwargs):
        registry.bump_generation(session_id)
        raise __import__(
            "RAG_app.core.indexing", fromlist=["SessionChangedError"]
        ).SessionChangedError("cleared")

    monkeypatch.setattr(
        "RAG_app.state.upload_state.index_chunks_for_session", fake_index
    )
    await state._poll_once()
    assert state.documents[0].status == "error"
    assert registry.get_value(state.session_id, "doc_structures") is None


def test_arm_polling_always_supersedes_old_generation(registry):
    state = make_state(UploadState)
    registry.update_values(
        state.session_id, {"polling": True, "poll_token": "old"}
    )
    event = state._arm_polling()
    assert event is not None
    assert registry.get_value(state.session_id, "poll_token") != "old"
    assert registry.get_value(state.session_id, "polling") is True


async def test_retry_rejects_in_flight_document(registry):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="processing", task_id="t1")
    ]
    event = await UploadState.retry_document.fn(state, "doc-1")
    assert event is None
    assert state.documents[0].status == "processing"


async def test_chat_cancel_works_before_first_token(registry):
    state = make_state(ChatState)
    state.current_question = "Stalled question"

    class StalledAgent:
        async def astream(self, payload, config, stream_mode):
            registry.set_value("state-test-session", "chat_cancel", True)
            await asyncio.sleep(5)
            yield (SimpleNamespace(content="late"), {"langgraph_node": "agent"})

    registry.set_value(state.session_id, "agent", StalledAgent())
    await asyncio.wait_for(ChatState.process_question.fn(state), timeout=2.0)
    assert state.is_streaming is False
    assert "Generation stopped" in state.chat_history[-1].content


async def test_process_all_returns_none_when_nothing_uploaded(registry):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="doc-1", filename="a.pdf", status="completed")
    ]
    assert await UploadState.process_all_documents.fn(state) is None


async def test_upload_state_pending_and_completed_counts(registry):
    state = make_state(UploadState)
    state.documents = [
        DocumentItem(doc_id="1", filename="a.pdf", status="uploaded"),
        DocumentItem(doc_id="2", filename="b.pdf", status="error"),
        DocumentItem(doc_id="3", filename="c.pdf", status="stopped"),
        DocumentItem(doc_id="4", filename="d.pdf", status="completed"),
        DocumentItem(doc_id="5", filename="e.pdf", status="processing"),
    ]
    assert state.pending_document_count == 3
    assert state.has_pending_documents is True
    assert state.completed_document_count == 1
    assert state.has_completed_documents is True


def test_chat_state_key_down_and_confirm_clear(registry):
    state = make_state(ChatState)
    state.current_question = "Hello"
    assert state.cannot_send is False
    # Shift+Enter should not submit
    assert ChatState.handle_key_down.fn(state, "Enter", {"shift_key": True}) is None
    # Plain Enter submits
    assert ChatState.handle_key_down.fn(state, "Enter", {"shift_key": False}) is not None

    state.current_question = "   "
    assert state.cannot_send is True
    assert ChatState.handle_key_down.fn(state, "Enter", {"shift_key": False}) is None

    # Starter prompt without an agent returns a toast event without polluting chat_history
    toast_event = ChatState.ask_starter_prompt.fn(state, "Summarize key takeaways")
    assert toast_event is not None
    assert state.chat_history == []

    ChatState.request_clear_history.fn(state)
    assert state.confirm_clear is True
    ChatState.cancel_clear_history.fn(state)
    assert state.confirm_clear is False


async def test_structure_state_labels_citation_and_content_types(registry):
    from RAG_app.state.structure_state import StructureState

    state = make_state(StructureState)
    registry.set_value(
        state.session_id,
        "doc_structures",
        {
            "report.pdf [doc-1]": {
                "doc_id": "doc-1",
                "filename": "report.pdf",
                "summary": {
                    "num_pages": 5,
                    "num_texts": 10,
                    "num_tables": 1,
                    "num_pictures": 1,
                    "text_types": {"section_header": 3, "list_item": 7},
                },
            },
            "report.pdf [doc-2]": {
                "doc_id": "doc-2",
                "filename": "report.pdf",
                "summary": {"num_pages": 2},
            },
        },
    )

    await StructureState.open_citation.fn(state, "report.pdf")
    assert state.active_tab == "structure"
    assert state.selected_document == "report.pdf [doc-1]"
    assert state.available_document_labels == ["report.pdf", "report.pdf (2)"]

    await StructureState.load_document_structure.fn(state)
    labels = [item.label for item in state.content_type_items]
    assert labels == ["List Item", "Section Header"]

    StructureState.open_lightbox.fn(state, "/api/assets/1", "Figure 1", "A chart")
    assert state.lightbox_open is True
    assert state.lightbox_title == "Figure 1"
    StructureState.set_lightbox_open.fn(state, False)
    assert state.lightbox_open is False

    from RAG_app.state.structure_state import HierarchyItem

    state.current_hierarchy = [
        HierarchyItem(text="Introduction", level=1, page_str="p. 1"),
        HierarchyItem(text="Model Architecture", level=2, page_str="p. 2"),
        HierarchyItem(text="Appendix A", level=3, page_str="p. 9"),
    ]
    assert len(state.filtered_hierarchy) == 3
    StructureState.set_hierarchy_filter.fn(state, "arch")
    assert [item.text for item in state.filtered_hierarchy] == ["Model Architecture"]
    StructureState.select_document.fn(state, "report.pdf [doc-2]")
    assert state.hierarchy_filter == ""


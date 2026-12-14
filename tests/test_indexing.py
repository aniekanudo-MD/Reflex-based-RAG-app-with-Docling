from RAG_app.core.indexing import delete_chunks_for_session, index_chunks_for_session
from RAG_app.core.session_registry import SessionRegistry


class FakeVectorStore:
    def __init__(self, session_id):
        self.session_id = session_id
        self.added = []
        self.deleted = []

    def delete_collection(self):
        pass


class FakeManager:
    def __init__(self):
        self.created = 0
        self.vectors = {}

    def create_vectorstore(self, chunks, session_id=None):
        self.created += 1
        vs = FakeVectorStore(session_id)
        vs.added.extend(chunks)
        self.vectors[session_id] = vs
        return vs

    def add_documents(self, vectorstore, chunks):
        vectorstore.added.extend(chunks)

    def delete_document(self, vectorstore, doc_id):
        vectorstore.deleted.append(doc_id)
        return 1


def chunk(doc_id, text="hello"):
    return {"page_content": text, "metadata": {"doc_id": doc_id, "filename": f"{doc_id}.pdf"}}


def test_index_creates_agent_only_once_and_keeps_same_instance():
    registry = SessionRegistry(ttl_seconds=60)
    sid = registry.create_session()
    manager = FakeManager()
    agent_calls = []
    tool_calls = []

    def tool_factory(vs):
        tool_calls.append(vs)
        return "search-tool"

    def agent_factory(tools):
        agent_calls.append(tools)
        return object()

    index_chunks_for_session(
        sid,
        [chunk("a")],
        registry=registry,
        manager=manager,
        tool_factory=tool_factory,
        agent_factory=agent_factory,
    )
    first_agent = registry.get_value(sid, "agent")
    index_chunks_for_session(
        sid,
        [chunk("b")],
        registry=registry,
        manager=manager,
        tool_factory=tool_factory,
        agent_factory=agent_factory,
    )

    assert manager.created == 1
    assert len(agent_calls) == 1
    assert len(tool_calls) == 1
    assert registry.get_value(sid, "agent") is first_agent
    assert len(registry.get_value(sid, "vectorstore").added) == 2


def test_delete_chunks_for_session_uses_manager():
    registry = SessionRegistry(ttl_seconds=60)
    sid = registry.create_session()
    manager = FakeManager()
    vs = FakeVectorStore(sid)
    registry.set_value(sid, "vectorstore", vs)
    registry.set_value(sid, "vector_store_manager", manager)

    assert delete_chunks_for_session(sid, ["d1", "d2"], registry=registry) == 2
    assert vs.deleted == ["d1", "d2"]

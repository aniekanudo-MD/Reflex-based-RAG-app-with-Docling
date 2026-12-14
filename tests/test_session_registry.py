from RAG_app.core.session_registry import SessionRegistry


class FakeVectorStore:
    def __init__(self):
        self.deleted = False

    def delete_collection(self):
        self.deleted = True


def test_registry_sessions_are_isolated():
    registry = SessionRegistry(ttl_seconds=60)
    a = registry.create_session()
    b = registry.create_session()
    registry.set_value(a, "uploads", {"doc1": b"a"})
    registry.set_value(b, "vectorstore", "vs-b")

    assert registry.get_value(a, "uploads") == {"doc1": b"a"}
    assert registry.get_value(b, "uploads") is None
    assert registry.get_value(b, "vectorstore") == "vs-b"
    assert a != b


def test_clear_and_delete_cleanup_vectorstore():
    registry = SessionRegistry(ttl_seconds=60)
    sid = registry.create_session()
    vs = FakeVectorStore()
    registry.set_value(sid, "vectorstore", vs)
    registry.set_value(sid, "doc_structures", {"a.pdf": {}})

    registry.clear(sid)
    assert vs.deleted is True
    assert registry.get_value(sid, "doc_structures") is None
    assert registry.get(sid) == {}

    registry.set_value(sid, "x", 1)
    registry.delete(sid)
    assert registry.get(sid) == {}
    assert not registry.contains(sid)


def test_purge_expired_removes_stale_sessions():
    now = [0.0]
    registry = SessionRegistry(ttl_seconds=10, clock=lambda: now[0])
    old = registry.create_session()
    registry.set_value(old, "vectorstore", FakeVectorStore(), touch=True)
    now[0] = 5.0
    young = registry.create_session()

    now[0] = 12.0
    removed = registry.purge_expired()
    assert removed == 1
    assert not registry.contains(old)
    assert registry.contains(young)


def test_get_returns_snapshot_not_live_mutable_dict():
    registry = SessionRegistry(ttl_seconds=60)
    sid = registry.create_session()
    registry.set_value(sid, "doc_structures", {"a": 1})
    snap = registry.get(sid)
    snap["doc_structures"] = {"changed": True}
    assert registry.get_value(sid, "doc_structures") == {"a": 1}

from types import SimpleNamespace

from langchain_core.documents import Document

from RAG_app.core.embeddings import GeminiEmbedder
from RAG_app.core.tools import create_search_tool


class FakeModels:
    def __init__(self):
        self.calls = []

    def embed_content(self, model, contents, config=None):
        self.calls.append((model, len(contents)))
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[float(len(contents)), float(i)])
                for i in range(len(contents))
            ]
        )


def test_embedding_batches_and_rate_limit_pacing_is_injectable():
    models = FakeModels()
    client = SimpleNamespace(models=models)
    waits = []
    embedder = GeminiEmbedder(
        model="test-embed",
        batch_size=2,
        rpm_limit=60.0,
        max_retries=2,
        client=client,
        sleep_fn=waits.append,
    )
    embeddings = embedder.embed_documents(["a", "b", "c"])
    assert len(embeddings) == 3
    assert models.calls == [("test-embed", 2), ("test-embed", 1)]
    assert len(waits) == 1  # 60 / 60 rpm between the two batches
    assert 0.9 <= waits[0] <= 1.05


async def test_embedding_async_wrapper():
    models = FakeModels()
    client = SimpleNamespace(models=models)
    embedder = GeminiEmbedder(
        model="test-embed",
        batch_size=10,
        rpm_limit=60.0,
        client=client,
        sleep_fn=lambda _: None,
    )
    result = await embedder.aembed_query("hello")
    assert len(result) == 2


async def test_search_tool_runs_and_formats_citations():
    class FakeVectorStore:
        def similarity_search(self, query, k=8):
            return [
                Document(
                    page_content="Important fact",
                    metadata={"filename": "Book.pdf", "page": 42},
                )
            ]

    tool = create_search_tool(FakeVectorStore())
    output = await tool.ainvoke({"query": "fact"})
    assert "[Source 1: Book.pdf (Page 42)]" in output
    assert "Important fact" in output


async def test_search_tool_handles_errors_without_raising():
    class BrokenVectorStore:
        def similarity_search(self, query, k=8):
            raise RuntimeError("vector store unavailable")

    tool = create_search_tool(BrokenVectorStore())
    output = await tool.ainvoke({"query": "fact"})
    assert "Error searching documents" in output

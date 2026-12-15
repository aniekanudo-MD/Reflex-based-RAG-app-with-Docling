from langchain_core.messages import AIMessageChunk, HumanMessage

from RAG_app.core.agent import create_documentation_agent
from RAG_app.core.config import Settings


async def test_agent_aggregates_streamed_chunks():
    class FakeStreamingLLM:
        def bind_tools(self, tools):
            return self

        async def astream(self, messages):
            yield AIMessageChunk(content="Hel")
            yield AIMessageChunk(content="lo")

    agent = create_documentation_agent([], llm=FakeStreamingLLM())
    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="hi")]},
        config={"configurable": {"thread_id": "test-thread"}},
    )
    assert result["messages"][-1].content == "Hello"


def test_force_full_page_ocr_env_parsing():
    settings = Settings.from_env({"DOCLING_FORCE_FULL_PAGE_OCR": "1"})
    assert settings.docling_force_full_page_ocr is True
    assert Settings.from_env({}).docling_force_full_page_ocr is False

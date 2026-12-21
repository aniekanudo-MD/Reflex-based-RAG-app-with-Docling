"""State management for the chat interface."""
from __future__ import annotations

import asyncio
import time
import uuid

import reflex as rx
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from ..core.chat_helpers import extract_message_text
from ..core.citations import extract_citations, filter_citations
from ..core.logging_config import bind_log_context, get_logger
from ..core.session_registry import get_registry
from .base_state import BaseState

logger = get_logger(__name__)


class Citation(BaseModel):
    filename: str = ""
    page: int = 0
    label: str = ""


class ChatMessage(BaseModel):
    role: str = ""
    content: str = ""
    citations: list[Citation] = []


class ChatState(BaseState):
    """Session-scoped chat history and streaming state."""

    chat_history: list[ChatMessage] = []
    current_question: str = ""
    is_streaming: bool = False
    confirm_clear: bool = False
    thread_id: str = "main_conversation"

    @rx.var
    def cannot_send(self) -> bool:
        return self.is_streaming or not bool(self.current_question.strip())

    @rx.event
    def set_question(self, value: str):
        self.current_question = value

    @rx.event
    def handle_key_down(self, key: str, key_info: dict[str, bool] | None = None):
        shift_held = bool((key_info or {}).get("shift_key", False))
        if key == "Enter" and not shift_held and not self.cannot_send:
            return ChatState.process_question

    @rx.event
    def ask_starter_prompt(self, prompt: str):
        self._ensure_session()
        if self.is_streaming:
            return None
        if get_registry().get_value(self.session_id, "agent") is None:
            return rx.toast.info("Upload and process a document first.")
        self.current_question = prompt
        return ChatState.process_question

    @rx.event
    def request_clear_history(self):
        self.confirm_clear = True

    @rx.event
    def cancel_clear_history(self):
        self.confirm_clear = False

    @rx.event
    def cancel_streaming(self):
        self._ensure_session()
        get_registry().set_value(self.session_id, "chat_cancel", True)

    @rx.event
    def clear_history(self):
        self._ensure_session()
        logger.info(
            "chat_clear_history",
            session_id=self.session_id,
            old_thread=self.thread_id,
        )
        self.chat_history = []
        self.confirm_clear = False
        self.thread_id = str(uuid.uuid4())

    def _set_last_message(
        self,
        content: str,
        citations: list[Citation] | None = None,
    ) -> None:
        history = [
            ChatMessage(role=m.role, content=m.content, citations=list(m.citations))
            for m in self.chat_history
        ]
        if not history:
            return
        history[-1].content = content
        if citations is not None:
            history[-1].citations = citations
        self.chat_history = history

    @rx.event(background=True)
    async def process_question(self):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        logger.info(
            "process_question_called",
            session_id=self.session_id,
            question_length=len(self.current_question),
        )

        async with self:
            if self.is_streaming:
                return
            question_text = self.current_question.strip()
            if not question_text:
                logger.warning("process_question_empty", session_id=self.session_id)
                return
            self.current_question = ""
            self.is_streaming = True
            get_registry().set_value(self.session_id, "chat_cancel", False)
            self.chat_history = [
                *self.chat_history,
                ChatMessage(role="user", content=question_text, citations=[]),
                ChatMessage(role="assistant", content="", citations=[]),
            ]

        registry = get_registry()
        agent = registry.get_value(self.session_id, "agent")
        if agent is None:
            async with self:
                self._set_last_message(
                    "⚠️ Please upload and process documents first before asking questions."
                )
                self.is_streaming = False
            logger.warning("chat_no_agent", session_id=self.session_id)
            return

        config = {"configurable": {"thread_id": self.thread_id}}
        accumulated = ""
        last_flush = time.monotonic()
        cancelled = False

        try:
            logger.info(
                "agent_stream_start",
                session_id=self.session_id,
                thread_id=self.thread_id,
            )
            stream = agent.astream(
                {"messages": [HumanMessage(content=question_text)]},
                config=config,
                stream_mode="messages",
            )
            iterator = stream.__aiter__()
            try:
                while True:
                    if registry.get_value(self.session_id, "chat_cancel", False):
                        cancelled = True
                        break
                    next_task = asyncio.create_task(iterator.__anext__())
                    while not next_task.done():
                        if registry.get_value(self.session_id, "chat_cancel", False):
                            cancelled = True
                            next_task.cancel()
                            break
                        await asyncio.sleep(0.05)
                    if cancelled:
                        try:
                            await next_task
                        except (asyncio.CancelledError, StopAsyncIteration):
                            pass
                        break
                    try:
                        msg, metadata = next_task.result()
                    except StopAsyncIteration:
                        break
                    langgraph_node = str(metadata.get("langgraph_node", "")).lower()
                    if "tool" in langgraph_node:
                        continue
                    if "agent" not in langgraph_node or not hasattr(msg, "content"):
                        continue
                    content = extract_message_text(msg.content)
                    if not content:
                        continue
                    accumulated += content
                    now = time.monotonic()
                    if now - last_flush >= 0.05:
                        async with self:
                            self._set_last_message(accumulated)
                        last_flush = now
            finally:
                aclose = getattr(stream, "aclose", None)
                if aclose is not None:
                    try:
                        await asyncio.wait_for(aclose(), timeout=1.0)
                    except Exception:
                        pass

            if cancelled:
                accumulated = accumulated or "Generation stopped."
                logger.info("agent_stream_cancelled", session_id=self.session_id)
            elif not accumulated:
                accumulated = "No response was generated. Please try again."
            structures = registry.get_value(self.session_id, "doc_structures", {}) or {}
            allowed_pages = {
                str(value.get("filename")): int(
                    (value.get("summary") or {}).get("num_pages", 0) or 0
                )
                for value in structures.values()
                if isinstance(value, dict) and value.get("filename")
            }
            citations = [
                Citation(**item)
                for item in filter_citations(
                    extract_citations(accumulated),
                    allowed_pages,
                )
            ]
            async with self:
                self._set_last_message(accumulated, citations)
            logger.info(
                "agent_stream_complete",
                session_id=self.session_id,
                response_length=len(accumulated),
                citation_count=len(citations),
            )
        except Exception as exc:
            logger.error(
                "chat_error",
                error=str(exc),
                session_id=self.session_id,
                exc_info=True,
            )
            async with self:
                self._set_last_message(f"❌ Error: {exc}")
        finally:
            registry.set_value(self.session_id, "chat_cancel", False)
            async with self:
                self.is_streaming = False

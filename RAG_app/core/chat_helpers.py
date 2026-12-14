"""Pure helpers for chat streaming."""
from __future__ import annotations

from typing import Any


def extract_message_text(raw_content: Any) -> str:
    """Normalize LangChain message content (str or list of content blocks)."""
    if raw_content is None:
        return ""
    if isinstance(raw_content, str):
        return raw_content
    if isinstance(raw_content, list):
        parts: list[str] = []
        for part in raw_content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return "".join(parts)
    return str(raw_content)

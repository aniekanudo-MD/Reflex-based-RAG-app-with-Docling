"""Extract readable source citations from assistant responses."""
from __future__ import annotations

import re
from typing import Any

_CITATION_RE = re.compile(
    r"(?:Source(?:\s+\d+)?:\s*|\[Source\s+\d+:\s*)([^\n\[\]()]+?)\s*\(Page\s*(\d+)\)"
)


def extract_citations(text: str) -> list[dict[str, Any]]:
    """Return unique ``{filename, page, label}`` citations in first-seen order."""
    if not text:
        return []
    seen: set[tuple[str, int]] = set()
    citations: list[dict[str, Any]] = []
    for match in _CITATION_RE.finditer(text):
        filename = match.group(1).strip()
        try:
            page = int(match.group(2))
        except ValueError:
            continue
        key = (filename, page)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            {
                "filename": filename,
                "page": page,
                "label": f"{filename} (Page {page})",
            }
        )
    return citations


def filter_citations(
    citations: list[dict[str, Any]],
    allowed_pages: dict[str, int],
) -> list[dict[str, Any]]:
    """Keep only citations that refer to indexed documents/pages."""
    filtered = []
    for citation in citations:
        filename = str(citation.get("filename", ""))
        page = int(citation.get("page", 0) or 0)
        max_page = allowed_pages.get(filename)
        if max_page is None or page < 1 or page > int(max_page):
            continue
        filtered.append(citation)
    return filtered

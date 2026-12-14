from RAG_app.core.chat_helpers import extract_message_text
from RAG_app.core.citations import extract_citations


def test_extract_citations_dedupes_and_preserves_order():
    text = (
        "Answer one. Source: Book.pdf (Page 42).\n"
        "[Source 2: Guide.docx (Page 3)]\n"
        "More text. Source: Book.pdf (Page 42)"
    )
    cites = extract_citations(text)
    assert cites == [
        {"filename": "Book.pdf", "page": 42, "label": "Book.pdf (Page 42)"},
        {"filename": "Guide.docx", "page": 3, "label": "Guide.docx (Page 3)"},
    ]


def test_extract_citations_handles_none():
    assert extract_citations("No citations here") == []


def test_extract_message_text_handles_strings_and_content_blocks():
    assert extract_message_text("hello") == "hello"
    assert extract_message_text([{"text": "a"}, "b", {"other": 1}]) == "ab"
    assert extract_message_text(None) == ""

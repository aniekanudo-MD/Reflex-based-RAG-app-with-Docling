"""Docling integration for processing uploaded documents.

Supports PDF, DOCX, PPTX, and HTML. PDFs are processed in page batches to keep
memory bounded. Docling is imported lazily so the core package remains
importable in lightweight test environments.
"""
from __future__ import annotations

import os
from io import BytesIO
from typing import Any

from langchain_core.documents import Document

from .logging_config import get_logger

logger = get_logger(__name__)


class DocumentProcessingError(RuntimeError):
    """Raised when a document cannot be parsed."""


class DocumentProcessor:
    """Handles document processing using Docling."""

    PDF_BATCH_SIZE = 50

    def __init__(self, converter: Any | None = None) -> None:
        self._converter = converter

    @property
    def converter(self) -> Any:
        if self._converter is None:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption

            pipeline_options = PdfPipelineOptions()
            pipeline_options.do_ocr = True
            pipeline_options.do_table_structure = True
            pipeline_options.generate_picture_images = True
            pipeline_options.images_scale = 2.0
            self._converter = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
            )
        return self._converter

    def process_uploaded_files(
        self, file_data: list[tuple[str, bytes]]
    ) -> tuple[list[Document], list[Any]]:
        """Process (filename, bytes) pairs.

        Raises ``DocumentProcessingError`` with a meaningful message on failure.
        """
        documents: list[Document] = []
        docling_docs: list[dict[str, Any]] = []

        for filename, file_bytes in file_data:
            logger.info("document_processing_start", filename=filename, size_bytes=len(file_bytes))
            ext = os.path.splitext(filename)[1].lower()
            try:
                if ext == ".pdf":
                    docs, ddocs = self._process_pdf(filename, file_bytes)
                else:
                    docs, ddocs = self._process_single_stream(filename, file_bytes, ext)
            except DocumentProcessingError:
                raise
            except Exception as exc:
                logger.error("document_processing_failed", filename=filename, error=str(exc))
                raise DocumentProcessingError(f"Failed to process {filename}: {exc}") from exc

            if not docs:
                raise DocumentProcessingError(
                    f"No text content could be extracted from {filename}"
                )
            documents.extend(docs)
            docling_docs.extend(ddocs)

        return documents, docling_docs

    @staticmethod
    def _append_text(
        pages_content: dict[int, str], item: Any, default_page: int = 1
    ) -> None:
        prov = getattr(item, "prov", None) or []
        page_no = getattr(prov[0], "page_no", default_page) if prov else default_page
        if page_no not in pages_content:
            pages_content[page_no] = ""
        label = getattr(item, "label", "")
        text = getattr(item, "text", "")
        if label == "section_header":
            pages_content[page_no] += f"\n## {text}\n"
        elif label == "title":
            pages_content[page_no] += f"\n# {text}\n"
        else:
            pages_content[page_no] += f"{text}\n"

    def _process_pdf(
        self, filename: str, file_bytes: bytes
    ) -> tuple[list[Document], list[Any]]:
        from docling.datamodel.document import DocumentStream
        from pypdf import PdfReader, PdfWriter

        try:
            reader = PdfReader(BytesIO(file_bytes))
        except Exception as exc:
            raise DocumentProcessingError(f"Could not read PDF {filename}: {exc}") from exc

        total_pages = len(reader.pages)
        if total_pages == 0:
            raise DocumentProcessingError(f"PDF {filename} has no pages")

        documents: list[Document] = []
        docling_docs: list[dict[str, Any]] = []
        last_page_tail = ""
        batch_errors: list[str] = []

        for start_page in range(0, total_pages, self.PDF_BATCH_SIZE):
            end_page = min(start_page + self.PDF_BATCH_SIZE, total_pages)
            writer = PdfWriter()
            for page_index in range(start_page, end_page):
                writer.add_page(reader.pages[page_index])
            batch_stream = BytesIO()
            writer.write(batch_stream)
            batch_stream.seek(0)
            source = DocumentStream(name=f"{filename}_batch_{start_page}", stream=batch_stream)

            try:
                result = self.converter.convert(source)
                doc = result.document
                pages_content: dict[int, str] = {}
                for item in getattr(doc, "texts", []):
                    self._append_text(pages_content, item)

                for internal_page_no, raw_content in pages_content.items():
                    real_page_number = start_page + internal_page_no
                    if last_page_tail:
                        final_content = f"...{last_page_tail}\n\n{raw_content}"
                    else:
                        final_content = raw_content
                    last_page_tail = raw_content[-300:] if len(raw_content) > 300 else raw_content
                    documents.append(
                        Document(
                            page_content=final_content,
                            metadata={
                                "source": filename,
                                "filename": filename,
                                "page": real_page_number,
                                "total_pages": total_pages,
                            },
                        )
                    )

                docling_docs.append(
                    {
                        "filename": f"{filename} (Pages {start_page}-{end_page})",
                        "doc": doc,
                        "page_offset": start_page,
                    }
                )
            except Exception as exc:
                logger.warning(
                    "pdf_batch_failed",
                    filename=filename,
                    batch_start=start_page,
                    error=str(exc),
                )
                batch_errors.append(f"pages {start_page + 1}-{end_page}: {exc}")
                continue

        if batch_errors:
            detail = "; ".join(batch_errors)
            raise DocumentProcessingError(
                f"Failed to process complete PDF {filename}; extraction would be incomplete: {detail}"
            )
        if not documents:
            raise DocumentProcessingError(f"Failed to process PDF {filename}: no text extracted")
        return documents, docling_docs

    def _process_single_stream(
        self, filename: str, file_bytes: bytes, ext: str
    ) -> tuple[list[Document], list[Any]]:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.document import DocumentStream

        fmt_map = {
            ".docx": InputFormat.DOCX,
            ".pptx": InputFormat.PPTX,
            ".html": InputFormat.HTML,
            ".htm": InputFormat.HTML,
        }
        input_format = fmt_map.get(ext, InputFormat.HTML)
        source = DocumentStream(name=filename, stream=BytesIO(file_bytes))

        try:
            # Format options are only registered for PDF in the default converter;
            # Docling auto-detects non-PDF input formats from the stream/extension.
            _ = input_format
            result = self.converter.convert(source)
            doc = result.document
        except Exception as exc:
            raise DocumentProcessingError(f"Failed to process {filename}: {exc}") from exc

        pages_content: dict[int, str] = {}
        for item in getattr(doc, "texts", []):
            self._append_text(pages_content, item)

        total_pages = len(getattr(doc, "pages", {}) or {}) or 1
        documents: list[Document] = []
        for internal_page_no, raw_content in pages_content.items():
            documents.append(
                Document(
                    page_content=raw_content,
                    metadata={
                        "source": filename,
                        "filename": filename,
                        "page": internal_page_no,
                        "total_pages": total_pages,
                    },
                )
            )
        return documents, [{"filename": filename, "doc": doc, "page_offset": 0}]

    def warmup(self) -> None:
        """Force Docling model loading with a minimal blank PDF."""
        from docling.datamodel.document import DocumentStream

        blank_pdf = (
            b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]>>endobj\n"
            b"xref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n"
            b"0000000058 00000 n\n0000000115 00000 n\n"
            b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n177\n%%EOF\n"
        )
        result = self.converter.convert(
            DocumentStream(name="warmup.pdf", stream=BytesIO(blank_pdf))
        )
        _ = result.document.export_to_markdown()


def count_extracted_pages(documents: list[Document]) -> int:
    """Return the logical page count without double-counting page documents."""
    if not documents:
        return 0
    totals: dict[str, int] = {}
    for doc in documents:
        filename = str(doc.metadata.get("filename") or doc.metadata.get("source") or "")
        total = int(doc.metadata.get("total_pages") or 0)
        if total > 0:
            totals[filename] = max(totals.get(filename, 0), total)
    if totals:
        return sum(totals.values())
    unique_pages = {
        (
            str(d.metadata.get("filename", "")),
            d.metadata.get("page"),
        )
        for d in documents
    }
    return len(unique_pages)


_processor: DocumentProcessor | None = None


def get_document_processor() -> DocumentProcessor:
    global _processor
    if _processor is None:
        _processor = DocumentProcessor()
    return _processor


def reset_document_processor() -> None:
    global _processor
    _processor = None

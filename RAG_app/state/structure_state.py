"""State for document structure visualization."""
from __future__ import annotations

import reflex as rx
from pydantic import BaseModel

from ..core.assets import sign_asset_query
from ..core.logging_config import bind_log_context, get_logger
from ..core.session_registry import get_registry
from .base_state import BaseState

logger = get_logger(__name__)


def _asset_base_url() -> str:
    try:
        api_url = rx.config.get_config().api_url
    except Exception:
        api_url = "http://localhost:8002"
    return str(api_url).rstrip("/") + "/api/assets/"


class DocumentSummary(BaseModel):
    num_pages: int = 0
    num_texts: int = 0
    num_tables: int = 0
    num_pictures: int = 0
    text_types: dict[str, int] = {}


class HierarchyItem(BaseModel):
    type: str = ""
    text: str = ""
    page: int | None = None
    level: int = 1
    weight: str = "regular"
    color: str = "black"
    page_str: str = ""


class TableItem(BaseModel):
    table_number: int = 0
    page: int | None = None
    page_str: str = ""
    caption: str | None = None
    has_caption: bool = False
    display_title: str = ""
    columns: list[str] = []
    rows: list[list[str]] = []
    has_rows: bool = False
    shape: str = ""
    is_empty: bool = False


class PictureItem(BaseModel):
    picture_number: int = 0
    page: int | None = None
    page_str: str = ""
    caption: str | None = None
    has_caption: bool = False
    has_image: bool = False
    image_asset_id: str | None = None
    image_url: str = ""
    display_title: str = ""
    has_bbox: bool = False
    bbox_text: str | None = None
    bounding_box: dict[str, float] | None = None


class StructureState(BaseState):
    selected_document: str = ""
    available_documents: list[str] = []
    current_summary: DocumentSummary = DocumentSummary()
    current_hierarchy: list[HierarchyItem] = []
    current_tables: list[TableItem] = []
    current_pictures: list[PictureItem] = []

    @rx.var
    def text_types_list(self) -> list[tuple]:
        text_types = self.current_summary.text_types
        return sorted(text_types.items(), key=lambda x: -x[1])

    @rx.event
    def clear_structure(self):
        self.selected_document = ""
        self.available_documents = []
        self.current_summary = DocumentSummary()
        self.current_hierarchy = []
        self.current_tables = []
        self.current_pictures = []

    @rx.event
    async def load_available_documents(self):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        logger.info("load_available_documents_called", session_id=self.session_id)
        registry = get_registry()
        doc_structures = registry.get_value(self.session_id, "doc_structures", {}) or {}
        if not doc_structures:
            self.available_documents = []
            self.selected_document = ""
            return
        self.available_documents = sorted(doc_structures.keys())
        if self.selected_document not in self.available_documents:
            self.selected_document = self.available_documents[0]
        return StructureState.load_document_structure

    @rx.event
    def select_document(self, filename: str):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        logger.info("select_document", filename=filename, session_id=self.session_id)
        self.selected_document = filename
        return StructureState.load_document_structure

    @rx.event
    async def load_document_structure(self):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        if not self.selected_document:
            return
        registry = get_registry()
        doc_structures = registry.get_value(self.session_id, "doc_structures", {}) or {}
        doc_data = doc_structures.get(self.selected_document, {})
        if not doc_data:
            self.current_summary = DocumentSummary()
            self.current_hierarchy = []
            self.current_tables = []
            self.current_pictures = []
            return

        base_url = _asset_base_url()
        pictures: list[PictureItem] = []
        for pic in doc_data.get("pictures", []):
            item = dict(pic)
            asset_id = item.get("image_asset_id")
            item["image_url"] = (
                f"{base_url}{asset_id}?{sign_asset_query(asset_id)}" if asset_id else ""
            )
            allowed = PictureItem.model_fields.keys()
            pictures.append(PictureItem(**{k: v for k, v in item.items() if k in allowed}))

        summary_data = doc_data.get("summary", {})
        self.current_summary = DocumentSummary(
            **{k: v for k, v in summary_data.items() if k in DocumentSummary.model_fields}
        )
        self.current_hierarchy = [
            HierarchyItem(**{k: v for k, v in item.items() if k in HierarchyItem.model_fields})
            for item in doc_data.get("hierarchy", [])
        ]
        self.current_tables = [
            TableItem(**{k: v for k, v in item.items() if k in TableItem.model_fields})
            for item in doc_data.get("tables", [])
        ]
        self.current_pictures = pictures
        logger.info(
            "structure_loaded",
            session_id=self.session_id,
            summary=summary_data,
        )

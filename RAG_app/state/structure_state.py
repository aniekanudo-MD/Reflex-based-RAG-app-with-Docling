"""State for document structure visualization and Document Studio."""
from __future__ import annotations

import re
from typing import Any

import reflex as rx
from pydantic import BaseModel

from ..core.assets import sign_asset_query
from ..core.logging_config import bind_log_context, get_logger
from ..core.session_registry import get_registry
from .base_state import BaseState

logger = get_logger(__name__)

_SUFFIX_RE = re.compile(r"\s+\[[^\]]+\]$")


def _asset_base_url() -> str:
    try:
        api_url = rx.config.get_config().api_url
    except Exception:
        api_url = "http://localhost:8002"
    return str(api_url).rstrip("/") + "/api/assets/"


def _humanize_label(raw_type: str) -> str:
    cleaned = str(raw_type).replace("_", " ").replace("-", " ").strip()
    return cleaned.title() if cleaned else "Other"


def _build_document_labels(
    doc_structures: dict[str, Any],
) -> tuple[list[str], dict[str, str], dict[str, str]]:
    """Map internal structure keys to clean, disambiguated display filenames."""
    keys = sorted(doc_structures.keys())
    base_names: list[tuple[str, str]] = []
    counts: dict[str, int] = {}
    for key in keys:
        doc_data = doc_structures.get(key)
        raw_name = ""
        if isinstance(doc_data, dict):
            raw_name = str(doc_data.get("filename") or "").strip()
        if not raw_name:
            raw_name = _SUFFIX_RE.sub("", key).strip() or key
        counts[raw_name] = counts.get(raw_name, 0) + 1
        base_names.append((key, raw_name))

    seen: dict[str, int] = {}
    labels: list[str] = []
    label_to_key: dict[str, str] = {}
    key_to_label: dict[str, str] = {}
    for key, base in base_names:
        if counts[base] == 1:
            label = base
        else:
            idx = seen.get(base, 0) + 1
            seen[base] = idx
            label = base if idx == 1 else f"{base} ({idx})"
        labels.append(label)
        label_to_key[label] = key
        key_to_label[key] = label
    return labels, label_to_key, key_to_label


class DocumentSummary(BaseModel):
    num_pages: int = 0
    num_texts: int = 0
    num_tables: int = 0
    num_pictures: int = 0
    text_types: dict[str, int] = {}


class ContentTypeItem(BaseModel):
    label: str = ""
    count: int = 0
    percent: int = 0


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
    active_tab: str = "chat"
    selected_document: str = ""
    selected_document_label: str = ""
    available_documents: list[str] = []
    available_document_labels: list[str] = []
    label_to_key: dict[str, str] = {}
    key_to_label: dict[str, str] = {}
    current_summary: DocumentSummary = DocumentSummary()
    current_hierarchy: list[HierarchyItem] = []
    hierarchy_filter: str = ""
    current_tables: list[TableItem] = []
    current_pictures: list[PictureItem] = []
    lightbox_open: bool = False
    lightbox_url: str = ""
    lightbox_title: str = ""
    lightbox_caption: str = ""

    @rx.var
    def text_types_list(self) -> list[tuple]:
        text_types = self.current_summary.text_types
        return sorted(text_types.items(), key=lambda x: -x[1])

    @rx.var
    def content_type_items(self) -> list[ContentTypeItem]:
        text_types = self.current_summary.text_types
        if not text_types:
            return []
        total = sum(int(v) for v in text_types.values()) or 1
        items: list[ContentTypeItem] = []
        for raw_type, count in sorted(text_types.items(), key=lambda x: -x[1]):
            cnt = int(count)
            pct = max(2, round((cnt * 100) / total)) if cnt > 0 else 0
            items.append(
                ContentTypeItem(
                    label=_humanize_label(raw_type),
                    count=cnt,
                    percent=min(100, pct),
                )
            )
        return items

    @rx.var
    def filtered_hierarchy(self) -> list[HierarchyItem]:
        query = self.hierarchy_filter.strip().lower()
        if not query:
            return self.current_hierarchy
        return [item for item in self.current_hierarchy if query in item.text.lower()]

    @rx.event
    def set_hierarchy_filter(self, value: str):
        self.hierarchy_filter = value

    @rx.event
    def set_active_tab(self, tab: str):
        self.active_tab = tab if tab in ("chat", "structure") else "chat"
        if self.active_tab == "structure":
            return StructureState.load_available_documents
        return None

    @rx.event
    def open_lightbox(self, url: str, title: str, caption: str = ""):
        self.lightbox_url = url
        self.lightbox_title = title
        self.lightbox_caption = caption
        self.lightbox_open = True

    @rx.event
    def set_lightbox_open(self, open: bool):
        self.lightbox_open = open
        if not open:
            self.lightbox_url = ""
            self.lightbox_title = ""
            self.lightbox_caption = ""

    @rx.event
    def clear_structure(self):
        self.selected_document = ""
        self.selected_document_label = ""
        self.available_documents = []
        self.available_document_labels = []
        self.label_to_key = {}
        self.key_to_label = {}
        self.current_summary = DocumentSummary()
        self.current_hierarchy = []
        self.hierarchy_filter = ""
        self.current_tables = []
        self.current_pictures = []
        self.lightbox_open = False
        self.lightbox_url = ""
        self.lightbox_title = ""
        self.lightbox_caption = ""

    def _sync_available_documents(self, doc_structures: dict[str, Any]) -> None:
        labels, label_to_key, key_to_label = _build_document_labels(doc_structures)
        self.available_documents = sorted(doc_structures.keys())
        self.available_document_labels = labels
        self.label_to_key = label_to_key
        self.key_to_label = key_to_label

    @rx.event
    async def load_available_documents(self):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        logger.info("load_available_documents_called", session_id=self.session_id)
        registry = get_registry()
        doc_structures = registry.get_value(self.session_id, "doc_structures", {}) or {}
        if not doc_structures:
            self.clear_structure()
            return
        self._sync_available_documents(doc_structures)
        if self.selected_document not in self.available_documents:
            self.selected_document = self.available_documents[0]
        self.selected_document_label = self.key_to_label.get(
            self.selected_document,
            self.available_document_labels[0] if self.available_document_labels else "",
        )
        return StructureState.load_document_structure

    @rx.event
    def select_document(self, filename: str):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        logger.info("select_document", filename=filename, session_id=self.session_id)
        self.selected_document = filename
        self.selected_document_label = self.key_to_label.get(filename, filename)
        self.hierarchy_filter = ""
        return StructureState.load_document_structure

    @rx.event
    def select_document_by_label(self, label: str):
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        key = self.label_to_key.get(label, label)
        self.selected_document_label = label
        self.selected_document = key
        self.hierarchy_filter = ""
        logger.info(
            "select_document",
            filename=key,
            label=label,
            session_id=self.session_id,
        )
        return StructureState.load_document_structure

    @rx.event
    async def open_citation(self, filename: str):
        """Switch to Document Studio and focus the cited document."""
        self._ensure_session()
        bind_log_context(session_id=self.session_id)
        self.active_tab = "structure"
        registry = get_registry()
        doc_structures = registry.get_value(self.session_id, "doc_structures", {}) or {}
        if not doc_structures:
            self.clear_structure()
            return None

        self._sync_available_documents(doc_structures)
        matched_key = ""
        target = filename.strip()
        if target in doc_structures:
            matched_key = target
        else:
            for key, value in doc_structures.items():
                if isinstance(value, dict) and str(value.get("filename", "")).strip() == target:
                    matched_key = key
                    break
                if key.startswith(f"{target} ["):
                    matched_key = key
                    break
        if not matched_key and self.available_documents:
            matched_key = self.available_documents[0]

        self.selected_document = matched_key
        self.selected_document_label = self.key_to_label.get(matched_key, matched_key)
        self.hierarchy_filter = ""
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

"""Serialize Docling document structure into safe plain-Python data.

No raw HTML is generated from document content. The UI renders structured
hierarchy/table data with Reflex components so document text is always escaped.
Extracted images are stored in the bounded asset store and referenced by ID.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any

from .assets import AssetStore, get_asset_store
from .logging_config import get_logger

logger = get_logger(__name__)


class DocumentStructureVisualizer:
    """Extracts and organizes document structure from Docling batches."""

    def __init__(
        self,
        docling_docs_list: list[dict[str, Any]],
        asset_store: AssetStore | None = None,
    ) -> None:
        self.docs_data = docling_docs_list
        self.asset_store = asset_store

    def _assets(self) -> AssetStore:
        return self.asset_store or get_asset_store()

    def get_document_summary(self) -> dict[str, Any]:
        total_pages = 0
        total_texts = 0
        total_tables = 0
        total_pictures = 0
        text_types: dict[str, int] = {}

        for batch in self.docs_data:
            doc = batch["doc"]
            pages = getattr(doc, "pages", {})
            total_pages += len(pages) if pages else 0

            texts = getattr(doc, "texts", [])
            total_texts += len(texts)
            total_tables += len(getattr(doc, "tables", []))
            total_pictures += len(getattr(doc, "pictures", []))

            for item in texts:
                label = getattr(item, "label", "unknown")
                text_types[label] = text_types.get(label, 0) + 1

        return {
            "num_pages": total_pages,
            "num_texts": total_texts,
            "num_tables": total_tables,
            "num_pictures": total_pictures,
            "text_types": text_types,
        }

    def get_document_hierarchy(self) -> list[dict[str, Any]]:
        hierarchy: list[dict[str, Any]] = []
        for batch in self.docs_data:
            doc = batch["doc"]
            offset = batch.get("page_offset", 0)
            for item in getattr(doc, "texts", []):
                label = getattr(item, "label", None)
                lowered = str(label or "").lower()
                if not lowered or ("header" not in lowered and "title" not in lowered):
                    continue
                text = getattr(item, "text", "")
                prov = getattr(item, "prov", [])
                page_no = (prov[0].page_no + offset) if prov else None
                level = self._infer_heading_level(label)
                hierarchy.append(
                    {
                        "type": label,
                        "text": text,
                        "page": page_no,
                        "level": level,
                        "weight": "bold" if level <= 2 else "medium",
                        "color": "blue" if level == 1 else "black",
                        "page_str": f"Page {page_no}" if page_no is not None else "Unknown Page",
                    }
                )
        return sorted(hierarchy, key=lambda x: (x["page"] if x["page"] is not None else -1))

    @staticmethod
    def _infer_heading_level(label: str) -> int:
        lowered = label.lower()
        if "title" in lowered:
            return 1
        if "section" in lowered:
            return 2
        if "subsection" in lowered:
            return 3
        return 4

    def _get_caption(self, obj: Any, doc: Any) -> str | None:
        caption_text = getattr(obj, "caption_text", None)
        if callable(caption_text):
            resolved = None
            for args in ((doc,), ()):
                try:
                    resolved = caption_text(*args)
                    break
                except TypeError:
                    continue
                except Exception:
                    resolved = None
                    break
            caption_text = resolved
        if caption_text is None:
            return None
        return str(caption_text)

    def get_tables_info(self) -> list[dict[str, Any]]:
        tables_info: list[dict[str, Any]] = []
        counter = 1
        for batch in self.docs_data:
            doc = batch["doc"]
            offset = batch.get("page_offset", 0)
            for table in getattr(doc, "tables", []):
                try:
                    df = table.export_to_dataframe(doc=doc)
                    prov = getattr(table, "prov", [])
                    page_no = (prov[0].page_no + offset) if prov else None
                    caption = self._get_caption(table, doc)

                    columns: list[str] = []
                    rows: list[list[str]] = []
                    if not df.empty:
                        columns = [str(c) for c in df.columns]
                        for _, row in df.iterrows():
                            row_list: list[str] = []
                            for column in df.columns:
                                value = row[column]
                                if value is None or str(value) == "nan":
                                    row_list.append("")
                                else:
                                    row_list.append(str(value))
                            rows.append(row_list)

                    page_str = f"Page {page_no}" if page_no is not None else ""
                    tables_info.append(
                        {
                            "table_number": counter,
                            "page": page_no,
                            "page_str": page_str,
                            "caption": caption,
                            "has_caption": caption is not None,
                            "display_title": f"Table {counter} ({page_str})",
                            "columns": columns,
                            "rows": rows,
                            "has_rows": len(rows) > 0,
                            "shape": str(df.shape),
                            "is_empty": bool(df.empty),
                        }
                    )
                    counter += 1
                except Exception as exc:
                    logger.warning("table_export_failed", error=str(exc))
                    continue
        return tables_info

    def get_pictures_info(self) -> list[dict[str, Any]]:
        pictures_info: list[dict[str, Any]] = []
        counter = 1
        assets = self._assets()
        for batch in self.docs_data:
            doc = batch["doc"]
            offset = batch.get("page_offset", 0)
            for pic in getattr(doc, "pictures", []):
                prov = getattr(pic, "prov", [])
                page_no = (prov[0].page_no + offset) if prov else None
                bbox = prov[0].bbox if prov else None
                caption = self._get_caption(pic, doc)

                asset_id = None
                try:
                    image = getattr(pic, "image", None)
                    pil_image = getattr(image, "pil_image", None) if image is not None else None
                    if pil_image is not None:
                        buffer = BytesIO()
                        pil_image.save(buffer, format="PNG")
                        asset_id = assets.put(buffer.getvalue(), media_type="image/png")
                except Exception as exc:
                    logger.warning("picture_extract_failed", error=str(exc))

                page_str = f"Page {page_no}" if page_no is not None else ""
                bbox_text = None
                if bbox is not None:
                    bbox_text = (
                        f"BBox: ({bbox.l:.1f}, {bbox.t:.1f}) - ({bbox.r:.1f}, {bbox.b:.1f})"
                    )
                pictures_info.append(
                    {
                        "picture_number": counter,
                        "page": page_no,
                        "page_str": page_str,
                        "caption": caption,
                        "has_caption": caption is not None,
                        "has_image": asset_id is not None,
                        "image_asset_id": asset_id,
                        "display_title": f"Image {counter} ({page_str})",
                        "bounding_box": (
                            {"left": bbox.l, "top": bbox.t, "right": bbox.r, "bottom": bbox.b}
                            if bbox is not None
                            else None
                        ),
                        "has_bbox": bbox is not None,
                        "bbox_text": bbox_text,
                    }
                )
                counter += 1
        return sorted(pictures_info, key=lambda x: (x["page"] if x["page"] is not None else -1))

    def export_full_structure(self) -> dict[str, Any]:
        return {
            "summary": self.get_document_summary(),
            "hierarchy": self.get_document_hierarchy(),
            "tables": self.get_tables_info(),
            "pictures": self.get_pictures_info(),
        }

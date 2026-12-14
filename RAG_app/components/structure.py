"""Document analysis tabs rendered from structured, escaped data (no raw HTML)."""
from __future__ import annotations

import reflex as rx

from ..state.structure_state import StructureState

MUTED = rx.color("slate", 11)


def stat_card(icon_name: str, label: str, value, color: str) -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.icon(icon_name, size=20, color=rx.color(color, 9)),
                rx.vstack(
                    rx.text(value, size="4", weight="bold"),
                    rx.text(label, size="1", color=MUTED),
                    spacing="0",
                    align="start",
                ),
                spacing="3",
                align="center",
            ),
            width="100%",
        ),
        padding="1em",
        variant="surface",
        width="100%",
    )


def _empty_state(message: str) -> rx.Component:
    return rx.center(
        rx.vstack(
            rx.icon("inbox", size=28, color=rx.color("slate", 9)),
            rx.text(message, size="2", color=MUTED),
            spacing="2",
            align="center",
        ),
        width="100%",
        padding="2em",
    )


def _summary_tab() -> rx.Component:
    return rx.vstack(
        rx.grid(
            stat_card("book-open", "Pages", StructureState.current_summary.num_pages, "orange"),
            stat_card("table", "Tables", StructureState.current_summary.num_tables, "sky"),
            stat_card("image", "Images", StructureState.current_summary.num_pictures, "grass"),
            stat_card("type", "Text Items", StructureState.current_summary.num_texts, "violet"),
            columns=rx.breakpoints(initial="1", sm="2", lg="4"),
            spacing="3",
            width="100%",
        ),
        rx.heading("Content Types", size="3", margin_top="0.5em"),
        rx.card(
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("Type"),
                        rx.table.column_header_cell("Count"),
                    ),
                ),
                rx.table.body(
                    rx.foreach(
                        StructureState.text_types_list,
                        lambda item: rx.table.row(
                            rx.table.cell(item[0]),
                            rx.table.cell(item[1]),
                        ),
                    ),
                ),
                width="100%",
            ),
            width="100%",
            variant="surface",
        ),
        spacing="3",
        width="100%",
        align="start",
    )


def _hierarchy_tab() -> rx.Component:
    return rx.cond(
        StructureState.current_hierarchy.length() == 0,
        _empty_state("No headings found in this document"),
        rx.card(
            rx.vstack(
                rx.foreach(
                    StructureState.current_hierarchy,
                    lambda item: rx.hstack(
                        rx.box(
                            rx.text(
                                item.text,
                                size=rx.cond(item.level <= 2, "3", "2"),
                                weight=rx.cond(item.level <= 2, "bold", "regular"),
                            ),
                            padding_left=rx.cond(
                                item.level <= 1,
                                "0",
                                rx.cond(
                                    item.level == 2,
                                    "1em",
                                    rx.cond(item.level == 3, "2em", "3em"),
                                ),
                            ),
                            flex="1",
                        ),
                        rx.badge(item.page_str, size="1", variant="soft"),
                        spacing="2",
                        align="center",
                        width="100%",
                        padding_y="0.35em",
                    ),
                ),
                spacing="1",
                width="100%",
            ),
            width="100%",
            variant="surface",
        ),
    )


def _tables_tab() -> rx.Component:
    return rx.cond(
        StructureState.current_tables.length() == 0,
        _empty_state("No tables detected in this document"),
        rx.vstack(
            rx.foreach(
                StructureState.current_tables,
                lambda table: rx.card(
                    rx.vstack(
                        rx.heading(table.display_title, size="3"),
                        rx.cond(
                            table.has_caption,
                            rx.text(table.caption, size="2", color=MUTED),
                        ),
                        rx.cond(
                            table.has_rows,
                            rx.box(
                                rx.table.root(
                                    rx.el.caption(
                                        table.display_title,
                                        style={"caption_side": "top", "text_align": "left"},
                                    ),
                                    rx.table.header(
                                        rx.table.row(
                                            rx.foreach(
                                                table.columns,
                                                lambda column: rx.table.column_header_cell(column),
                                            ),
                                        ),
                                    ),
                                    rx.table.body(
                                        rx.foreach(
                                            table.rows,
                                            lambda row: rx.table.row(
                                                rx.foreach(
                                                    row,
                                                    lambda cell: rx.table.cell(cell),
                                                ),
                                            ),
                                        ),
                                    ),
                                    width="100%",
                                ),
                                width="100%",
                                overflow_x="auto",
                            ),
                            _empty_state("Table is empty"),
                        ),
                        spacing="2",
                        width="100%",
                        align="start",
                    ),
                    width="100%",
                    variant="surface",
                ),
            ),
            spacing="3",
            width="100%",
        ),
    )


def _images_tab() -> rx.Component:
    return rx.cond(
        StructureState.current_pictures.length() == 0,
        _empty_state("No images detected in this document"),
        rx.grid(
            rx.foreach(
                StructureState.current_pictures,
                lambda pic: rx.card(
                    rx.vstack(
                        rx.cond(
                            pic.has_image,
                            rx.image(
                                src=pic.image_url,
                                width="100%",
                                height="180px",
                                object_fit="contain",
                                border_radius="8px",
                                alt=pic.display_title,
                            ),
                            rx.center(
                                rx.icon("image-off", size=28, color=rx.color("slate", 9)),
                                height="180px",
                                width="100%",
                            ),
                        ),
                        rx.text(pic.display_title, size="1", weight="medium"),
                        rx.cond(
                            pic.has_caption,
                            rx.text(pic.caption, size="1", color=MUTED),
                        ),
                        spacing="1",
                        width="100%",
                        align="start",
                    ),
                    width="100%",
                    variant="surface",
                ),
            ),
            columns=rx.breakpoints(initial="1", sm="2", lg="3"),
            spacing="3",
            width="100%",
        ),
    )


def structure_view() -> rx.Component:
    return rx.vstack(
        rx.heading("Document Analysis", size="4"),
        rx.cond(
            StructureState.available_documents.length() == 0,
            _empty_state("Process a document to view its structure"),
            rx.vstack(
                rx.select(
                    StructureState.available_documents,
                    value=StructureState.selected_document,
                    on_change=StructureState.select_document,
                    placeholder="Select a document...",
                    width="100%",
                    size="3",
                    radius="medium",
                ),
                rx.tabs.root(
                    rx.tabs.list(
                        rx.tabs.trigger(
                            rx.hstack(rx.icon("file-text", size=15), rx.text("Summary", size="2"), spacing="2"),
                            value="summary",
                        ),
                        rx.tabs.trigger(
                            rx.hstack(rx.icon("list-tree", size=15), rx.text("Hierarchy", size="2"), spacing="2"),
                            value="hierarchy",
                        ),
                        rx.tabs.trigger(
                            rx.hstack(rx.icon("table", size=15), rx.text("Tables", size="2"), spacing="2"),
                            value="tables",
                        ),
                        rx.tabs.trigger(
                            rx.hstack(rx.icon("image", size=15), rx.text("Images", size="2"), spacing="2"),
                            value="images",
                        ),
                        width="100%",
                        overflow_x="auto",
                    ),
                    rx.tabs.content(_summary_tab(), value="summary", width="100%"),
                    rx.tabs.content(_hierarchy_tab(), value="hierarchy", width="100%"),
                    rx.tabs.content(_tables_tab(), value="tables", width="100%"),
                    rx.tabs.content(_images_tab(), value="images", width="100%"),
                    default_value="summary",
                    width="100%",
                ),
                spacing="3",
                width="100%",
                align="start",
            ),
        ),
        spacing="3",
        width="100%",
        align="start",
    )

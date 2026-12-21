"""Document Studio tabs rendered from structured, escaped data (no raw HTML)."""
from __future__ import annotations

import reflex as rx

from ..state.structure_state import StructureState

CARD_BG = rx.color_mode_cond(light="#FFFFFF", dark="#161C24")
BORDER_HAIRLINE = rx.color_mode_cond(light="#E5E2DC", dark="#222B36")
TEXT_PRIMARY = rx.color_mode_cond(light="#0F172A", dark="#F1F5F9")
TEXT_MUTED = rx.color_mode_cond(light="#64748B", dark="#94A3B8")
ACCENT_HEX = rx.color_mode_cond(light="#059669", dark="#10B981")
BAR_TRACK = rx.color_mode_cond(light="#E5E2DC", dark="#222B36")


def stat_card(icon_name: str, label: str, value) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.icon(icon_name, size=18, color=ACCENT_HEX),
                padding="0.5em",
                border_radius="8px",
                background=rx.color_mode_cond(
                    light="rgba(5, 150, 105, 0.09)",
                    dark="rgba(16, 185, 129, 0.12)",
                ),
                flex_shrink="0",
            ),
            rx.vstack(
                rx.text(
                    value,
                    size="5",
                    weight="bold",
                    color=TEXT_PRIMARY,
                    class_name="tabular-nums",
                    line_height="1.15",
                ),
                rx.text(label, size="1", color=TEXT_MUTED),
                spacing="0",
                align="start",
            ),
            spacing="3",
            align="center",
        ),
        padding="0.95em 1.05em",
        border=f"1px solid {BORDER_HAIRLINE}",
        border_radius="10px",
        background=CARD_BG,
        width="100%",
    )


def _empty_state(message: str) -> rx.Component:
    return rx.center(
        rx.vstack(
            rx.icon("layers", size=26, color=TEXT_MUTED),
            rx.text(message, size="2", color=TEXT_MUTED, text_align="center"),
            spacing="2",
            align="center",
        ),
        width="100%",
        padding="2.5em 1em",
        border=f"1px solid {BORDER_HAIRLINE}",
        border_radius="10px",
        background=CARD_BG,
    )


def _content_type_row(item) -> rx.Component:
    return rx.hstack(
        rx.text(
            item.label,
            size="2",
            weight="medium",
            color=TEXT_PRIMARY,
            width="150px",
            flex_shrink="0",
            white_space="nowrap",
            overflow="hidden",
            text_overflow="ellipsis",
        ),
        rx.box(
            rx.box(
                width=f"{item.percent}%",
                height="6px",
                border_radius="9999px",
                background=ACCENT_HEX,
            ),
            flex="1",
            height="6px",
            border_radius="9999px",
            background=BAR_TRACK,
            overflow="hidden",
        ),
        rx.text(
            item.count,
            size="2",
            weight="medium",
            color=TEXT_MUTED,
            class_name="tabular-nums",
            width="44px",
            text_align="right",
            flex_shrink="0",
        ),
        spacing="3",
        align="center",
        width="100%",
    )


def _summary_tab() -> rx.Component:
    return rx.vstack(
        rx.grid(
            stat_card("book-open", "Pages", StructureState.current_summary.num_pages),
            stat_card("table", "Tables", StructureState.current_summary.num_tables),
            stat_card("image", "Images", StructureState.current_summary.num_pictures),
            stat_card("type", "Text Items", StructureState.current_summary.num_texts),
            columns=rx.breakpoints(initial="2", lg="4"),
            spacing="3",
            width="100%",
        ),
        rx.box(
            rx.vstack(
                rx.text(
                    "CONTENT TYPES",
                    size="1",
                    weight="medium",
                    color=TEXT_MUTED,
                    letter_spacing="0.06em",
                ),
                rx.cond(
                    StructureState.content_type_items.length() == 0,
                    rx.text("No content type breakdown available.", size="2", color=TEXT_MUTED),
                    rx.vstack(
                        rx.foreach(StructureState.content_type_items, _content_type_row),
                        spacing="3",
                        width="100%",
                    ),
                ),
                spacing="3",
                width="100%",
                align="start",
            ),
            padding="1em 1.15em",
            border=f"1px solid {BORDER_HAIRLINE}",
            border_radius="10px",
            background=CARD_BG,
            width="100%",
        ),
        spacing="3",
        width="100%",
        align="start",
    )


def _hierarchy_tab() -> rx.Component:
    return rx.cond(
        StructureState.current_hierarchy.length() == 0,
        _empty_state("No headings found in this document"),
        rx.vstack(
            rx.input(
                placeholder="Filter headings...",
                value=StructureState.hierarchy_filter,
                on_change=StructureState.set_hierarchy_filter,
                size="2",
                width="100%",
                max_width="340px",
                custom_attrs={"aria-label": "Filter document headings"},
            ),
            rx.cond(
                StructureState.filtered_hierarchy.length() == 0,
                _empty_state("No headings match your filter"),
                rx.box(
                    rx.vstack(
                        rx.foreach(
                            StructureState.filtered_hierarchy,
                            lambda item: rx.hstack(
                                rx.box(
                                    rx.text(
                                        item.text,
                                        size=rx.cond(item.level <= 1, "3", "2"),
                                        weight=rx.cond(item.level <= 2, "bold", "regular"),
                                        color=rx.cond(item.level <= 2, TEXT_PRIMARY, TEXT_MUTED),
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
                                    min_width="0",
                                ),
                                rx.badge(
                                    item.page_str,
                                    size="1",
                                    variant="soft",
                                    color_scheme="jade",
                                    class_name="tabular-nums",
                                ),
                                spacing="2",
                                align="center",
                                width="100%",
                                padding_y="0.45em",
                                border_bottom=f"1px solid {BORDER_HAIRLINE}",
                                class_name="hierarchy-row",
                            ),
                        ),
                        spacing="0",
                        width="100%",
                    ),
                    padding="0.75em 1.1em",
                    border=f"1px solid {BORDER_HAIRLINE}",
                    border_radius="10px",
                    background=CARD_BG,
                    width="100%",
                ),
            ),
            spacing="3",
            width="100%",
            align="start",
        ),
    )


def _tables_tab() -> rx.Component:
    return rx.cond(
        StructureState.current_tables.length() == 0,
        _empty_state("No tables detected in this document"),
        rx.vstack(
            rx.foreach(
                StructureState.current_tables,
                lambda table: rx.box(
                    rx.vstack(
                        rx.heading(table.display_title, size="3", color=TEXT_PRIMARY),
                        rx.cond(
                            table.has_caption,
                            rx.text(table.caption, size="2", color=TEXT_MUTED),
                        ),
                        rx.cond(
                            table.has_rows,
                            rx.box(
                                rx.table.root(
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
                    padding="1em 1.15em",
                    border=f"1px solid {BORDER_HAIRLINE}",
                    border_radius="10px",
                    background=CARD_BG,
                    width="100%",
                ),
            ),
            spacing="3",
            width="100%",
        ),
    )


def _image_lightbox() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.vstack(
                rx.hstack(
                    rx.dialog.title(
                        StructureState.lightbox_title,
                        size="3",
                        weight="bold",
                        color=TEXT_PRIMARY,
                    ),
                    rx.spacer(),
                    rx.dialog.close(
                        rx.icon_button(
                            rx.icon("x", size=15),
                            variant="ghost",
                            color_scheme="gray",
                            size="1",
                            custom_attrs={"aria-label": "Close image preview"},
                        ),
                    ),
                    width="100%",
                    align="center",
                ),
                rx.cond(
                    StructureState.lightbox_url != "",
                    rx.box(
                        rx.image(
                            src=StructureState.lightbox_url,
                            width="100%",
                            max_height="72vh",
                            object_fit="contain",
                            border_radius="8px",
                            alt=StructureState.lightbox_title,
                        ),
                        width="100%",
                        background=rx.color_mode_cond(light="#FAF9F6", dark="#0B0E11"),
                        padding="0.75em",
                        border_radius="8px",
                        border=f"1px solid {BORDER_HAIRLINE}",
                    ),
                ),
                rx.cond(
                    StructureState.lightbox_caption != "",
                    rx.text(
                        StructureState.lightbox_caption,
                        size="2",
                        color=TEXT_MUTED,
                    ),
                ),
                spacing="3",
                width="100%",
            ),
            max_width="860px",
            width="92vw",
            background=CARD_BG,
            border=f"1px solid {BORDER_HAIRLINE}",
        ),
        open=StructureState.lightbox_open,
        on_open_change=StructureState.set_lightbox_open,
    )


def _images_tab() -> rx.Component:
    return rx.cond(
        StructureState.current_pictures.length() == 0,
        _empty_state("No images detected in this document"),
        rx.box(
            _image_lightbox(),
            rx.grid(
                rx.foreach(
                    StructureState.current_pictures,
                    lambda pic: rx.box(
                        rx.vstack(
                            rx.cond(
                                pic.has_image,
                                rx.box(
                                    rx.image(
                                        src=pic.image_url,
                                        width="100%",
                                        height="180px",
                                        object_fit="contain",
                                        border_radius="6px",
                                        alt=pic.display_title,
                                    ),
                                    on_click=lambda: StructureState.open_lightbox(
                                        pic.image_url,
                                        pic.display_title,
                                        rx.cond(pic.has_caption, pic.caption, ""),
                                    ),
                                    cursor="zoom-in",
                                    width="100%",
                                    padding="0.4em",
                                    border_radius="8px",
                                    background=rx.color_mode_cond(
                                        light="#FAF9F6",
                                        dark="#0B0E11",
                                    ),
                                    custom_attrs={"title": "Click to inspect full size"},
                                ),
                                rx.center(
                                    rx.icon("image-off", size=26, color=TEXT_MUTED),
                                    height="180px",
                                    width="100%",
                                    border_radius="8px",
                                    background=rx.color_mode_cond(
                                        light="#FAF9F6",
                                        dark="#0B0E11",
                                    ),
                                ),
                            ),
                            rx.hstack(
                                rx.text(
                                    pic.display_title,
                                    size="2",
                                    weight="medium",
                                    color=TEXT_PRIMARY,
                                    flex="1",
                                    min_width="0",
                                    white_space="nowrap",
                                    overflow="hidden",
                                    text_overflow="ellipsis",
                                ),
                                rx.cond(
                                    pic.has_image,
                                    rx.icon("maximize-2", size=12, color=TEXT_MUTED),
                                ),
                                width="100%",
                                align="center",
                            ),
                            rx.cond(
                                pic.has_caption,
                                rx.text(pic.caption, size="1", color=TEXT_MUTED),
                            ),
                            spacing="2",
                            width="100%",
                            align="start",
                        ),
                        padding="0.85em",
                        border=f"1px solid {BORDER_HAIRLINE}",
                        border_radius="10px",
                        background=CARD_BG,
                        width="100%",
                    ),
                ),
                columns=rx.breakpoints(initial="1", sm="2", lg="3"),
                spacing="3",
                width="100%",
            ),
            width="100%",
        ),
    )


def structure_view() -> rx.Component:
    return rx.vstack(
        rx.cond(
            StructureState.available_document_labels.length() == 0,
            _empty_state("Process a document to inspect its structure, tables, and figures."),
            rx.vstack(
                rx.hstack(
                    rx.select(
                        StructureState.available_document_labels,
                        value=StructureState.selected_document_label,
                        on_change=StructureState.select_document_by_label,
                        placeholder="Select a document...",
                        width="100%",
                        size="2",
                        radius="medium",
                    ),
                    width="100%",
                    max_width="460px",
                ),
                rx.tabs.root(
                    rx.tabs.list(
                        rx.tabs.trigger(
                            rx.hstack(
                                rx.icon("file-text", size=14),
                                rx.text("Summary", size="2"),
                                spacing="2",
                                align="center",
                            ),
                            value="summary",
                        ),
                        rx.tabs.trigger(
                            rx.hstack(
                                rx.icon("list-tree", size=14),
                                rx.text("Hierarchy", size="2"),
                                spacing="2",
                                align="center",
                            ),
                            value="hierarchy",
                        ),
                        rx.tabs.trigger(
                            rx.hstack(
                                rx.icon("table", size=14),
                                rx.text("Tables", size="2"),
                                spacing="2",
                                align="center",
                            ),
                            value="tables",
                        ),
                        rx.tabs.trigger(
                            rx.hstack(
                                rx.icon("image", size=14),
                                rx.text("Images", size="2"),
                                spacing="2",
                                align="center",
                            ),
                            value="images",
                        ),
                        width="100%",
                        overflow_x="auto",
                    ),
                    rx.tabs.content(_summary_tab(), value="summary", width="100%", padding_top="0.75em"),
                    rx.tabs.content(_hierarchy_tab(), value="hierarchy", width="100%", padding_top="0.75em"),
                    rx.tabs.content(_tables_tab(), value="tables", width="100%", padding_top="0.75em"),
                    rx.tabs.content(_images_tab(), value="images", width="100%", padding_top="0.75em"),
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
        max_width="960px",
        margin_x="auto",
        align="start",
    )

"""Layout component: Vellum responsive sidebar, mobile drawer, document cards, and stats."""
from __future__ import annotations

import reflex as rx

from .. import __version__
from ..state.base_state import BaseState
from ..state.upload_state import UploadState
from .upload import upload_zone

# Matte architectural surface tokens (Vellum Dark / Light)
CANVAS_BG = rx.color_mode_cond(light="#FAF9F6", dark="#0B0E11")
SIDEBAR_BG = rx.color_mode_cond(light="#F2F0EB", dark="#11161C")
CARD_BG = rx.color_mode_cond(light="#FFFFFF", dark="#161C24")
BORDER_HAIRLINE = rx.color_mode_cond(light="#E5E2DC", dark="#222B36")
TEXT_PRIMARY = rx.color_mode_cond(light="#0F172A", dark="#F1F5F9")
TEXT_MUTED = rx.color_mode_cond(light="#64748B", dark="#94A3B8")
ACCENT_HEX = rx.color_mode_cond(light="#059669", dark="#10B981")


def _vellum_mark(size: int = 16) -> rx.Component:
    return rx.box(
        rx.icon("file-stack", size=size, color="#FFFFFF"),
        padding="0.4em",
        border_radius="8px",
        background=ACCENT_HEX,
        display="flex",
        align_items="center",
        justify_content="center",
        flex_shrink="0",
    )


def _status_badge(status) -> rx.Component:
    label = rx.cond(
        status == "uploaded",
        "Staged",
        rx.cond(
            status == "queued",
            "Queued",
            rx.cond(
                status == "processing",
                "Parsing",
                rx.cond(
                    status == "indexing",
                    "Indexing",
                    rx.cond(
                        status == "completed",
                        "Indexed",
                        rx.cond(
                            status == "error",
                            "Error",
                            rx.cond(status == "stopped", "Stopped", "Reading"),
                        ),
                    ),
                ),
            ),
        ),
    )
    color = rx.cond(
        status == "completed",
        "jade",
        rx.cond(
            status == "error",
            "red",
            rx.cond(
                status == "uploaded",
                "gray",
                rx.cond(
                    (status == "stopped") | (status == "queued"),
                    "amber",
                    "jade",
                ),
            ),
        ),
    )
    dot_color = rx.cond(
        status == "completed",
        "#10B981",
        rx.cond(
            status == "error",
            "#EF4444",
            rx.cond(
                status == "uploaded",
                "#64748B",
                rx.cond(
                    (status == "stopped") | (status == "queued"),
                    "#F59E0B",
                    "#10B981",
                ),
            ),
        ),
    )
    return rx.badge(
        rx.hstack(
            rx.box(
                width="6px",
                height="6px",
                border_radius="9999px",
                background=dot_color,
                flex_shrink="0",
            ),
            rx.text(label, size="1", weight="medium"),
            spacing="1",
            align="center",
        ),
        color_scheme=color,
        variant="soft",
        size="1",
    )


def _is_active(status) -> rx.Var:
    return (status == "queued") | (status == "processing") | (status == "indexing")


def _is_stoppable(status) -> rx.Var:
    return (status == "queued") | (status == "processing")


def document_card(doc) -> rx.Component:
    is_uploaded = doc.status == "uploaded"
    is_active = _is_active(doc.status)
    is_stoppable = _is_stoppable(doc.status)
    is_indexing = doc.status == "indexing"
    is_completed = doc.status == "completed"
    is_error = doc.status == "error"
    is_stopped = doc.status == "stopped"

    card_actions = rx.cond(
        is_uploaded,
        rx.hstack(
            rx.button(
                "Process",
                on_click=lambda: UploadState.process_document(doc.doc_id),
                color_scheme="jade",
                variant="soft",
                size="1",
            ),
            rx.icon_button(
                rx.icon("trash-2", size=13),
                on_click=lambda: UploadState.clear_document(doc.doc_id),
                variant="ghost",
                color_scheme="gray",
                size="1",
                custom_attrs={"aria-label": "Remove document", "title": "Remove"},
            ),
            spacing="1",
            align="center",
        ),
        rx.cond(
            is_indexing,
            rx.hstack(
                rx.button(
                    "Indexing...",
                    disabled=True,
                    color_scheme="jade",
                    variant="soft",
                    size="1",
                ),
                spacing="1",
                align="center",
            ),
            rx.cond(
                is_stoppable,
                rx.hstack(
                    rx.button(
                        "Stop",
                        on_click=lambda: UploadState.stop_processing(doc.doc_id),
                        color_scheme="amber",
                        variant="soft",
                        size="1",
                    ),
                    rx.icon_button(
                        rx.icon("trash-2", size=13),
                        on_click=lambda: UploadState.clear_document(doc.doc_id),
                        variant="ghost",
                        color_scheme="gray",
                        size="1",
                        custom_attrs={"aria-label": "Remove document", "title": "Remove"},
                    ),
                    spacing="1",
                    align="center",
                ),
                rx.cond(
                    is_error | is_stopped,
                    rx.hstack(
                        rx.button(
                            "Retry",
                            on_click=lambda: UploadState.retry_document(doc.doc_id),
                            color_scheme="amber",
                            variant="soft",
                            size="1",
                        ),
                        rx.icon_button(
                            rx.icon("trash-2", size=13),
                            on_click=lambda: UploadState.clear_document(doc.doc_id),
                            variant="ghost",
                            color_scheme="gray",
                            size="1",
                            custom_attrs={"aria-label": "Remove document", "title": "Remove"},
                        ),
                        spacing="1",
                        align="center",
                    ),
                    rx.hstack(
                        rx.icon_button(
                            rx.icon("refresh-cw", size=13),
                            on_click=lambda: UploadState.process_document(doc.doc_id),
                            variant="ghost",
                            color_scheme="gray",
                            size="1",
                            custom_attrs={"aria-label": "Reprocess document", "title": "Reprocess"},
                        ),
                        rx.icon_button(
                            rx.icon("trash-2", size=13),
                            on_click=lambda: UploadState.clear_document(doc.doc_id),
                            variant="ghost",
                            color_scheme="gray",
                            size="1",
                            custom_attrs={"aria-label": "Remove document", "title": "Remove"},
                        ),
                        spacing="1",
                        align="center",
                    ),
                ),
            ),
        ),
    )

    return rx.box(
        rx.vstack(
            rx.text(
                doc.filename,
                size="2",
                weight="medium",
                color=TEXT_PRIMARY,
                white_space="nowrap",
                overflow="hidden",
                text_overflow="ellipsis",
                min_width="0",
                width="100%",
                custom_attrs={"title": doc.filename},
            ),
            rx.text(
                rx.cond(
                    is_completed,
                    f"{doc.size_display} · {doc.pages} pages · {doc.chunks} chunks",
                    doc.size_display,
                ),
                size="1",
                color=TEXT_MUTED,
                class_name="tabular-nums",
                white_space="nowrap",
                overflow="hidden",
                text_overflow="ellipsis",
                width="100%",
            ),
            rx.cond(
                is_active,
                rx.vstack(
                    rx.progress(
                        value=doc.progress,
                        width="100%",
                        color_scheme="jade",
                        height="4px",
                        custom_attrs={"aria-label": "Document processing progress"},
                    ),
                    rx.text(
                        doc.message,
                        size="1",
                        color=TEXT_MUTED,
                        white_space="nowrap",
                        overflow="hidden",
                        text_overflow="ellipsis",
                        width="100%",
                    ),
                    spacing="1",
                    width="100%",
                ),
            ),
            rx.cond(
                is_error,
                rx.text(
                    doc.error_message,
                    size="1",
                    color=rx.color("red", 11),
                    line_height="1.35",
                ),
            ),
            rx.hstack(
                _status_badge(doc.status),
                rx.spacer(),
                card_actions,
                width="100%",
                align="center",
                padding_top="2px",
            ),
            spacing="1",
            width="100%",
        ),
        padding="0.75em 0.85em",
        border=f"1px solid {BORDER_HAIRLINE}",
        border_radius="10px",
        background=CARD_BG,
        width="100%",
    )


def _stat_tile(value, label: str) -> rx.Component:
    return rx.vstack(
        rx.text(
            value,
            size="2",
            weight="bold",
            color=TEXT_PRIMARY,
            class_name="tabular-nums",
            white_space="nowrap",
        ),
        rx.text(
            label,
            size="1",
            color=TEXT_MUTED,
            white_space="nowrap",
        ),
        align="center",
        spacing="0",
        flex="1",
        min_width="0",
    )


def _brand_header(show_theme_toggle: bool = True) -> rx.Component:
    items: list[rx.Component] = [
        _vellum_mark(16),
        rx.vstack(
            rx.heading("Vellum", size="3", weight="bold", color=TEXT_PRIMARY, line_height="1.15"),
            rx.text("Document Studio", size="1", color=TEXT_MUTED, line_height="1.15"),
            spacing="0",
            align="start",
        ),
        rx.spacer(),
    ]
    if show_theme_toggle:
        items.append(
            rx.icon_button(
                rx.color_mode_cond(
                    light=rx.icon("moon", size=14),
                    dark=rx.icon("sun", size=14),
                ),
                on_click=rx.toggle_color_mode,
                variant="outline",
                color_scheme="gray",
                size="1",
                custom_attrs={"aria-label": "Toggle color mode", "title": "Toggle theme"},
            )
        )
    return rx.hstack(
        *items,
        spacing="2",
        align="center",
        width="100%",
    )


def _sidebar_body(upload_id: str = "upload_files") -> rx.Component:
    doc_list = rx.cond(
        UploadState.has_documents,
        rx.vstack(
            rx.hstack(
                rx.text(
                    f"DOCUMENTS ({UploadState.documents.length()})",
                    size="1",
                    weight="medium",
                    color=TEXT_MUTED,
                    letter_spacing="0.06em",
                    class_name="tabular-nums",
                ),
                width="100%",
                align="center",
            ),
            rx.foreach(UploadState.documents, document_card),
            spacing="2",
            width="100%",
        ),
        rx.vstack(
            rx.icon("layers", size=22, color=TEXT_MUTED),
            rx.text("No documents yet", size="2", weight="medium", color=TEXT_PRIMARY),
            rx.text("Drop files above to get started", size="1", color=TEXT_MUTED),
            align="center",
            justify="center",
            width="100%",
            padding_y="1.5em",
            spacing="1",
        ),
    )

    return rx.vstack(
        _brand_header(show_theme_toggle=True),
        upload_zone(upload_id),
        rx.cond(
            UploadState.broker_degraded,
            rx.hstack(
                rx.icon("triangle-alert", size=13, color=rx.color("red", 9)),
                rx.text("Worker connection issue.", size="1", color=rx.color("red", 11)),
                spacing="2",
                align="center",
                padding="0.45em 0.6em",
                border_radius="8px",
                background=rx.color("red", 3),
                width="100%",
                custom_attrs={"role": "alert"},
            ),
        ),
        rx.box(
            doc_list,
            flex="1",
            min_height="0",
            overflow_y="auto",
            width="100%",
        ),
        rx.cond(
            UploadState.has_documents,
            rx.vstack(
                rx.cond(
                    UploadState.has_pending_documents,
                    rx.button(
                        f"Process All ({UploadState.pending_document_count})",
                        on_click=UploadState.process_all_documents,
                        disabled=UploadState.is_processing_any,
                        color_scheme="jade",
                        size="2",
                        width="100%",
                    ),
                ),
                rx.cond(
                    UploadState.confirm_clear,
                    rx.hstack(
                        rx.button(
                            "Confirm Clear",
                            on_click=UploadState.clear_all_documents,
                            color_scheme="red",
                            variant="soft",
                            size="1",
                            flex="1",
                        ),
                        rx.button(
                            "Cancel",
                            on_click=UploadState.cancel_clear_all,
                            variant="ghost",
                            color_scheme="gray",
                            size="1",
                            flex="1",
                        ),
                        spacing="2",
                        width="100%",
                    ),
                    rx.button(
                        rx.hstack(
                            rx.icon("trash-2", size=13),
                            rx.text("Clear", size="1", weight="medium"),
                            spacing="1",
                            align="center",
                        ),
                        on_click=UploadState.request_clear_all,
                        variant="ghost",
                        color_scheme="gray",
                        size="1",
                        width="100%",
                    ),
                ),
                spacing="2",
                width="100%",
            ),
        ),
        rx.box(height="1px", width="100%", background=BORDER_HAIRLINE),
        rx.hstack(
            _stat_tile(UploadState.document_stats.total_files, "Files"),
            _stat_tile(UploadState.document_stats.total_size_display, "Size"),
            _stat_tile(UploadState.document_stats.total_pages, "Pages"),
            _stat_tile(UploadState.document_stats.vector_count, "Chunks"),
            width="100%",
            spacing="1",
            align="center",
        ),
        rx.hstack(
            rx.text(
                f"Session {BaseState.session_id[:8]}",
                size="1",
                color=TEXT_MUTED,
                class_name="font-mono",
                font_size="10px",
            ),
            rx.spacer(),
            rx.text(
                f"v{__version__}",
                size="1",
                color=TEXT_MUTED,
                class_name="font-mono",
                font_size="10px",
            ),
            width="100%",
            align="center",
        ),
        spacing="3",
        height="100%",
        padding="1em",
        width="100%",
    )


def sidebar() -> rx.Component:
    return rx.box(
        _sidebar_body("upload_files"),
        display=rx.breakpoints(initial="none", md="flex"),
        flex_direction="column",
        width="310px",
        max_width="310px",
        height="100dvh",
        position="sticky",
        top="0",
        left="0",
        background=SIDEBAR_BG,
        border_right=f"1px solid {BORDER_HAIRLINE}",
        overflow="hidden",
        flex_shrink="0",
    )


def mobile_topbar() -> rx.Component:
    return rx.box(
        rx.hstack(
            _vellum_mark(15),
            rx.vstack(
                rx.heading("Vellum", size="3", weight="bold", color=TEXT_PRIMARY, line_height="1.15"),
                rx.text("Document Studio", size="1", color=TEXT_MUTED, line_height="1.15"),
                spacing="0",
                align="start",
            ),
            rx.spacer(),
            rx.icon_button(
                rx.color_mode_cond(
                    light=rx.icon("moon", size=14),
                    dark=rx.icon("sun", size=14),
                ),
                on_click=rx.toggle_color_mode,
                variant="outline",
                color_scheme="gray",
                size="2",
                custom_attrs={"aria-label": "Toggle color mode", "title": "Toggle theme"},
            ),
            rx.drawer.root(
                rx.drawer.trigger(
                    rx.button(
                        rx.hstack(
                            rx.icon("files", size=14),
                            rx.text(
                                f"Documents ({UploadState.documents.length()})",
                                size="1",
                                weight="medium",
                                class_name="tabular-nums",
                            ),
                            spacing="1",
                            align="center",
                        ),
                        variant="outline",
                        color_scheme="gray",
                        size="2",
                        on_click=UploadState.set_mobile_drawer_open(True),
                    ),
                ),
                rx.drawer.overlay(z_index="50"),
                rx.drawer.portal(
                    rx.drawer.content(
                        rx.box(
                            _sidebar_body("upload_files_mobile"),
                            height="100%",
                            width="100%",
                            background=SIDEBAR_BG,
                        ),
                        top="0",
                        left="0",
                        height="100%",
                        width="min(88vw, 330px)",
                        background=SIDEBAR_BG,
                        border_right=f"1px solid {BORDER_HAIRLINE}",
                        z_index="51",
                    ),
                ),
                open=UploadState.mobile_drawer_open,
                on_open_change=UploadState.set_mobile_drawer_open,
                direction="left",
            ),
            align="center",
            width="100%",
            spacing="2",
        ),
        display=rx.breakpoints(initial="block", md="none"),
        width="100%",
        padding="0.75em 1em",
        background=SIDEBAR_BG,
        border_bottom=f"1px solid {BORDER_HAIRLINE}",
        flex_shrink="0",
    )


def layout(content: rx.Component) -> rx.Component:
    return rx.flex(
        mobile_topbar(),
        sidebar(),
        rx.box(
            content,
            id="main-content",
            flex="1",
            min_width="0",
            padding=rx.breakpoints(initial="0.75em", md="1em 1.5em"),
            overflow_y=rx.breakpoints(initial="auto", md="hidden"),
            height=rx.breakpoints(initial="calc(100dvh - 58px)", md="100dvh"),
            background=CANVAS_BG,
        ),
        direction=rx.breakpoints(initial="column", md="row"),
        align_items="stretch",
        min_height="100dvh",
        width="100%",
        background=CANVAS_BG,
    )

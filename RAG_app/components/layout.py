"""Layout component: responsive sidebar with document cards and stats."""
from __future__ import annotations

import reflex as rx

from .. import __version__
from ..state.base_state import BaseState
from ..state.upload_state import UploadState
from .upload import upload_zone

MUTED = rx.color("slate", 11)


def _status_badge(status) -> rx.Component:
    label = rx.cond(
        status == "uploaded",
        "Ready",
        rx.cond(
            status == "queued",
            "Queued",
            rx.cond(
                status == "processing",
                "Processing",
                rx.cond(
                    status == "indexing",
                    "Indexing",
                    rx.cond(
                        status == "completed",
                        "Ready to chat",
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
        "green",
        rx.cond(
            status == "error",
            "red",
            rx.cond(
                status == "uploaded",
                "gray",
                rx.cond(status == "stopped", "amber", "orange"),
            ),
        ),
    )
    return rx.badge(label, color_scheme=color, variant="soft", size="1")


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

    primary_action = rx.cond(
        is_uploaded,
        rx.button(
            rx.hstack(rx.icon("play", size=12), rx.text("Process", size="1"), spacing="1"),
            on_click=lambda: UploadState.process_document(doc.doc_id),
            color_scheme="orange",
            size="1",
            flex="1",
        ),
        rx.cond(
            is_indexing,
            rx.button(
                rx.hstack(rx.icon("loader", size=12), rx.text("Indexing...", size="1"), spacing="1"),
                disabled=True,
                color_scheme="orange",
                variant="soft",
                size="1",
                flex="1",
            ),
            rx.cond(
                is_stoppable,
                rx.button(
                    rx.hstack(rx.icon("square", size=12), rx.text("Stop", size="1"), spacing="1"),
                    on_click=lambda: UploadState.stop_processing(doc.doc_id),
                    color_scheme="amber",
                    size="1",
                    flex="1",
                ),
                rx.cond(
                    is_error | is_stopped,
                rx.button(
                    rx.hstack(rx.icon("rotate-ccw", size=12), rx.text("Retry", size="1"), spacing="1"),
                    on_click=lambda: UploadState.retry_document(doc.doc_id),
                    color_scheme="blue",
                    size="1",
                    flex="1",
                ),
                rx.button(
                    rx.hstack(rx.icon("refresh-cw", size=12), rx.text("Reprocess", size="1"), spacing="1"),
                    on_click=lambda: UploadState.process_document(doc.doc_id),
                    color_scheme="orange",
                    variant="soft",
                    size="1",
                    flex="1",
                ),
            ),
        ),
        ),
    )

    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.icon("file-text", size=15, color=rx.color("orange", 9)),
                rx.text(doc.filename, size="2", weight="medium", truncate=True, flex="1"),
                _status_badge(doc.status),
                spacing="2",
                align="center",
                width="100%",
            ),
            rx.hstack(
                rx.text(f"{doc.size_mb} MB", size="1", color=MUTED),
                rx.spacer(),
                rx.text(
                    rx.cond(
                        is_uploaded,
                        "Staged",
                        rx.cond(is_completed, f"{doc.pages} pages", ""),
                    ),
                    size="1",
                    color=MUTED,
                ),
                width="100%",
            ),
            rx.cond(
                is_active,
                rx.vstack(
                    rx.progress(
                        value=doc.progress,
                        width="100%",
                        color_scheme="orange",
                        height="6px",
                        custom_attrs={"aria-label": "Document processing progress"},
                    ),
                    rx.text(doc.message, size="1", color=MUTED),
                    spacing="1",
                    width="100%",
                ),
            ),
            rx.cond(
                is_completed,
                rx.text(
                    f"{doc.pages} pages • {doc.chunks} chunks",
                    size="1",
                    color=MUTED,
                ),
            ),
            rx.cond(
                is_error,
                rx.text(doc.error_message, size="1", color=rx.color("red", 11)),
            ),
            rx.hstack(
                primary_action,
                rx.icon_button(
                    rx.icon("trash-2", size=13),
                    on_click=lambda: UploadState.clear_document(doc.doc_id),
                    variant="soft",
                    color_scheme="red",
                    size="1",
                    custom_attrs={"aria-label": "Remove document"},
                ),
                spacing="2",
                width="100%",
            ),
            spacing="2",
            width="100%",
        ),
        padding="0.75em",
        variant="surface",
        width="100%",
    )


def _stat_tile(icon: str, value, label: str, color: str) -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.icon(icon, size=16, color=color),
            rx.text(value, size="4", weight="bold"),
            rx.text(label, size="1", color=MUTED),
            align="center",
            spacing="1",
        ),
        padding="0.6em",
        variant="ghost",
        width="100%",
    )


def sidebar() -> rx.Component:
    doc_list = rx.cond(
        UploadState.has_documents,
        rx.vstack(
            rx.hstack(
                rx.heading("Documents", size="2"),
                rx.badge(UploadState.documents.length(), size="1", variant="soft"),
                spacing="2",
                align="center",
                width="100%",
            ),
            rx.foreach(UploadState.documents, document_card),
            spacing="2",
            width="100%",
        ),
        rx.vstack(
            rx.icon("file-search", size=28, color=rx.color("slate", 9)),
            rx.text("No documents yet", size="2", weight="medium"),
            rx.text("Upload files above to get started", size="1", color=MUTED),
            align="center",
            justify="center",
            width="100%",
            padding_y="1.5em",
            spacing="1",
        ),
    )

    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.box(
                    rx.icon("bot", size=22, color="white"),
                    padding="0.4em",
                    border_radius="10px",
                    background=rx.color("orange", 9),
                ),
                rx.vstack(
                    rx.heading("RAG AI", size="4", weight="bold"),
                    rx.text("Document intelligence", size="1", color=MUTED),
                    spacing="0",
                    align="start",
                ),
                spacing="3",
                align="center",
                width="100%",
            ),
            rx.divider(),
            upload_zone(),
            rx.cond(
                UploadState.broker_degraded,
                rx.hstack(
                    rx.icon("triangle-alert", size=14, color=rx.color("red", 9)),
                    rx.text(
                        "Worker connection issue. Processing may be delayed.",
                        size="1",
                        color=rx.color("red", 11),
                    ),
                    spacing="2",
                    align="center",
                    padding="0.5em",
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
                max_height=rx.breakpoints(initial="320px", md="none"),
                overflow_y="auto",
                width="100%",
            ),
            rx.divider(),
            rx.cond(
                UploadState.has_documents,
                rx.hstack(
                    rx.button(
                        rx.hstack(rx.icon("play", size=13), rx.text("Process All", size="1"), spacing="2"),
                        on_click=UploadState.process_all_documents,
                        disabled=UploadState.is_processing_any,
                        color_scheme="orange",
                        size="2",
                        flex="1",
                    ),
                    rx.cond(
                        UploadState.confirm_clear,
                        rx.hstack(
                            rx.button(
                                "Confirm",
                                on_click=UploadState.clear_all_documents,
                                color_scheme="red",
                                size="2",
                            ),
                            rx.button(
                                "Cancel",
                                on_click=UploadState.cancel_clear_all,
                                variant="ghost",
                                size="2",
                            ),
                            spacing="1",
                        ),
                        rx.button(
                            rx.hstack(rx.icon("trash-2", size=13), rx.text("Clear All", size="1"), spacing="2"),
                            on_click=UploadState.request_clear_all,
                            variant="soft",
                            color_scheme="red",
                            size="2",
                        ),
                    ),
                    spacing="2",
                    width="100%",
                    align="center",
                ),
            ),
            rx.grid(
                _stat_tile("file-text", UploadState.document_stats.total_files, "Files", "orange"),
                _stat_tile(
                    "hard-drive",
                    f"{UploadState.document_stats.total_size_mb} MB",
                    "Size",
                    "sky",
                ),
                _stat_tile("book-open", UploadState.document_stats.total_pages, "Pages", "grass"),
                _stat_tile("layers", UploadState.document_stats.vector_count, "Chunks", "violet"),
                columns="2",
                spacing="2",
                width="100%",
                display=rx.breakpoints(initial="none", md="grid"),
            ),
            rx.hstack(
                rx.text(
                    f"Session: {BaseState.session_id[:8]}...",
                    size="1",
                    color=MUTED,
                ),
                rx.spacer(),
                rx.icon_button(
                    rx.color_mode_cond(
                        light=rx.icon("moon", size=15),
                        dark=rx.icon("sun", size=15),
                    ),
                    on_click=rx.toggle_color_mode,
                    variant="ghost",
                    color_scheme="orange",
                    size="1",
                    custom_attrs={"aria-label": "Toggle color mode"},
                ),
                rx.text(f"v{__version__}", size="1", color=MUTED),
                width="100%",
                align="center",
                spacing="2",
            ),
            spacing="3",
            height="100%",
            padding="1.25em",
            width="100%",
        ),
        width=rx.breakpoints(initial="100%", md="360px"),
        max_width=rx.breakpoints(initial="100%", md="360px"),
        height=rx.breakpoints(initial="auto", md="100dvh"),
        position=rx.breakpoints(initial="relative", md="sticky"),
        top="0",
        left="0",
        background=rx.color_mode_cond(
            light=rx.color("slate", 2),
            dark=rx.color("slate", 1),
        ),
        border_right=f"1px solid {rx.color('slate', 4)}",
        overflow="hidden",
        flex_shrink="0",
        order=rx.breakpoints(initial="2", md="0"),
    )


def layout(content: rx.Component) -> rx.Component:
    return rx.flex(
        rx.el.a(
            "Skip to content",
            href="#main-content",
            class_name="skip-link",
        ),
        sidebar(),
        rx.box(
            content,
            id="main-content",
            flex="1",
            min_width="0",
            padding="1.25em",
            overflow_y="auto",
            height=rx.breakpoints(initial="auto", md="100dvh"),
            order=rx.breakpoints(initial="1", md="0"),
            background=rx.color_mode_cond(
                light=rx.color("slate", 1),
                dark=rx.color("slate", 2),
            ),
        ),
        direction=rx.breakpoints(initial="column", md="row"),
        align_items="start",
        min_height="100dvh",
        width="100%",
    )

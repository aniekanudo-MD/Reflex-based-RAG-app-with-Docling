"""Reusable upload dropzone component."""
from __future__ import annotations

import reflex as rx

from ..core.config import get_settings
from ..state.upload_state import UploadState


def upload_zone() -> rx.Component:
    """Single upload widget bound to the session-scoped upload handler."""
    return rx.upload(
        rx.vstack(
            rx.icon("cloud-upload", size=28, color=rx.color("orange", 9)),
            rx.text("Drop files or click to browse", size="2", weight="medium"),
            rx.text(
                "PDF, DOCX, PPTX, HTML",
                size="1",
                color=rx.color("slate", 11),
            ),
            spacing="2",
            align="center",
            justify="center",
            width="100%",
        ),
        id="upload_files",
        border=f"2px dashed {rx.color('orange', 7)}",
        border_radius="12px",
        padding="1.25em",
        multiple=True,
        accept={
            "application/pdf": [".pdf"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": [".pptx"],
            "text/html": [".html", ".htm"],
        },
        max_files=get_settings().max_files_per_session,
        max_size=get_settings().max_upload_bytes,
        width="100%",
        class_name="upload-zone",
        on_drop=UploadState.handle_upload(rx.upload_files(upload_id="upload_files")),
        _hover={
            "border_color": rx.color("orange", 9),
            "background": rx.color("orange", 2),
        },
    )

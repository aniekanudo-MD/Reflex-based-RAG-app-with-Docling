"""Reusable upload dropzone component."""
from __future__ import annotations

import reflex as rx

from ..core.config import get_settings
from ..state.upload_state import UploadState

_FORMAT_CHIPS = ("PDF", "DOCX", "PPTX", "HTML")


def _format_chip(label: str) -> rx.Component:
    return rx.box(
        rx.text(
            label,
            size="1",
            weight="medium",
            color=rx.color_mode_cond(light="#57534E", dark="#94A3B8"),
            class_name="font-mono",
            font_size="10px",
            letter_spacing="0.04em",
        ),
        padding="2px 7px",
        border_radius="5px",
        border=rx.color_mode_cond(
            light="1px solid #E5E2DC",
            dark="1px solid #222B36",
        ),
        background=rx.color_mode_cond(
            light="#FAF9F6",
            dark="#0B0E11",
        ),
    )


def upload_zone(upload_id: str = "upload_files") -> rx.Component:
    """Single upload widget bound to the session-scoped upload handler."""
    return rx.upload(
        rx.vstack(
            rx.icon(
                "cloud-upload",
                size=24,
                color=rx.color_mode_cond(light="#059669", dark="#10B981"),
            ),
            rx.hstack(
                rx.text(
                    "Drop files or",
                    size="2",
                    weight="medium",
                    color=rx.color_mode_cond(light="#334155", dark="#CBD5E1"),
                ),
                rx.text(
                    "browse",
                    size="2",
                    weight="medium",
                    color=rx.color_mode_cond(light="#059669", dark="#10B981"),
                ),
                spacing="1",
                align="center",
            ),
            rx.hstack(
                *[_format_chip(fmt) for fmt in _FORMAT_CHIPS],
                spacing="1",
                justify="center",
                wrap="wrap",
            ),
            spacing="2",
            align="center",
            justify="center",
            width="100%",
        ),
        id=upload_id,
        border=rx.color_mode_cond(
            light="1.5px dashed #D6D3CC",
            dark="1.5px dashed #2A3544",
        ),
        border_radius="10px",
        padding="1.15em 0.9em",
        background=rx.color_mode_cond(
            light="#FAF9F6",
            dark="#161C24",
        ),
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
        cursor="pointer",
        class_name="upload-zone",
        on_drop=UploadState.handle_upload(rx.upload_files(upload_id=upload_id)),
        _hover={
            "border_color": rx.color_mode_cond(light="#059669", dark="#10B981"),
            "background": rx.color_mode_cond(
                light="rgba(5, 150, 105, 0.05)",
                dark="rgba(16, 185, 129, 0.07)",
            ),
        },
    )

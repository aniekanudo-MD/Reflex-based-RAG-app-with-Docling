"""Dashboard page: Vellum main workspace with segmented header switcher."""
from __future__ import annotations

import reflex as rx

from ..components.chat import chat_interface
from ..components.layout import layout
from ..components.structure import structure_view
from ..state.chat_state import ChatState
from ..state.structure_state import StructureState
from ..state.upload_state import UploadState

BORDER_HAIRLINE = rx.color_mode_cond(light="#E5E2DC", dark="#222B36")
SURFACE_PILL = rx.color_mode_cond(light="#F2F0EB", dark="#11161C")
ACTIVE_PILL = rx.color_mode_cond(light="#FFFFFF", dark="#1E2530")
TEXT_PRIMARY = rx.color_mode_cond(light="#0F172A", dark="#F1F5F9")
TEXT_MUTED = rx.color_mode_cond(light="#64748B", dark="#94A3B8")
ACCENT_HEX = rx.color_mode_cond(light="#059669", dark="#10B981")


def _segmented_switcher() -> rx.Component:
    is_chat = StructureState.active_tab == "chat"
    is_studio = StructureState.active_tab == "structure"

    return rx.hstack(
        rx.button(
            rx.hstack(
                rx.cond(
                    is_chat,
                    rx.box(
                        width="6px",
                        height="6px",
                        border_radius="9999px",
                        background=ACCENT_HEX,
                    ),
                ),
                rx.text("Chat", size="2", weight="medium"),
                spacing="2",
                align="center",
            ),
            on_click=lambda: StructureState.set_active_tab("chat"),
            variant="ghost",
            size="1",
            margin="0",
            padding="0.4em 0.9em",
            border_radius="7px",
            background=rx.cond(is_chat, ACTIVE_PILL, "transparent"),
            color=rx.cond(is_chat, TEXT_PRIMARY, TEXT_MUTED),
            border=rx.cond(is_chat, f"1px solid {BORDER_HAIRLINE}", "1px solid transparent"),
            cursor="pointer",
            custom_attrs={"role": "tab", "aria-selected": is_chat},
        ),
        rx.button(
            rx.hstack(
                rx.cond(
                    is_studio,
                    rx.box(
                        width="6px",
                        height="6px",
                        border_radius="9999px",
                        background=ACCENT_HEX,
                    ),
                ),
                rx.text("Document Studio", size="2", weight="medium"),
                spacing="2",
                align="center",
            ),
            on_click=lambda: StructureState.set_active_tab("structure"),
            variant="ghost",
            size="1",
            margin="0",
            padding="0.4em 0.9em",
            border_radius="7px",
            background=rx.cond(is_studio, ACTIVE_PILL, "transparent"),
            color=rx.cond(is_studio, TEXT_PRIMARY, TEXT_MUTED),
            border=rx.cond(is_studio, f"1px solid {BORDER_HAIRLINE}", "1px solid transparent"),
            cursor="pointer",
            custom_attrs={"role": "tab", "aria-selected": is_studio},
        ),
        spacing="1",
        padding="3px",
        border_radius="9px",
        background=SURFACE_PILL,
        border=f"1px solid {BORDER_HAIRLINE}",
        align="center",
        custom_attrs={"role": "tablist", "aria-label": "Workspace views"},
    )


def _header_actions() -> rx.Component:
    return rx.hstack(
        rx.cond(
            UploadState.has_completed_documents,
            rx.badge(
                rx.hstack(
                    rx.box(
                        width="6px",
                        height="6px",
                        border_radius="9999px",
                        background=ACCENT_HEX,
                    ),
                    rx.text(
                        rx.cond(
                            UploadState.completed_document_count == 1,
                            "1 doc ready",
                            f"{UploadState.completed_document_count} docs ready",
                        ),
                        size="1",
                        weight="medium",
                        class_name="tabular-nums",
                    ),
                    spacing="1",
                    align="center",
                ),
                color_scheme="jade",
                variant="soft",
                size="1",
            ),
        ),
        rx.cond(
            (StructureState.active_tab == "chat") & (ChatState.chat_history.length() > 0),
            rx.cond(
                ChatState.confirm_clear,
                rx.hstack(
                    rx.button(
                        "Confirm",
                        on_click=ChatState.clear_history,
                        color_scheme="red",
                        variant="soft",
                        size="1",
                    ),
                    rx.button(
                        "Cancel",
                        on_click=ChatState.cancel_clear_history,
                        variant="ghost",
                        color_scheme="gray",
                        size="1",
                    ),
                    spacing="1",
                    align="center",
                ),
                rx.button(
                    rx.hstack(
                        rx.icon("trash-2", size=12),
                        rx.text("Clear", size="1", weight="medium"),
                        spacing="1",
                        align="center",
                    ),
                    on_click=ChatState.request_clear_history,
                    variant="ghost",
                    color_scheme="gray",
                    size="1",
                ),
            ),
        ),
        spacing="2",
        align="center",
    )


def index() -> rx.Component:
    return layout(
        rx.vstack(
            rx.hstack(
                rx.box(flex="1", display=rx.breakpoints(initial="none", md="block")),
                _segmented_switcher(),
                rx.box(
                    _header_actions(),
                    flex="1",
                    display="flex",
                    justify_content="flex-end",
                ),
                width="100%",
                align="center",
                padding_bottom="0.5em",
                border_bottom=f"1px solid {BORDER_HAIRLINE}",
                flex_shrink="0",
            ),
            rx.box(
                rx.cond(
                    StructureState.active_tab == "chat",
                    rx.box(
                        chat_interface(),
                        height="100%",
                        min_height="0",
                        width="100%",
                    ),
                    rx.box(
                        structure_view(),
                        height="100%",
                        overflow_y="auto",
                        padding_right="0.25em",
                        width="100%",
                    ),
                ),
                flex="1",
                min_height="0",
                width="100%",
            ),
            width="100%",
            height="100%",
            min_height="0",
            spacing="3",
        ),
    )

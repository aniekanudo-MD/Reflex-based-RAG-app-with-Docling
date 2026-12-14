"""Dashboard page: main RAG interface."""
from __future__ import annotations

import reflex as rx

from ..components.chat import chat_interface
from ..components.layout import layout
from ..components.structure import structure_view
from ..state.structure_state import StructureState


def index() -> rx.Component:
    return layout(
        rx.vstack(
            rx.tabs.root(
                rx.tabs.list(
                    rx.tabs.trigger(
                        rx.hstack(rx.icon("message-square", size=16), rx.text("Chat", size="2"), spacing="2"),
                        value="chat",
                    ),
                    rx.tabs.trigger(
                        rx.hstack(rx.icon("bar-chart-3", size=16), rx.text("Analysis", size="2"), spacing="2"),
                        value="structure",
                        on_click=StructureState.load_available_documents,
                    ),
                    justify="center",
                    width="100%",
                ),
                rx.tabs.content(
                    rx.box(
                        chat_interface(),
                        height="calc(100dvh - 120px)",
                        min_height="420px",
                        width="100%",
                    ),
                    value="chat",
                    width="100%",
                    height="100%",
                ),
                rx.tabs.content(
                    rx.box(
                        structure_view(),
                        on_mount=StructureState.load_available_documents,
                        height="calc(100dvh - 120px)",
                        min_height="420px",
                        overflow_y="auto",
                        padding_right="0.25em",
                        width="100%",
                    ),
                    value="structure",
                    width="100%",
                    height="100%",
                ),
                default_value="chat",
                width="100%",
                flex="1",
                min_height="0",
            ),
            width="100%",
            max_width="1280px",
            margin_x="auto",
            height="100%",
            spacing="0",
            min_height="0",
        ),
    )

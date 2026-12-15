"""Dashboard page: main RAG interface."""
from __future__ import annotations

import reflex as rx

from ..components.chat import chat_interface
from ..components.layout import layout
from ..components.structure import structure_view
from ..state.structure_state import StructureState


def index() -> rx.Component:
    return layout(
        rx.tabs.root(
            rx.tabs.list(
                rx.tabs.trigger("Chat", value="chat"),
                rx.tabs.trigger("Analysis", value="structure", on_click=StructureState.load_available_documents),
                justify="center",
                width="100%",
                max_width="360px",
                margin_x="auto",
                margin_bottom="0.5em",
            ),
            rx.tabs.content(
                rx.box(
                    chat_interface(),
                    height="100%",
                    min_height="0",
                    width="100%",
                ),
                value="chat",
                width="100%",
                flex="1",
                min_height="0",
                display="flex",
                flex_direction="column",
            ),
            rx.tabs.content(
                rx.box(
                    structure_view(),
                    on_mount=StructureState.load_available_documents,
                    height="100%",
                    overflow_y="auto",
                    padding_right="0.25em",
                    width="100%",
                ),
                value="structure",
                width="100%",
                flex="1",
                min_height="0",
                display="flex",
                flex_direction="column",
            ),
            default_value="chat",
            width="100%",
            height=rx.breakpoints(initial="78dvh", md="100%"),
            flex="1",
            min_height="0",
            display="flex",
            flex_direction="column",
        ),
    )

"""Chat component: Claude-like conversational interface with streaming."""
from __future__ import annotations

import reflex as rx

from ..state.chat_state import ChatState

MUTED = rx.color("slate", 11)


def message_bubble(msg) -> rx.Component:
    is_user = msg.role == "user"
    assistant_content = rx.cond(
        msg.content == "",
        rx.hstack(
            rx.spinner(size="1", color="orange"),
            rx.text("Thinking...", size="2", color=MUTED),
            spacing="2",
            align="center",
        ),
        rx.markdown(msg.content, use_raw=False, class_name="markdown-body"),
    )

    return rx.cond(
        is_user,
        rx.hstack(
            rx.spacer(),
            rx.box(
                rx.markdown(msg.content, use_raw=False, class_name="markdown-body"),
                background=rx.color_mode_cond(
                    light=rx.color("slate", 3),
                    dark=rx.color("slate", 4),
                ),
                border_radius="16px",
                padding="0.65em 1em",
                max_width="min(85%, 780px)",
            ),
            align="start",
            width="100%",
            spacing="3",
        ),
        rx.vstack(
            rx.hstack(
                rx.box(
                    rx.icon("sparkles", size=13, color=rx.color("orange", 9)),
                    padding="0.3em",
                    border_radius="8px",
                    background=rx.color("orange", 3),
                    flex_shrink="0",
                ),
                rx.box(assistant_content, flex="1", min_width="0"),
                spacing="3",
                align="start",
                width="100%",
            ),
            rx.cond(
                msg.citations.length() > 0,
                rx.flex(
                    rx.foreach(
                        msg.citations,
                        lambda citation: rx.badge(
                            citation.label,
                            size="1",
                            color_scheme="orange",
                            variant="soft",
                        ),
                    ),
                    wrap="wrap",
                    spacing="2",
                    padding_left="2.2em",
                ),
            ),
            spacing="2",
            align="start",
            width="100%",
        ),
    )


def welcome_state() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.icon("sparkles", size=34, color=rx.color("orange", 9)),
            padding="0.8em",
            border_radius="16px",
            background=rx.color("orange", 3),
        ),
        rx.heading("How can I help with your documents?", size="6", weight="bold"),
        rx.text(
            "Upload files, then ask questions with cited answers.",
            color=MUTED,
            size="3",
            text_align="center",
        ),
        rx.text(
            "Summarize, compare, and extract tables or images from your files.",
            color=MUTED,
            size="2",
            text_align="center",
        ),
        width="100%",
        height="100%",
        align="center",
        justify="center",
        spacing="3",
    )


def chat_interface() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.hstack(
                rx.icon("message-square-text", size=17, color=rx.color("orange", 9)),
                rx.heading("Knowledge Assistant", size="3", weight="medium"),
                spacing="2",
                align="center",
            ),
            rx.spacer(),
            rx.cond(
                ChatState.is_streaming,
                rx.button(
                    rx.hstack(rx.icon("square", size=11), rx.text("Stop", size="1"), spacing="2"),
                    on_click=ChatState.cancel_streaming,
                    variant="soft",
                    color_scheme="amber",
                    size="1",
                ),
            ),
            rx.button(
                rx.hstack(rx.icon("trash-2", size=12), rx.text("Clear", size="1"), spacing="2"),
                on_click=ChatState.clear_history,
                variant="ghost",
                color_scheme="gray",
                size="1",
            ),
            width="100%",
            align="center",
            spacing="2",
            padding_bottom="0.5em",
        ),
        rx.divider(),
        rx.box(
            rx.cond(
                ChatState.chat_history.length() == 0,
                welcome_state(),
                rx.auto_scroll(
                    rx.vstack(
                        rx.foreach(ChatState.chat_history, message_bubble),
                        width="100%",
                        max_width="900px",
                        margin_x="auto",
                        padding="0.75em 0.25em",
                        spacing="5",
                    ),
                    height="100%",
                    width="100%",
                    class_name="chat-scroll",
                ),
            ),
            flex="1",
            width="100%",
            min_height="0",
            overflow="hidden",
        ),
        rx.box(
            rx.hstack(
                rx.input(
                    placeholder="Ask about your documents...",
                    value=ChatState.current_question,
                    on_change=ChatState.set_question,
                    on_key_down=ChatState.handle_key_down,
                    disabled=ChatState.is_streaming,
                    size="3",
                    border="none",
                    border_radius="full",
                    flex="1",
                    width="100%",
                    background="transparent",
                    custom_attrs={"aria-label": "Ask about your documents"},
                ),
                rx.icon_button(
                    rx.icon("arrow-up", size=17),
                    on_click=ChatState.process_question,
                    loading=ChatState.is_streaming,
                    disabled=ChatState.is_streaming,
                    color_scheme="orange",
                    size="3",
                    radius="full",
                    custom_attrs={"aria-label": "Send message"},
                ),
                spacing="2",
                align="center",
                width="100%",
            ),
            width="100%",
            max_width="900px",
            margin_x="auto",
            padding="0.35em 0.4em 0.35em 0.75em",
            border=f"1px solid {rx.color('slate', 5)}",
            border_radius="18px",
            background=rx.color_mode_cond(
                light=rx.color("slate", 1),
                dark=rx.color("slate", 3),
            ),
        ),
        rx.cond(
            ChatState.is_streaming,
            rx.hstack(
                rx.spinner(size="1", color="orange"),
                rx.text("Generating answer...", size="1", color=MUTED),
                spacing="2",
                align="center",
                custom_attrs={"aria-live": "polite", "role": "status"},
            ),
        ),
        width="100%",
        height="100%",
        max_width="1000px",
        margin_x="auto",
        spacing="2",
    )

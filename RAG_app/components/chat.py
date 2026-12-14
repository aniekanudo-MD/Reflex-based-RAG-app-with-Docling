"""Chat component: conversational interface with streaming responses and citations."""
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
                background=rx.color("orange", 9),
                color="white",
                border_radius="16px 16px 0 16px",
                padding="0.75em 1em",
                max_width="min(80%, 720px)",
            ),
            rx.avatar(fallback="YOU", size="2", color_scheme="gray"),
            align="start",
            width="100%",
            spacing="3",
        ),
        rx.hstack(
            rx.avatar(fallback="AI", size="2", color_scheme="orange"),
            rx.vstack(
                rx.box(
                    assistant_content,
                    background=rx.color_mode_cond(
                        light=rx.color("slate", 2),
                        dark=rx.color("slate", 3),
                    ),
                    border_radius="0 16px 16px 16px",
                    padding="0.75em 1em",
                    max_width="100%",
                    border=f"1px solid {rx.color('slate', 5)}",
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
                    ),
                ),
                spacing="2",
                align="start",
                max_width="min(88%, 820px)",
            ),
            align="start",
            width="100%",
            spacing="3",
        ),
    )


def welcome_state() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.icon("bot", size=48, color=rx.color("orange", 9)),
            padding="1em",
            border_radius="full",
            background=rx.color("orange", 3),
        ),
        rx.heading("Document Intelligence Assistant", size="6", weight="bold"),
        rx.text(
            "Upload documents, then ask questions with cited answers.",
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
        spacing="4",
    )


def chat_interface() -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.hstack(
                    rx.icon("message-square-text", size=20, color=rx.color("orange", 9)),
                    rx.heading("Knowledge Assistant", size="4"),
                    spacing="2",
                    align="center",
                ),
                rx.spacer(),
                rx.cond(
                    ChatState.is_streaming,
                    rx.button(
                        rx.hstack(rx.icon("square", size=12), rx.text("Stop", size="1"), spacing="2"),
                        on_click=ChatState.cancel_streaming,
                        variant="soft",
                        color_scheme="amber",
                        size="1",
                    ),
                ),
                rx.button(
                    rx.hstack(rx.icon("trash-2", size=13), rx.text("Clear Chat", size="1"), spacing="2"),
                    on_click=ChatState.clear_history,
                    variant="soft",
                    color_scheme="red",
                    size="1",
                ),
                width="100%",
                align="center",
                spacing="2",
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
                            padding="0.25em",
                            spacing="4",
                        ),
                        height="100%",
                        width="100%",
                        class_name="chat-scroll",
                    ),
                ),
                flex="1",
                width="100%",
                min_height="320px",
                height="100%",
            ),
            rx.divider(),
            rx.hstack(
                rx.input(
                    placeholder="Ask about your documents...",
                    value=ChatState.current_question,
                    on_change=ChatState.set_question,
                    on_key_down=ChatState.handle_key_down,
                    disabled=ChatState.is_streaming,
                    size="3",
                    custom_attrs={"aria-label": "Ask about your documents"},
                    border_radius="full",
                    flex="1",
                    width="100%",
                ),
                rx.icon_button(
                    rx.icon("send", size=17),
                    on_click=ChatState.process_question,
                    loading=ChatState.is_streaming,
                    disabled=ChatState.is_streaming,
                    color_scheme="orange",
                    size="3",
                    radius="full",
                    custom_attrs={"aria-label": "Send message"},
                ),
                width="100%",
                spacing="2",
                padding_top="0.25em",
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
            spacing="2",
        ),
        width="100%",
        height="100%",
        variant="surface",
    )

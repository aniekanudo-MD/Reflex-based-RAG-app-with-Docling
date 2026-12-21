"""Chat component: Vellum editorial conversational interface with streaming & citations."""
from __future__ import annotations

import reflex as rx

from ..state.chat_state import ChatState
from ..state.structure_state import StructureState
from ..state.upload_state import UploadState

CARD_BG = rx.color_mode_cond(light="#FFFFFF", dark="#161C24")
USER_BUBBLE_BG = rx.color_mode_cond(light="#F2F0EB", dark="#161C24")
BORDER_HAIRLINE = rx.color_mode_cond(light="#E5E2DC", dark="#222B36")
TEXT_PRIMARY = rx.color_mode_cond(light="#0F172A", dark="#F1F5F9")
TEXT_MUTED = rx.color_mode_cond(light="#64748B", dark="#94A3B8")
ACCENT_HEX = rx.color_mode_cond(light="#059669", dark="#10B981")

_STARTER_PROMPTS = [
    (
        "file-text",
        "Summarize key takeaways",
        "Summarize the key takeaways and main conclusions across my documents.",
    ),
    (
        "table",
        "Extract & explain tables",
        "Extract and explain the most important tables and metrics in my documents.",
    ),
    (
        "git-compare",
        "Compare concepts across pages",
        "Compare the main approaches or concepts discussed across the documents.",
    ),
    (
        "image",
        "List diagrams & figures",
        "List and describe the key diagrams, figures, or visual elements mentioned.",
    ),
]


def _citation_pill(citation) -> rx.Component:
    return rx.button(
        rx.hstack(
            rx.icon("file-text", size=11),
            rx.text(citation.label, size="1", weight="medium"),
            spacing="1",
            align="center",
        ),
        on_click=lambda: StructureState.open_citation(citation.filename),
        size="1",
        variant="soft",
        color_scheme="jade",
        cursor="pointer",
        custom_attrs={"title": f"Inspect {citation.filename} in Document Studio"},
    )


def message_bubble(msg) -> rx.Component:
    is_user = msg.role == "user"
    assistant_content = rx.cond(
        msg.content == "",
        rx.hstack(
            rx.spinner(size="1", color="jade"),
            rx.text("Thinking...", size="2", color=TEXT_MUTED),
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
                background=USER_BUBBLE_BG,
                border=f"1px solid {BORDER_HAIRLINE}",
                border_radius="14px",
                padding="0.75em 1.05em",
                max_width="min(82%, 680px)",
                color=TEXT_PRIMARY,
            ),
            align="start",
            width="100%",
            spacing="3",
        ),
        rx.vstack(
            rx.hstack(
                rx.box(
                    rx.icon("file-stack", size=14, color=ACCENT_HEX),
                    padding="0.38em",
                    border_radius="8px",
                    background=rx.color_mode_cond(
                        light="rgba(5, 150, 105, 0.1)",
                        dark="rgba(16, 185, 129, 0.12)",
                    ),
                    border=rx.color_mode_cond(
                        light="1px solid rgba(5, 150, 105, 0.22)",
                        dark="1px solid rgba(16, 185, 129, 0.22)",
                    ),
                    flex_shrink="0",
                    margin_top="2px",
                ),
                rx.box(assistant_content, flex="1", min_width="0", color=TEXT_PRIMARY),
                rx.cond(
                    msg.content != "",
                    rx.icon_button(
                        rx.icon("copy", size=13),
                        on_click=[
                            rx.set_clipboard(msg.content),
                            rx.toast.success("Copied to clipboard"),
                        ],
                        variant="ghost",
                        color_scheme="gray",
                        size="1",
                        flex_shrink="0",
                        opacity="0.6",
                        _hover={"opacity": "1"},
                        custom_attrs={"aria-label": "Copy response", "title": "Copy"},
                    ),
                ),
                spacing="3",
                align="start",
                width="100%",
            ),
            rx.cond(
                msg.citations.length() > 0,
                rx.flex(
                    rx.foreach(msg.citations, _citation_pill),
                    wrap="wrap",
                    spacing="2",
                    padding_left="2.45em",
                ),
            ),
            spacing="2",
            align="start",
            width="100%",
        ),
    )


def _starter_card(icon_name: str, title: str, prompt: str) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.icon(icon_name, size=15, color=ACCENT_HEX),
                padding="0.4em",
                border_radius="8px",
                background=rx.color_mode_cond(
                    light="rgba(5, 150, 105, 0.08)",
                    dark="rgba(16, 185, 129, 0.1)",
                ),
                flex_shrink="0",
            ),
            rx.vstack(
                rx.text(title, size="2", weight="medium", color=TEXT_PRIMARY),
                rx.text(
                    prompt,
                    size="1",
                    color=TEXT_MUTED,
                    line_height="1.4",
                ),
                spacing="1",
                align="start",
                min_width="0",
            ),
            spacing="3",
            align="start",
            width="100%",
        ),
        on_click=lambda: ChatState.ask_starter_prompt(prompt),
        padding="0.85em 1em",
        border=f"1px solid {BORDER_HAIRLINE}",
        border_radius="10px",
        background=CARD_BG,
        cursor="pointer",
        width="100%",
        opacity=rx.cond(UploadState.has_completed_documents, "1", "0.72"),
        _hover={
            "border_color": ACCENT_HEX,
            "opacity": "1",
        },
    )


def welcome_state() -> rx.Component:
    return rx.center(
        rx.vstack(
            rx.box(
                rx.icon("file-stack", size=26, color=ACCENT_HEX),
                padding="0.7em",
                border_radius="12px",
                background=rx.color_mode_cond(
                    light="rgba(5, 150, 105, 0.1)",
                    dark="rgba(16, 185, 129, 0.12)",
                ),
                border=rx.color_mode_cond(
                    light="1px solid rgba(5, 150, 105, 0.22)",
                    dark="1px solid rgba(16, 185, 129, 0.22)",
                ),
            ),
            rx.heading(
                "How can I help with your documents?",
                size="6",
                weight="bold",
                color=TEXT_PRIMARY,
                text_align="center",
                letter_spacing="-0.02em",
            ),
            rx.text(
                "Ask grounded questions, compare sections, or inspect extracted tables and figures with inline citations.",
                color=TEXT_MUTED,
                size="2",
                text_align="center",
                max_width="520px",
            ),
            rx.cond(
                ~UploadState.has_completed_documents,
                rx.hstack(
                    rx.icon("info", size=14, color=ACCENT_HEX),
                    rx.text(
                        "Upload and process at least one document in the sidebar to enable grounded answers.",
                        size="1",
                        color=TEXT_MUTED,
                    ),
                    spacing="2",
                    align="center",
                    padding="0.55em 0.9em",
                    border_radius="8px",
                    border=f"1px solid {BORDER_HAIRLINE}",
                    background=CARD_BG,
                ),
            ),
            rx.grid(
                *[_starter_card(icon, title, prompt) for icon, title, prompt in _STARTER_PROMPTS],
                columns=rx.breakpoints(initial="1", sm="2"),
                spacing="3",
                width="100%",
                max_width="680px",
                padding_top="0.5em",
            ),
            align="center",
            justify="center",
            spacing="3",
            width="100%",
            padding="1.5em 0.5em",
        ),
        width="100%",
        height="100%",
        overflow_y="auto",
    )


def chat_interface() -> rx.Component:
    return rx.vstack(
        rx.box(
            rx.cond(
                ChatState.chat_history.length() == 0,
                welcome_state(),
                rx.auto_scroll(
                    rx.vstack(
                        rx.foreach(ChatState.chat_history, message_bubble),
                        width="100%",
                        max_width="820px",
                        margin_x="auto",
                        padding="1em 0.25em",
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
                rx.text_area(
                    placeholder="Ask anything about your documents... (Shift+Enter for new line)",
                    value=ChatState.current_question,
                    on_change=ChatState.set_question,
                    on_key_down=ChatState.handle_key_down,
                    disabled=ChatState.is_streaming,
                    rows="1",
                    min_height="40px",
                    max_height="140px",
                    resize="none",
                    flex="1",
                    width="100%",
                    variant="soft",
                    background="transparent",
                    color=TEXT_PRIMARY,
                    custom_attrs={"aria-label": "Ask anything about your documents"},
                ),
                rx.cond(
                    ChatState.is_streaming,
                    rx.button(
                        rx.hstack(
                            rx.icon("square", size=12),
                            rx.text("Stop", size="1", weight="medium"),
                            spacing="1",
                            align="center",
                        ),
                        on_click=ChatState.cancel_streaming,
                        color_scheme="amber",
                        variant="soft",
                        size="2",
                        radius="full",
                        custom_attrs={"aria-label": "Stop generating"},
                    ),
                    rx.icon_button(
                        rx.icon("arrow-up", size=16),
                        on_click=ChatState.process_question,
                        disabled=ChatState.cannot_send,
                        color_scheme="jade",
                        size="2",
                        radius="full",
                        custom_attrs={"aria-label": "Send message"},
                    ),
                ),
                spacing="2",
                align="end",
                width="100%",
            ),
            width="100%",
            max_width="820px",
            margin_x="auto",
            padding="0.45em 0.55em 0.45em 0.85em",
            border=f"1px solid {BORDER_HAIRLINE}",
            border_radius="14px",
            background=CARD_BG,
            class_name="composer-shell",
        ),
        rx.cond(
            ChatState.is_streaming,
            rx.hstack(
                rx.spinner(size="1", color="jade"),
                rx.text("Generating answer...", size="1", color=TEXT_MUTED),
                spacing="2",
                align="center",
                max_width="820px",
                width="100%",
                margin_x="auto",
                custom_attrs={"aria-live": "polite", "role": "status"},
            ),
        ),
        width="100%",
        height="100%",
        max_width="960px",
        margin_x="auto",
        spacing="2",
    )

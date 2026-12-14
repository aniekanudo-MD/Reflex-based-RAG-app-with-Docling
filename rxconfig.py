import os

import reflex as rx

# Detect GitHub Codespaces and set the correct backend API URL/transport.
codespace_name = os.environ.get("CODESPACE_NAME")
if codespace_name:
    api_url = f"https://{codespace_name}-8002.app.github.dev"
    transport = "polling"
else:
    api_url = "http://localhost:8002"
    transport = "websocket"

config = rx.Config(
    app_name="RAG_app",
    telemetry_enabled=False,
    api_url=api_url,
    transport=transport,
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(
                appearance="dark",
                accent_color="orange",
                gray_color="slate",
                radius="large",
                panel_background="translucent",
            )
        ),
    ],
    frontend_port=3001,
    backend_port=8002,
    timeout=600,
    db_url="sqlite:///reflex.db",
)

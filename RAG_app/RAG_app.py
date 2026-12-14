"""Enterprise RAG Application - main entry point."""
from __future__ import annotations

import asyncio

from dotenv import load_dotenv
from starlette.requests import Request
from starlette.responses import Response

load_dotenv()

import reflex as rx  # noqa: E402

from .core.assets import get_asset_store  # noqa: E402
from .core.logging_config import logger  # noqa: E402
from .pages import dashboard  # noqa: E402
from .state.base_state import BaseState  # noqa: E402

logger.info("app_starting")

app = rx.App()


async def get_asset(request: Request) -> Response:
    """Serve an extracted image asset by its unguessable ID."""
    asset_id = str(request.path_params.get("asset_id", ""))
    asset = await asyncio.to_thread(get_asset_store().get, asset_id)
    if asset is None:
        return Response(content=b"Asset not found or expired", status_code=404)
    return Response(
        content=asset.data,
        media_type=asset.media_type,
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


app._api.add_route("/api/assets/{asset_id}", get_asset, methods=["GET"])

app.add_page(
    dashboard.index,
    route="/",
    on_load=BaseState.on_load,
)

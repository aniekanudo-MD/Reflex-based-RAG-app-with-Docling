"""Enterprise RAG Application - main entry point."""
from __future__ import annotations

import asyncio

from dotenv import load_dotenv
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

load_dotenv()

import reflex as rx  # noqa: E402

from .core.assets import get_asset_store, verify_asset_signature  # noqa: E402
from .core.config import get_settings  # noqa: E402
from .core.logging_config import get_logger  # noqa: E402
from .pages import dashboard  # noqa: E402
from .state.base_state import BaseState  # noqa: E402

logger = get_logger(__name__)
logger.info("app_starting")

app = rx.App(
    stylesheets=[
        "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap",
        "/style.css",
    ],
)


async def get_asset(request: Request) -> Response:
    """Serve an extracted image asset via a short-lived signed capability URL."""
    asset_id = str(request.path_params.get("asset_id", ""))
    expires = request.query_params.get("expires")
    signature = request.query_params.get("signature")
    if not verify_asset_signature(asset_id, expires, signature):
        return Response(content=b"Invalid or expired asset link", status_code=403)
    try:
        store = await asyncio.to_thread(get_asset_store)
        asset = await asyncio.to_thread(store.get, asset_id)
    except Exception as exc:
        logger.warning("asset_lookup_failed", error=str(exc))
        return Response(content=b"Asset storage unavailable", status_code=503)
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


def _redis_ping(url: str) -> bool:
    try:
        import redis

        client = redis.Redis.from_url(
            url, socket_connect_timeout=0.5, socket_timeout=0.5
        )
        return bool(client.ping())
    except Exception:
        return False


async def health(request: Request) -> Response:
    """Readiness probe for Redis, API-key presence, and asset backend."""
    settings = get_settings()
    redis_ok = await asyncio.to_thread(_redis_ping, settings.redis_url)
    api_key_ok = bool(settings.google_api_key)
    try:
        store = await asyncio.to_thread(get_asset_store)
        asset_backend = type(store).__name__
    except Exception:
        asset_backend = "unavailable"
    status = "ok" if redis_ok and api_key_ok else "degraded"
    return JSONResponse(
        {
            "status": status,
            "redis": redis_ok,
            "api_key_configured": api_key_ok,
            "asset_backend": asset_backend,
        },
        status_code=200 if status == "ok" else 503,
    )


# Reflex 0.9 exposes its Starlette application as `_api`; keep route
# registration localized here so a future supported API can replace it.
def _add_route(path: str, endpoint, methods: list[str]) -> None:
    starlette_api = getattr(app, "_api", None)
    if starlette_api is None:
        raise RuntimeError("Reflex app Starlette API is unavailable")
    starlette_api.add_route(path, endpoint, methods=methods)


_add_route("/api/assets/{asset_id}", get_asset, ["GET"])
_add_route("/api/health", health, ["GET"])

app.add_page(
    dashboard.index,
    route="/",
    title="Vellum — Document Studio",
    description="Grounded document intelligence & structural analysis",
    on_load=BaseState.on_load,
)

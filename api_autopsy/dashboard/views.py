"""
Dashboard views — serves HTML and JSON API endpoints.

Works for both Django and FastAPI/Starlette (ASGI).
"""

from __future__ import annotations

import json
import os
from typing import Any


_TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


def _read_template(name: str) -> str:
    """Read an HTML template from the templates directory."""
    path = os.path.join(_TEMPLATE_DIR, name)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _json_response_data(storage: Any, cfg: Any, path: str) -> dict:
    """Generate JSON API response data based on the sub-path."""
    prefix = cfg.dashboard_prefix.rstrip("/")

    if path == f"{prefix}/api/endpoints":
        return {"endpoints": storage.get_endpoint_summaries()}

    if path == f"{prefix}/api/timeline":
        return {"timeline": storage.get_timeline()}

    if path.startswith(f"{prefix}/api/requests"):
        endpoint_filter = None
        # Simple query param parsing
        return {"requests": storage.query(endpoint=endpoint_filter, limit=50)}

    return {"error": "Unknown API endpoint"}


# ---------------------------------------------------------------------------
# Django handler
# ---------------------------------------------------------------------------
def handle_request(request: Any, storage: Any, cfg: Any) -> Any:
    """Handle a Django dashboard request."""
    from django.http import HttpResponse, JsonResponse  # type: ignore

    prefix = cfg.dashboard_prefix.rstrip("/")
    path = request.path.rstrip("/")

    # API endpoints
    if "/api/" in path:
        data = _json_response_data(storage, cfg, path)
        return JsonResponse(data, safe=False)

    # HTML dashboard
    try:
        html = _read_template("index.html")
        html = html.replace("{{API_PREFIX}}", prefix)
        return HttpResponse(html, content_type="text/html")
    except FileNotFoundError:
        return HttpResponse(
            "<h1>API Autopsy Dashboard</h1><p>Template not found.</p>",
            content_type="text/html",
        )


# ---------------------------------------------------------------------------
# ASGI handler (FastAPI/Starlette)
# ---------------------------------------------------------------------------
async def handle_asgi_request(
    scope: dict, receive: Any, send: Any, storage: Any, cfg: Any
) -> None:
    """Handle an ASGI dashboard request."""
    path = scope.get("path", "").rstrip("/")
    prefix = cfg.dashboard_prefix.rstrip("/")

    if "/api/" in path:
        data = _json_response_data(storage, cfg, path)
        body = json.dumps(data).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    [b"content-type", b"application/json"],
                    [b"content-length", str(len(body)).encode()],
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
        return

    # HTML dashboard
    try:
        html = _read_template("index.html")
        html = html.replace("{{API_PREFIX}}", prefix)
        body = html.encode("utf-8")
    except FileNotFoundError:
        body = b"<h1>API Autopsy Dashboard</h1><p>Template not found.</p>"

    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": [
                [b"content-type", b"text/html; charset=utf-8"],
                [b"content-length", str(len(body)).encode()],
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})

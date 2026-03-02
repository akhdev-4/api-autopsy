"""
FastAPI / Starlette middleware for API Autopsy.

Provides the same collector→analyzer→scorer→storage lifecycle
as the Django middleware, but for ASGI applications.
"""

from __future__ import annotations

import json
import random
import time
from typing import Any, Callable

from api_autopsy.config import get_config
from api_autopsy.core.context import RequestContext, set_context, reset_context


def _get_storage() -> Any:
    from api_autopsy.storage.sqlite import SQLiteStorage

    cfg = get_config()
    if not hasattr(_get_storage, "_instance"):
        _get_storage._instance = SQLiteStorage(dsn=cfg.storage_dsn)
    return _get_storage._instance


def _get_collectors() -> list:
    import api_autopsy.collectors.timing  # noqa: F401
    import api_autopsy.collectors.sql  # noqa: F401
    import api_autopsy.collectors.memory  # noqa: F401
    import api_autopsy.collectors.http_calls  # noqa: F401
    import api_autopsy.collectors.cache  # noqa: F401

    from api_autopsy.core.registry import get_collectors

    return [cls() for cls in get_collectors()]


def _get_analyzers() -> list:
    import api_autopsy.analyzers.orm  # noqa: F401
    import api_autopsy.analyzers.serializer  # noqa: F401
    import api_autopsy.analyzers.async_safety  # noqa: F401

    from api_autopsy.core.registry import get_analyzers

    return [cls() for cls in get_analyzers()]


class APIAutopsyMiddleware:
    """
    Starlette/FastAPI ASGI middleware.

    Usage:
        from api_autopsy.integrations.fastapi import APIAutopsyMiddleware
        app.add_middleware(APIAutopsyMiddleware)
    """

    def __init__(self, app: Any, **kwargs: Any) -> None:
        self.app = app
        self.cfg = get_config(**kwargs)
        self._collectors = _get_collectors()
        self._analyzers = _get_analyzers()

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:  # type: ignore
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        # Dashboard requests
        if path.startswith(self.cfg.dashboard_prefix):
            await self._handle_dashboard(scope, receive, send)
            return

        # Sampling
        if not self.cfg.enabled or random.random() > self.cfg.sample_rate:
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        ctx = RequestContext(
            endpoint=path,
            method=method,
            is_async_endpoint=True,
        )
        token = set_context(ctx)

        # We need to capture the status code from the response
        status_code = 200

        async def send_wrapper(message: dict) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 200)
            await send(message)

        try:
            for collector in self._collectors:
                try:
                    collector.on_request_start(ctx)
                except Exception:
                    pass

            await self.app(scope, receive, send_wrapper)
            ctx.status_code = status_code

            for collector in self._collectors:
                try:
                    collector.on_request_end(ctx)
                except Exception:
                    pass

            for analyzer in self._analyzers:
                try:
                    findings = analyzer.analyze(ctx)
                    ctx.findings.extend(findings)
                except Exception:
                    pass

            from api_autopsy.scoring.engine import compute_score

            score = compute_score(ctx)
            ctx.performance_score = score.overall
            ctx.score_breakdown = score.breakdown

            try:
                storage = _get_storage()
                storage.store(ctx.to_dict())
            except Exception:
                pass

        finally:
            reset_context(token)

    async def _handle_dashboard(
        self, scope: dict, receive: Callable, send: Callable
    ) -> None:
        """Serve dashboard via ASGI."""
        from api_autopsy.dashboard.views import handle_asgi_request

        await handle_asgi_request(scope, receive, send, _get_storage(), self.cfg)

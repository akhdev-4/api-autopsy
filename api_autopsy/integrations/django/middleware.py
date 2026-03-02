"""
Django middleware for API Autopsy.

Intercepts every request, runs collectors, runs analyzers,
computes scores, and stores results.
"""

from __future__ import annotations

import random
import time
from typing import Any, Callable

from api_autopsy.config import get_config
from api_autopsy.core.context import RequestContext, set_context, reset_context


def _get_storage() -> Any:
    """Lazy-init the storage backend."""
    from api_autopsy.storage.sqlite import SQLiteStorage

    cfg = get_config()
    if not hasattr(_get_storage, "_instance"):
        _get_storage._instance = SQLiteStorage(dsn=cfg.storage_dsn)  # type: ignore
    return _get_storage._instance  # type: ignore


def _get_collectors() -> list:
    """Instantiate all registered collectors."""
    # Force import to trigger registration
    import api_autopsy.collectors.timing  # noqa: F401
    import api_autopsy.collectors.sql  # noqa: F401
    import api_autopsy.collectors.memory  # noqa: F401
    import api_autopsy.collectors.http_calls  # noqa: F401
    import api_autopsy.collectors.cache  # noqa: F401

    from api_autopsy.core.registry import get_collectors

    return [cls() for cls in get_collectors()]


def _get_analyzers() -> list:
    """Instantiate all registered analyzers."""
    import api_autopsy.analyzers.orm  # noqa: F401
    import api_autopsy.analyzers.serializer  # noqa: F401
    import api_autopsy.analyzers.async_safety  # noqa: F401

    from api_autopsy.core.registry import get_analyzers

    return [cls() for cls in get_analyzers()]


class APIAutopsyMiddleware:
    """Django WSGI middleware for API Autopsy."""

    def __init__(self, get_response: Callable) -> None:
        self.get_response = get_response
        self.cfg = get_config()
        self._collectors = _get_collectors()
        self._analyzers = _get_analyzers()

    def __call__(self, request: Any) -> Any:
        # Check if this is a dashboard request
        if request.path.startswith(self.cfg.dashboard_prefix):
            return self._handle_dashboard(request)

        # Sampling
        if not self.cfg.enabled or random.random() > self.cfg.sample_rate:
            return self.get_response(request)

        # Create context
        ctx = RequestContext(
            endpoint=request.path,
            method=request.method,
        )
        token = set_context(ctx)

        try:
            # Start collectors
            for collector in self._collectors:
                try:
                    collector.on_request_start(ctx)
                except Exception:
                    pass

            # Process request
            response = self.get_response(request)
            ctx.status_code = response.status_code

            # End collectors
            for collector in self._collectors:
                try:
                    collector.on_request_end(ctx)
                except Exception:
                    pass

            # Run analyzers
            for analyzer in self._analyzers:
                try:
                    findings = analyzer.analyze(ctx)
                    ctx.findings.extend(findings)
                except Exception:
                    pass

            # Compute score
            from api_autopsy.scoring.engine import compute_score

            score = compute_score(ctx)
            ctx.performance_score = score.overall
            ctx.score_breakdown = score.breakdown

            # Store
            try:
                storage = _get_storage()
                storage.store(ctx.to_dict())
            except Exception:
                pass

            return response
        finally:
            reset_context(token)

    def _handle_dashboard(self, request: Any) -> Any:
        """Serve dashboard HTML or API data."""
        from api_autopsy.dashboard.views import handle_request

        return handle_request(request, _get_storage(), self.cfg)

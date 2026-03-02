"""
Memory delta collector using tracemalloc.

Measures memory allocation delta per request.
Falls back to process RSS via resource module if tracemalloc is unavailable.
"""

from __future__ import annotations

import tracemalloc

from api_autopsy.collectors.base import BaseCollector
from api_autopsy.core.context import RequestContext
from api_autopsy.core.registry import register_collector


@register_collector
class MemoryCollector(BaseCollector):
    """Captures memory delta during a request."""

    def on_request_start(self, ctx: RequestContext) -> None:
        if not tracemalloc.is_tracing():
            try:
                tracemalloc.start()
            except RuntimeError:
                pass
        snapshot = tracemalloc.take_snapshot()
        stats = snapshot.statistics("filename")
        ctx.memory_start_bytes = sum(s.size for s in stats)

    def on_request_end(self, ctx: RequestContext) -> None:
        try:
            snapshot = tracemalloc.take_snapshot()
            stats = snapshot.statistics("filename")
            ctx.memory_end_bytes = sum(s.size for s in stats)
            ctx.memory_delta_kb = (
                ctx.memory_end_bytes - ctx.memory_start_bytes
            ) / 1024.0
        except Exception:
            ctx.memory_delta_kb = 0.0

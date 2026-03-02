"""
Request timing collector using high-resolution perf_counter_ns.
"""

from __future__ import annotations

import time

from api_autopsy.collectors.base import BaseCollector
from api_autopsy.core.context import RequestContext
from api_autopsy.core.registry import register_collector


@register_collector
class TimingCollector(BaseCollector):
    """Captures overall request duration."""

    def on_request_start(self, ctx: RequestContext) -> None:
        ctx.start_time_ns = time.perf_counter_ns()

    def on_request_end(self, ctx: RequestContext) -> None:
        ctx.end_time_ns = time.perf_counter_ns()
        ctx.duration_ms = (ctx.end_time_ns - ctx.start_time_ns) / 1_000_000

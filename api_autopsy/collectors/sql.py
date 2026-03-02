"""
SQL query collector.

Wraps database cursors to capture query count, individual timings,
raw SQL for duplicate detection. Supports Django DB backends and
generic DBAPI2 cursors.
"""

from __future__ import annotations

import hashlib
import time
import threading
from collections import defaultdict
from typing import Any, Optional

from api_autopsy.collectors.base import BaseCollector
from api_autopsy.core.context import RequestContext, SQLQuery, get_context
from api_autopsy.core.registry import register_collector

_original_execute: Optional[Any] = None
_original_executemany: Optional[Any] = None
_patched = False
_patch_lock = threading.Lock()


def _capture_query(sql: str, params: Any, duration_ns: int) -> None:
    """Record a query into the current request context."""
    ctx = get_context()
    if ctx is None:
        return
    from api_autopsy.config import get_config

    cfg = get_config()
    if len(ctx.sql_queries) >= cfg.max_sql_capture:
        return

    duration_ms = duration_ns / 1_000_000
    query = SQLQuery(
        sql=str(sql),
        params=params,
        duration_ms=duration_ms,
    )
    ctx.sql_queries.append(query)
    ctx.sql_total_ms += duration_ms


def _install_django_sql_hook() -> None:
    """Patch Django's CursorDebugWrapper to capture queries."""
    global _patched, _original_execute, _original_executemany
    with _patch_lock:
        if _patched:
            return
        try:
            from django.db.backends.utils import CursorWrapper  # type: ignore

            _original_execute = CursorWrapper.execute

            def _wrapped_execute(self: Any, sql: str, params: Any = None) -> Any:
                start = time.perf_counter_ns()
                try:
                    return _original_execute(self, sql, params)
                finally:
                    _capture_query(sql, params, time.perf_counter_ns() - start)

            CursorWrapper.execute = _wrapped_execute  # type: ignore

            _original_executemany = CursorWrapper.executemany

            def _wrapped_executemany(
                self: Any, sql: str, param_list: Any
            ) -> Any:
                start = time.perf_counter_ns()
                try:
                    return _original_executemany(self, sql, param_list)
                finally:
                    _capture_query(sql, param_list, time.perf_counter_ns() - start)

            CursorWrapper.executemany = _wrapped_executemany  # type: ignore

            _patched = True
        except ImportError:
            pass


def _compute_duplicates(ctx: RequestContext) -> int:
    """Count duplicate queries based on normalized SQL."""
    seen: dict[str, int] = defaultdict(int)
    for q in ctx.sql_queries:
        normalized = hashlib.md5(q.sql.strip().encode()).hexdigest()
        seen[normalized] += 1
    return sum(count - 1 for count in seen.values() if count > 1)


@register_collector
class SQLCollector(BaseCollector):
    """Captures SQL queries via framework-specific hooks."""

    def __init__(self) -> None:
        _install_django_sql_hook()

    def on_request_start(self, ctx: RequestContext) -> None:
        # Queries accumulate via the _capture_query hook
        pass

    def on_request_end(self, ctx: RequestContext) -> None:
        ctx.duplicate_queries = _compute_duplicates(ctx)

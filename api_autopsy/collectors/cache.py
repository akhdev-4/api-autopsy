"""
Cache hit/miss collector.

Wraps Django cache backends to count hits and misses.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Optional

from api_autopsy.collectors.base import BaseCollector
from api_autopsy.core.context import CacheOp, RequestContext, get_context
from api_autopsy.core.registry import register_collector

_original_cache_get: Optional[Any] = None
_original_cache_set: Optional[Any] = None
_cache_patched = False
_cache_patch_lock = threading.Lock()


def _record_cache_op(operation: str, key: str, hit: bool, duration_ns: int) -> None:
    """Record a cache operation into the current request context."""
    ctx = get_context()
    if ctx is None:
        return
    op = CacheOp(
        operation=operation,
        key=str(key),
        hit=hit,
        duration_ms=duration_ns / 1_000_000,
    )
    ctx.cache_ops.append(op)
    if hit:
        ctx.cache_hits += 1
    elif operation == "get":
        ctx.cache_misses += 1


def _install_django_cache_hook() -> None:
    """Patch Django's default cache backend."""
    global _cache_patched, _original_cache_get, _original_cache_set
    with _cache_patch_lock:
        if _cache_patched:
            return
        try:
            from django.core.cache import cache  # type: ignore
            # Access cache to trigger settings check early
            _original_cache_get = cache.get.__func__  # type: ignore

            def _wrapped_get(self: Any, key: str, *args: Any, **kwargs: Any) -> Any:
                start = time.perf_counter_ns()
                result = _original_cache_get(self, key, *args, **kwargs)
                _record_cache_op(
                    "get",
                    key,
                    hit=result is not None,
                    duration_ns=time.perf_counter_ns() - start,
                )
                return result

            cache.get = _wrapped_get.__get__(cache, type(cache))  # type: ignore

            _original_cache_set = cache.set.__func__  # type: ignore

            def _wrapped_set(self: Any, key: str, *args: Any, **kwargs: Any) -> Any:
                start = time.perf_counter_ns()
                result = _original_cache_set(self, key, *args, **kwargs)
                _record_cache_op(
                    "set",
                    key,
                    hit=False,
                    duration_ns=time.perf_counter_ns() - start,
                )
                return result

            cache.set = _wrapped_set.__get__(cache, type(cache))  # type: ignore
            _cache_patched = True
        except ImportError:
            pass


@register_collector
class CacheCollector(BaseCollector):
    """Captures cache hits and misses."""

    def __init__(self) -> None:
        _install_django_cache_hook()

    def on_request_start(self, ctx: RequestContext) -> None:
        pass

    def on_request_end(self, ctx: RequestContext) -> None:
        pass

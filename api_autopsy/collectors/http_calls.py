"""
External HTTP call collector.

Patches urllib3 and httpx to capture outbound HTTP requests.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Optional

from api_autopsy.collectors.base import BaseCollector
from api_autopsy.core.context import HTTPCall, RequestContext, get_context
from api_autopsy.core.registry import register_collector

_original_urlopen: Optional[Any] = None
_http_patched = False
_http_patch_lock = threading.Lock()


def _record_http_call(method: str, url: str, status: int, duration_ns: int) -> None:
    """Record an HTTP call into the current request context."""
    ctx = get_context()
    if ctx is None:
        return
    call = HTTPCall(
        method=method,
        url=url,
        status_code=status,
        duration_ms=duration_ns / 1_000_000,
    )
    ctx.http_calls.append(call)
    ctx.http_total_ms += call.duration_ms


def _install_urllib3_hook() -> None:
    """Patch urllib3 to intercept outbound HTTP calls."""
    global _http_patched, _original_urlopen
    with _http_patch_lock:
        if _http_patched:
            return
        try:
            from urllib3 import HTTPConnectionPool  # type: ignore

            _original_urlopen = HTTPConnectionPool.urlopen

            def _wrapped_urlopen(
                self: Any, method: str, url: str, **kwargs: Any
            ) -> Any:
                start = time.perf_counter_ns()
                try:
                    response = _original_urlopen(self, method, url, **kwargs)
                    _record_http_call(
                        method,
                        f"{self.scheme}://{self.host}:{self.port}{url}",
                        response.status,
                        time.perf_counter_ns() - start,
                    )
                    return response
                except Exception:
                    _record_http_call(
                        method,
                        f"{self.host}:{self.port}{url}",
                        0,
                        time.perf_counter_ns() - start,
                    )
                    raise

            HTTPConnectionPool.urlopen = _wrapped_urlopen  # type: ignore
            _http_patched = True
        except ImportError:
            pass


@register_collector
class HTTPCallCollector(BaseCollector):
    """Captures outbound HTTP calls."""

    def __init__(self) -> None:
        _install_urllib3_hook()

    def on_request_start(self, ctx: RequestContext) -> None:
        pass

    def on_request_end(self, ctx: RequestContext) -> None:
        pass

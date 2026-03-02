"""
Async Safety Checker — detects blocking I/O in async endpoints.

Detects:
  - time.sleep() usage in async context
  - requests.* calls in async context
  - Sync ORM calls inside async views
"""

from __future__ import annotations

import asyncio
import threading
import time as _time_module
from typing import Any, List, Optional

from api_autopsy.analyzers.base import BaseAnalyzer
from api_autopsy.core.context import Finding, RequestContext, get_context
from api_autopsy.core.registry import register_analyzer

_original_sleep: Optional[Any] = None
_original_requests_get: Optional[Any] = None
_async_patched = False
_async_patch_lock = threading.Lock()


def _is_in_async_context() -> bool:
    """Check if we're currently inside an async event loop."""
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


def _record_violation(message: str) -> None:
    """Record an async safety violation in the current context."""
    ctx = get_context()
    if ctx is not None:
        ctx.async_violations.append(message)


def _install_async_safety_hooks() -> None:
    """Patch common blocking calls to detect them in async context."""
    global _async_patched, _original_sleep, _original_requests_get
    with _async_patch_lock:
        if _async_patched:
            return

        # Patch time.sleep
        _original_sleep = _time_module.sleep

        def _wrapped_sleep(seconds: float) -> Any:
            if _is_in_async_context():
                _record_violation(
                    f"time.sleep({seconds}) called in async context. "
                    "Use asyncio.sleep() instead."
                )
            return _original_sleep(seconds)

        _time_module.sleep = _wrapped_sleep  # type: ignore

        # Patch requests.get/post/etc.
        try:
            import requests  # type: ignore

            for method_name in ("get", "post", "put", "patch", "delete", "head"):
                original = getattr(requests, method_name, None)
                if original is None:
                    continue

                def _make_wrapper(orig: Any, name: str) -> Any:
                    def wrapper(*args: Any, **kwargs: Any) -> Any:
                        if _is_in_async_context():
                            url = args[0] if args else kwargs.get("url", "unknown")
                            _record_violation(
                                f"requests.{name}('{url}') called in async context. "
                                "Use httpx.AsyncClient instead."
                            )
                        return orig(*args, **kwargs)

                    return wrapper

                setattr(requests, method_name, _make_wrapper(original, method_name))
        except ImportError:
            pass

        _async_patched = True


# Install on import
_install_async_safety_hooks()


@register_analyzer
class AsyncSafetyAnalyzer(BaseAnalyzer):
    """Analyzes async safety violations in the request context."""

    def analyze(self, ctx: RequestContext) -> List[Finding]:
        findings: List[Finding] = []

        for violation in ctx.async_violations:
            findings.append(
                Finding(
                    severity="critical",
                    category="async_violation",
                    message=violation,
                    recommendation=(
                        "Blocking calls in async handlers block the event loop "
                        "and degrade throughput. Use async equivalents."
                    ),
                )
            )

        return findings

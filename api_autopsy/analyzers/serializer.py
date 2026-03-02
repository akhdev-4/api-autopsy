"""
Serializer Profiler — measures DRF serializer execution time,
nested serializer cost, and repeated field computation.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

from api_autopsy.analyzers.base import BaseAnalyzer
from api_autopsy.core.context import Finding, RequestContext, get_context
from api_autopsy.core.registry import register_analyzer

_original_to_representation: Optional[Any] = None
_serializer_patched = False
_serializer_patch_lock = threading.Lock()


def _install_serializer_hook() -> None:
    """Patch DRF serializer to measure serialization time."""
    global _serializer_patched, _original_to_representation
    with _serializer_patch_lock:
        if _serializer_patched:
            return
        try:
            from rest_framework.serializers import Serializer  # type: ignore

            _original_to_representation = Serializer.to_representation

            def _wrapped_to_representation(self: Any, instance: Any) -> Any:
                ctx = get_context()
                start = time.perf_counter_ns()
                try:
                    return _original_to_representation(self, instance)
                finally:
                    duration_ms = (time.perf_counter_ns() - start) / 1_000_000
                    if ctx is not None:
                        ctx.serializer_time_ms += duration_ms
                        ctx.serializer_details.append(
                            {
                                "serializer": type(self).__name__,
                                "duration_ms": duration_ms,
                            }
                        )

            Serializer.to_representation = _wrapped_to_representation  # type: ignore
            _serializer_patched = True
        except ImportError:
            pass


# Install hooks on import
_install_serializer_hook()


@register_analyzer
class SerializerProfiler(BaseAnalyzer):
    """Analyzes serializer performance from collected timing data."""

    SLOW_SERIALIZER_MS = 50.0
    NESTED_THRESHOLD = 5

    def analyze(self, ctx: RequestContext) -> List[Finding]:
        findings: List[Finding] = []

        if not ctx.serializer_details:
            return findings

        # Total serialization time
        if ctx.serializer_time_ms > self.SLOW_SERIALIZER_MS:
            findings.append(
                Finding(
                    severity="warning",
                    category="slow_serialization",
                    message=(
                        f"Total serialization took {ctx.serializer_time_ms:.1f}ms."
                    ),
                    recommendation=(
                        "Consider using read_only fields, "
                        "SlugRelatedField, or caching serialized output."
                    ),
                )
            )

        # Expensive individual serializers
        by_name: Dict[str, List[float]] = {}
        for detail in ctx.serializer_details:
            name = detail.get("serializer", "Unknown")
            by_name.setdefault(name, []).append(detail.get("duration_ms", 0))

        for name, durations in by_name.items():
            if len(durations) >= self.NESTED_THRESHOLD:
                findings.append(
                    Finding(
                        severity="warning",
                        category="nested_serializer",
                        message=(
                            f"Serializer '{name}' called {len(durations)} times "
                            f"(total {sum(durations):.1f}ms)."
                        ),
                        recommendation=(
                            f"'{name}' is likely nested inside a list serializer. "
                            "Consider flattening or using a lighter representation."
                        ),
                    )
                )

            max_dur = max(durations)
            if max_dur > self.SLOW_SERIALIZER_MS:
                findings.append(
                    Finding(
                        severity="info",
                        category="expensive_serializer",
                        message=(
                            f"Serializer '{name}' took {max_dur:.1f}ms "
                            "in its slowest invocation."
                        ),
                        recommendation=(
                            "Profile field-level computation inside this serializer."
                        ),
                    )
                )

        return findings

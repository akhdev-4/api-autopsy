"""
Per-request context using contextvars — inherently async-safe.

Each request gets its own RequestContext that collectors write into.
"""

from __future__ import annotations

import contextvars
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# The context variable holding the current request's data
_current_context: contextvars.ContextVar[Optional["RequestContext"]] = (
    contextvars.ContextVar("autopsy_request_context", default=None)
)


@dataclass
class SQLQuery:
    """Captured SQL query."""

    sql: str
    params: Any = None
    duration_ms: float = 0.0
    stack_trace: str = ""


@dataclass
class HTTPCall:
    """Captured outbound HTTP call."""

    method: str = ""
    url: str = ""
    status_code: int = 0
    duration_ms: float = 0.0


@dataclass
class CacheOp:
    """Captured cache operation."""

    operation: str = ""  # get, set, delete
    key: str = ""
    hit: bool = False
    duration_ms: float = 0.0


@dataclass
class Finding:
    """An analysis finding / recommendation."""

    severity: str = "info"  # info, warning, critical
    category: str = ""
    message: str = ""
    recommendation: str = ""


@dataclass
class RequestContext:
    """Container for all per-request metrics collected by API Autopsy."""

    # Identity
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    endpoint: str = ""
    method: str = ""
    status_code: int = 0
    timestamp: float = field(default_factory=time.time)

    # Timing
    start_time_ns: int = 0
    end_time_ns: int = 0
    duration_ms: float = 0.0

    # SQL
    sql_queries: List[SQLQuery] = field(default_factory=list)
    sql_total_ms: float = 0.0
    duplicate_queries: int = 0

    # Memory
    memory_start_bytes: int = 0
    memory_end_bytes: int = 0
    memory_delta_kb: float = 0.0

    # External HTTP
    http_calls: List[HTTPCall] = field(default_factory=list)
    http_total_ms: float = 0.0

    # Cache
    cache_ops: List[CacheOp] = field(default_factory=list)
    cache_hits: int = 0
    cache_misses: int = 0

    # Serializer
    serializer_time_ms: float = 0.0
    serializer_details: List[Dict[str, Any]] = field(default_factory=list)

    # Middleware timing
    middleware_timings: Dict[str, float] = field(default_factory=dict)

    # Async safety
    async_violations: List[str] = field(default_factory=list)
    is_async_endpoint: bool = False

    # Analysis findings
    findings: List[Finding] = field(default_factory=list)

    # Score (computed post-request)
    performance_score: float = -1.0
    score_breakdown: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a plain dict for storage."""
        return {
            "request_id": self.request_id,
            "endpoint": self.endpoint,
            "method": self.method,
            "status_code": self.status_code,
            "timestamp": self.timestamp,
            "duration_ms": self.duration_ms,
            "sql_query_count": len(self.sql_queries),
            "sql_total_ms": self.sql_total_ms,
            "duplicate_queries": self.duplicate_queries,
            "memory_delta_kb": self.memory_delta_kb,
            "http_call_count": len(self.http_calls),
            "http_total_ms": self.http_total_ms,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "serializer_time_ms": self.serializer_time_ms,
            "async_violations": self.async_violations,
            "is_async_endpoint": self.is_async_endpoint,
            "performance_score": self.performance_score,
            "score_breakdown": self.score_breakdown,
            "findings": [
                {
                    "severity": f.severity,
                    "category": f.category,
                    "message": f.message,
                    "recommendation": f.recommendation,
                }
                for f in self.findings
            ],
            "sql_queries": [
                {"sql": q.sql, "duration_ms": q.duration_ms}
                for q in self.sql_queries[:50]  # cap for storage
            ],
            "http_calls": [
                {
                    "method": h.method,
                    "url": h.url,
                    "status_code": h.status_code,
                    "duration_ms": h.duration_ms,
                }
                for h in self.http_calls
            ],
        }


def get_context() -> Optional[RequestContext]:
    """Get the current request context."""
    return _current_context.get()


def set_context(ctx: RequestContext) -> contextvars.Token:
    """Set the current request context. Returns a token for reset."""
    return _current_context.set(ctx)


def reset_context(token: contextvars.Token) -> None:
    """Reset the context variable to its previous state."""
    _current_context.reset(token)

"""
ORM Analyzer — detects N+1 queries, missing select_related/prefetch_related,
and inefficient query patterns.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import List

from api_autopsy.analyzers.base import BaseAnalyzer
from api_autopsy.core.context import Finding, RequestContext
from api_autopsy.core.registry import register_analyzer

# Patterns for normalizing SQL
_PARAM_PATTERN = re.compile(r"(%s|\$\d+|\?|:\w+)")
_IN_PATTERN = re.compile(r"IN\s*\([^)]+\)", re.IGNORECASE)
_WHITESPACE = re.compile(r"\s+")


def _normalize_sql(sql: str) -> str:
    """Normalize SQL by replacing parameters and collapsing whitespace."""
    s = _PARAM_PATTERN.sub("?", sql)
    s = _IN_PATTERN.sub("IN (?)", s)
    s = _WHITESPACE.sub(" ", s).strip().upper()
    return s


def _extract_table(sql: str) -> str:
    """Best-effort table name extraction from a SQL query."""
    upper = sql.upper()
    for keyword in ("FROM", "UPDATE", "INTO"):
        idx = upper.find(keyword)
        if idx != -1:
            parts = sql[idx:].split()
            if len(parts) >= 2:
                return parts[1].strip('"').strip("'").strip("`").split(".")[-1]
    return "unknown"


@register_analyzer
class ORMAnalyzer(BaseAnalyzer):
    """Detects ORM-level performance issues from captured SQL queries."""

    # Thresholds
    N1_THRESHOLD = 3  # queries with same pattern before flagging N+1
    HIGH_QUERY_COUNT = 20
    SLOW_QUERY_MS = 100.0

    def analyze(self, ctx: RequestContext) -> List[Finding]:
        findings: List[Finding] = []

        if not ctx.sql_queries:
            return findings

        # --- N+1 detection ---
        pattern_counts: Counter[str] = Counter()
        pattern_tables: dict[str, str] = {}
        for q in ctx.sql_queries:
            normalized = _normalize_sql(q.sql)
            pattern_counts[normalized] += 1
            if normalized not in pattern_tables:
                pattern_tables[normalized] = _extract_table(q.sql)

        for pattern, count in pattern_counts.most_common():
            if count >= self.N1_THRESHOLD:
                table = pattern_tables.get(pattern, "unknown")
                findings.append(
                    Finding(
                        severity="critical",
                        category="n_plus_one",
                        message=(
                            f"N+1 query detected: {count} similar queries "
                            f"on table '{table}'"
                        ),
                        recommendation=(
                            f"Add select_related() or prefetch_related() for "
                            f"'{table}' to reduce {count} queries to 1-2."
                        ),
                    )
                )

        # --- Duplicate queries ---
        if ctx.duplicate_queries > 0:
            findings.append(
                Finding(
                    severity="warning",
                    category="duplicate_queries",
                    message=f"{ctx.duplicate_queries} duplicate SQL queries detected.",
                    recommendation=(
                        "Cache query results or restructure code to avoid "
                        "executing identical queries multiple times."
                    ),
                )
            )

        # --- High query count ---
        total = len(ctx.sql_queries)
        if total >= self.HIGH_QUERY_COUNT:
            findings.append(
                Finding(
                    severity="warning",
                    category="high_query_count",
                    message=f"{total} SQL queries in a single request.",
                    recommendation=(
                        "Consider using select_related(), prefetch_related(), "
                        "or aggregation to reduce query count."
                    ),
                )
            )

        # --- Slow individual queries ---
        for q in ctx.sql_queries:
            if q.duration_ms >= self.SLOW_QUERY_MS:
                table = _extract_table(q.sql)
                findings.append(
                    Finding(
                        severity="warning",
                        category="slow_query",
                        message=(
                            f"Slow query ({q.duration_ms:.1f}ms) "
                            f"on table '{table}'"
                        ),
                        recommendation=(
                            "Check for missing indexes, optimize the query, "
                            "or consider caching the result."
                        ),
                    )
                )

        # --- Unindexed WHERE patterns ---
        # Heuristic: WHERE on non-id columns with long execution times
        where_pattern = re.compile(
            r"WHERE\s+[\"']?(\w+)[\"']?\s*=", re.IGNORECASE
        )
        slow_filters: defaultdict[str, int] = defaultdict(int)
        for q in ctx.sql_queries:
            if q.duration_ms > 50:
                match = where_pattern.search(q.sql)
                if match:
                    col = match.group(1).lower()
                    if col not in ("id", "pk"):
                        slow_filters[col] += 1

        for col, count in slow_filters.items():
            if count >= 2:
                findings.append(
                    Finding(
                        severity="info",
                        category="unindexed_filter",
                        message=(
                            f"Column '{col}' used in slow WHERE clauses "
                            f"{count} times."
                        ),
                        recommendation=(
                            f"Consider adding a database index on column '{col}'."
                        ),
                    )
                )

        return findings

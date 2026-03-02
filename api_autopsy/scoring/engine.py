"""
Performance Scoring Engine.

Generates a 0–100 score per endpoint based on:
  - Latency (30%)
  - Query efficiency (30%)
  - Memory usage (20%)
  - Async correctness (20%)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict

from api_autopsy.config import get_config
from api_autopsy.core.context import RequestContext


@dataclass
class EndpointScore:
    """Score breakdown for a single request."""

    overall: float = 0.0
    latency_score: float = 0.0
    query_score: float = 0.0
    memory_score: float = 0.0
    async_score: float = 0.0
    breakdown: Dict[str, float] = field(default_factory=dict)


def _decay_score(value: float, ideal: float, maximum: float) -> float:
    """
    Exponential decay scoring:
      - value <= ideal → 100
      - value >= maximum → 0
      - smooth exponential decay in between
    """
    if value <= ideal:
        return 100.0
    if value >= maximum:
        return 0.0
    ratio = (value - ideal) / (maximum - ideal)
    return max(0.0, 100.0 * math.exp(-3.0 * ratio))


def compute_score(ctx: RequestContext) -> EndpointScore:
    """Compute the performance score for a request context."""
    cfg = get_config()

    # --- Latency score (30%) ---
    latency = _decay_score(
        ctx.duration_ms,
        cfg.latency_ideal_ms,
        cfg.latency_max_ms,
    )

    # --- Query efficiency score (30%) ---
    query_count = len(ctx.sql_queries)
    query_count_score = _decay_score(
        query_count,
        cfg.query_count_ideal,
        cfg.query_count_max,
    )

    # Penalize duplicates
    dup_penalty = min(30.0, ctx.duplicate_queries * 5.0)

    # Penalize N+1 (from findings)
    n1_count = sum(1 for f in ctx.findings if f.category == "n_plus_one")
    n1_penalty = min(40.0, n1_count * 20.0)

    query_efficiency = max(0.0, query_count_score - dup_penalty - n1_penalty)

    # --- Memory score (20%) ---
    memory = _decay_score(
        abs(ctx.memory_delta_kb),
        cfg.memory_ideal_kb,
        cfg.memory_max_kb,
    )

    # --- Async correctness score (20%) ---
    if ctx.is_async_endpoint:
        violation_count = len(ctx.async_violations)
        async_correctness = max(0.0, 100.0 - violation_count * 50.0)
    else:
        async_correctness = 100.0  # N/A for sync endpoints

    # --- Weighted overall ---
    overall = (
        latency * 0.30
        + query_efficiency * 0.30
        + memory * 0.20
        + async_correctness * 0.20
    )

    score = EndpointScore(
        overall=round(overall, 1),
        latency_score=round(latency, 1),
        query_score=round(query_efficiency, 1),
        memory_score=round(memory, 1),
        async_score=round(async_correctness, 1),
        breakdown={
            "latency": round(latency, 1),
            "query_efficiency": round(query_efficiency, 1),
            "memory": round(memory, 1),
            "async_correctness": round(async_correctness, 1),
        },
    )
    return score

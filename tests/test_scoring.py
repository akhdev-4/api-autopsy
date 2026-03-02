"""
Tests for the scoring engine.
"""

from api_autopsy.core.context import RequestContext, SQLQuery, Finding
from api_autopsy.scoring.engine import compute_score, _decay_score


class TestDecayScore:
    def test_at_ideal(self):
        assert _decay_score(100, 200, 5000) == 100.0

    def test_at_maximum(self):
        assert _decay_score(5000, 200, 5000) == 0.0

    def test_above_maximum(self):
        assert _decay_score(10000, 200, 5000) == 0.0

    def test_mid_range(self):
        score = _decay_score(2600, 200, 5000)
        assert 0 < score < 100


class TestComputeScore:
    def test_perfect_score(self):
        ctx = RequestContext(duration_ms=50.0, memory_delta_kb=100.0)
        score = compute_score(ctx)
        assert score.overall >= 90

    def test_terrible_score(self):
        ctx = RequestContext(duration_ms=8000.0, memory_delta_kb=50000.0)
        ctx.sql_queries = [
            SQLQuery(sql=f"SELECT * FROM t{i}", duration_ms=100.0) for i in range(60)
        ]
        ctx.duplicate_queries = 30
        ctx.findings = [
            Finding(severity="critical", category="n_plus_one", message="N+1")
            for _ in range(5)
        ]
        score = compute_score(ctx)
        assert score.overall <= 20

    def test_async_violations_reduce_score(self):
        ctx = RequestContext(
            duration_ms=50.0,
            memory_delta_kb=100.0,
            is_async_endpoint=True,
            async_violations=["blocking call 1", "blocking call 2"],
        )
        score = compute_score(ctx)
        assert score.async_score == 0.0

    def test_score_breakdown_present(self):
        ctx = RequestContext(duration_ms=100.0)
        score = compute_score(ctx)
        assert "latency" in score.breakdown
        assert "query_efficiency" in score.breakdown
        assert "memory" in score.breakdown
        assert "async_correctness" in score.breakdown

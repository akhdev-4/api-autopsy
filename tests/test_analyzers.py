"""
Tests for analyzers.
"""

from api_autopsy.core.context import RequestContext, SQLQuery, Finding


class TestORMAnalyzer:
    def test_detects_n_plus_one(self):
        from api_autopsy.analyzers.orm import ORMAnalyzer

        ctx = RequestContext()
        ctx.sql_queries = [
            SQLQuery(sql="SELECT * FROM users WHERE id = ?", duration_ms=1.0)
            for _ in range(5)
        ]
        ctx.duplicate_queries = 4

        analyzer = ORMAnalyzer()
        findings = analyzer.analyze(ctx)

        categories = [f.category for f in findings]
        assert "n_plus_one" in categories

    def test_detects_duplicates(self):
        from api_autopsy.analyzers.orm import ORMAnalyzer

        ctx = RequestContext()
        ctx.sql_queries = [
            SQLQuery(sql="SELECT * FROM posts WHERE id = ?", duration_ms=1.0),
            SQLQuery(sql="SELECT * FROM posts WHERE id = ?", duration_ms=1.0),
        ]
        ctx.duplicate_queries = 1

        analyzer = ORMAnalyzer()
        findings = analyzer.analyze(ctx)

        categories = [f.category for f in findings]
        assert "duplicate_queries" in categories

    def test_detects_high_query_count(self):
        from api_autopsy.analyzers.orm import ORMAnalyzer

        ctx = RequestContext()
        ctx.sql_queries = [
            SQLQuery(sql=f"SELECT * FROM table_{i} WHERE id = ?", duration_ms=1.0)
            for i in range(25)
        ]

        analyzer = ORMAnalyzer()
        findings = analyzer.analyze(ctx)

        categories = [f.category for f in findings]
        assert "high_query_count" in categories

    def test_no_findings_for_clean_queries(self):
        from api_autopsy.analyzers.orm import ORMAnalyzer

        ctx = RequestContext()
        ctx.sql_queries = [
            SQLQuery(sql="SELECT * FROM users WHERE id = ?", duration_ms=1.0),
            SQLQuery(sql="SELECT * FROM posts WHERE id = ?", duration_ms=2.0),
        ]

        analyzer = ORMAnalyzer()
        findings = analyzer.analyze(ctx)

        # Should have no critical findings
        assert not any(f.severity == "critical" for f in findings)

    def test_empty_queries(self):
        from api_autopsy.analyzers.orm import ORMAnalyzer

        ctx = RequestContext()
        analyzer = ORMAnalyzer()
        findings = analyzer.analyze(ctx)

        assert findings == []


class TestSerializerProfiler:
    def test_detects_slow_serialization(self):
        from api_autopsy.analyzers.serializer import SerializerProfiler

        ctx = RequestContext()
        ctx.serializer_time_ms = 100.0
        ctx.serializer_details = [
            {"serializer": "UserSerializer", "duration_ms": 100.0},
        ]

        profiler = SerializerProfiler()
        findings = profiler.analyze(ctx)

        categories = [f.category for f in findings]
        assert "slow_serialization" in categories

    def test_detects_nested_serializers(self):
        from api_autopsy.analyzers.serializer import SerializerProfiler

        ctx = RequestContext()
        ctx.serializer_time_ms = 30.0
        ctx.serializer_details = [
            {"serializer": "CommentSerializer", "duration_ms": 5.0}
            for _ in range(10)
        ]

        profiler = SerializerProfiler()
        findings = profiler.analyze(ctx)

        categories = [f.category for f in findings]
        assert "nested_serializer" in categories

    def test_no_findings_for_fast_serializers(self):
        from api_autopsy.analyzers.serializer import SerializerProfiler

        ctx = RequestContext()
        ctx.serializer_time_ms = 5.0
        ctx.serializer_details = [
            {"serializer": "UserSerializer", "duration_ms": 5.0},
        ]

        profiler = SerializerProfiler()
        findings = profiler.analyze(ctx)

        assert len(findings) == 0


class TestAsyncSafetyAnalyzer:
    def test_reports_violations_from_context(self):
        from api_autopsy.analyzers.async_safety import AsyncSafetyAnalyzer

        ctx = RequestContext()
        ctx.async_violations = [
            "time.sleep(1) called in async context.",
        ]

        analyzer = AsyncSafetyAnalyzer()
        findings = analyzer.analyze(ctx)

        assert len(findings) == 1
        assert findings[0].severity == "critical"
        assert findings[0].category == "async_violation"

    def test_no_findings_without_violations(self):
        from api_autopsy.analyzers.async_safety import AsyncSafetyAnalyzer

        ctx = RequestContext()
        analyzer = AsyncSafetyAnalyzer()
        findings = analyzer.analyze(ctx)

        assert len(findings) == 0

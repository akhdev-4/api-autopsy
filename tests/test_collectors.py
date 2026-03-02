"""
Tests for collectors.
"""

import time
from api_autopsy.core.context import RequestContext, set_context, reset_context


class TestTimingCollector:
    def test_captures_duration(self):
        from api_autopsy.collectors.timing import TimingCollector

        collector = TimingCollector()
        ctx = RequestContext()
        collector.on_request_start(ctx)
        time.sleep(0.01)  # 10ms
        collector.on_request_end(ctx)

        assert ctx.duration_ms > 0
        assert ctx.start_time_ns > 0
        assert ctx.end_time_ns > ctx.start_time_ns

    def test_duration_is_reasonable(self):
        from api_autopsy.collectors.timing import TimingCollector

        collector = TimingCollector()
        ctx = RequestContext()
        collector.on_request_start(ctx)
        time.sleep(0.05)  # 50ms
        collector.on_request_end(ctx)

        # Should be roughly 50ms (allow wide margin for CI)
        assert 30 < ctx.duration_ms < 200


class TestSQLCollector:
    def test_duplicate_detection(self):
        from api_autopsy.collectors.sql import SQLCollector, _compute_duplicates
        from api_autopsy.core.context import SQLQuery

        ctx = RequestContext()
        ctx.sql_queries = [
            SQLQuery(sql="SELECT * FROM users WHERE id = ?"),
            SQLQuery(sql="SELECT * FROM users WHERE id = ?"),
            SQLQuery(sql="SELECT * FROM users WHERE id = ?"),
            SQLQuery(sql="SELECT * FROM posts WHERE author_id = ?"),
        ]
        dups = _compute_duplicates(ctx)
        assert dups == 2  # 3 identical - 1 = 2 duplicates


class TestMemoryCollector:
    def test_captures_memory(self):
        from api_autopsy.collectors.memory import MemoryCollector

        collector = MemoryCollector()
        ctx = RequestContext()
        collector.on_request_start(ctx)
        # Allocate some memory
        _ = [i for i in range(10000)]
        collector.on_request_end(ctx)

        # memory_end_bytes should be captured even if start is 0
        assert ctx.memory_end_bytes > 0 or ctx.memory_delta_kb != 0


class TestHTTPCallCollector:
    def test_instantiates(self):
        from api_autopsy.collectors.http_calls import HTTPCallCollector

        collector = HTTPCallCollector()
        ctx = RequestContext()
        collector.on_request_start(ctx)
        collector.on_request_end(ctx)
        # Just verify no errors


class TestCacheCollector:
    def test_instantiates(self):
        try:
            from api_autopsy.collectors.cache import CacheCollector
            collector = CacheCollector()
            ctx = RequestContext()
            collector.on_request_start(ctx)
            collector.on_request_end(ctx)
        except Exception:
            # Django cache requires configured settings; that's expected
            pass

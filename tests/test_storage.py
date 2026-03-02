"""
Tests for the SQLite storage backend.
"""

import time
import tempfile
import os

import pytest

from api_autopsy.storage.sqlite import SQLiteStorage


@pytest.fixture
def storage():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    s = SQLiteStorage(dsn=path)
    yield s
    s.close()
    try:
        os.unlink(path)
    except OSError:
        pass


class TestSQLiteStorage:
    def test_store_and_query(self, storage):
        data = {
            "request_id": "abc123",
            "endpoint": "/api/users/",
            "method": "GET",
            "status_code": 200,
            "timestamp": time.time(),
            "duration_ms": 120.5,
            "sql_query_count": 5,
            "sql_total_ms": 15.0,
            "duplicate_queries": 1,
            "memory_delta_kb": 256.0,
            "performance_score": 85.0,
            "score_breakdown": {"latency": 90, "query_efficiency": 80},
            "findings": [{"severity": "warning", "message": "test"}],
        }
        storage.store(data)
        results = storage.query(endpoint="/api/users/")
        assert len(results) == 1
        assert results[0]["request_id"] == "abc123"
        assert results[0]["duration_ms"] == 120.5

    def test_endpoint_summaries(self, storage):
        for i in range(5):
            storage.store({
                "request_id": f"req_{i}",
                "endpoint": "/api/posts/",
                "method": "GET",
                "timestamp": time.time(),
                "duration_ms": 100 + i * 20,
                "sql_query_count": 3 + i,
                "performance_score": 70 + i * 5,
            })
        summaries = storage.get_endpoint_summaries()
        assert len(summaries) == 1
        assert summaries[0]["request_count"] == 5
        assert summaries[0]["avg_duration_ms"] > 0

    def test_cleanup(self, storage):
        old_time = time.time() - 100000
        storage.store({
            "request_id": "old",
            "endpoint": "/old",
            "method": "GET",
            "timestamp": old_time,
        })
        storage.store({
            "request_id": "new",
            "endpoint": "/new",
            "method": "GET",
            "timestamp": time.time(),
        })
        deleted = storage.cleanup(before_timestamp=time.time() - 50000)
        assert deleted == 1
        remaining = storage.query()
        assert len(remaining) == 1
        assert remaining[0]["request_id"] == "new"

    def test_timeline(self, storage):
        now = time.time()
        for i in range(3):
            storage.store({
                "request_id": f"tl_{i}",
                "endpoint": "/api/test/",
                "method": "GET",
                "timestamp": now - i * 60,
                "duration_ms": 100 + i * 10,
                "performance_score": 80,
            })
        timeline = storage.get_timeline(hours=1)
        assert len(timeline) >= 1

    def test_query_with_filters(self, storage):
        storage.store({
            "request_id": "get1",
            "endpoint": "/api/users/",
            "method": "GET",
            "timestamp": time.time(),
        })
        storage.store({
            "request_id": "post1",
            "endpoint": "/api/users/",
            "method": "POST",
            "timestamp": time.time(),
        })
        get_results = storage.query(method="GET")
        assert len(get_results) == 1
        assert get_results[0]["method"] == "GET"

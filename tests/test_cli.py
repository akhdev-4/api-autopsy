"""
Tests for the CLI commands.
"""

import json
import os
import tempfile
import time

import pytest

from api_autopsy.cli.main import _compute_report, _check_regression


@pytest.fixture
def populated_storage():
    from api_autopsy.storage.sqlite import SQLiteStorage

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    storage = SQLiteStorage(dsn=path)
    for i in range(10):
        storage.store({
            "request_id": f"cli_{i}",
            "endpoint": f"/api/resource_{i % 3}/",
            "method": "GET",
            "status_code": 200,
            "timestamp": time.time() - i * 60,
            "duration_ms": 50 + i * 15,
            "sql_query_count": 2 + i,
            "performance_score": 90 - i * 5,
            "findings": (
                [{"severity": "warning", "category": "test", "message": f"Finding {i}"}]
                if i % 3 == 0
                else []
            ),
        })
    yield storage
    storage.close()
    os.unlink(path)


class TestComputeReport:
    def test_generates_report(self, populated_storage):
        report = _compute_report(populated_storage)
        assert "total_endpoints" in report
        assert "average_score" in report
        assert "findings" in report
        assert "endpoints" in report
        assert report["total_endpoints"] > 0
        assert report["total_requests"] == 10

    def test_deduplicates_findings(self, populated_storage):
        report = _compute_report(populated_storage)
        # Findings should be deduplicated
        messages = [f["message"] for f in report["findings"]]
        assert len(messages) == len(set(messages))


class TestRegressionCheck:
    def test_no_regression_good_score(self):
        report = {"average_score": 85.0}
        assert not _check_regression(report, None, 50.0)

    def test_regression_bad_score(self):
        report = {"average_score": 30.0}
        assert _check_regression(report, None, 50.0)

    def test_regression_against_baseline(self):
        report = {"average_score": 60.0}
        baseline = {"average_score": 90.0}

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(baseline, f)
            f.flush()
            path = f.name

        try:
            # 60 < 90 - 10 → regression
            assert _check_regression(report, path, 10.0)
        finally:
            os.unlink(path)

    def test_no_regression_against_baseline(self):
        report = {"average_score": 85.0}
        baseline = {"average_score": 90.0}

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(baseline, f)
            f.flush()
            path = f.name

        try:
            # 85 >= 90 - 10 → no regression
            assert not _check_regression(report, path, 10.0)
        finally:
            os.unlink(path)

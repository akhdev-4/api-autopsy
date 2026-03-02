"""
Shared test fixtures for API Autopsy.
"""

import os
import sys
import tempfile

import pytest

# Ensure the package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def reset_registry():
    """Reset the collector/analyzer registry between tests."""
    from api_autopsy.core.registry import clear_registry

    clear_registry()
    yield
    clear_registry()


@pytest.fixture
def sample_context():
    """Create a sample RequestContext with realistic data."""
    from api_autopsy.core.context import RequestContext, SQLQuery, HTTPCall

    ctx = RequestContext(
        endpoint="/api/users/",
        method="GET",
        status_code=200,
        duration_ms=150.0,
    )
    ctx.sql_queries = [
        SQLQuery(sql="SELECT * FROM users WHERE id = %s", duration_ms=2.0),
        SQLQuery(sql="SELECT * FROM users WHERE id = %s", duration_ms=1.5),
        SQLQuery(sql="SELECT * FROM users WHERE id = %s", duration_ms=1.8),
        SQLQuery(sql="SELECT * FROM users WHERE id = %s", duration_ms=2.1),
        SQLQuery(sql="SELECT * FROM profiles WHERE user_id = %s", duration_ms=3.0),
    ]
    ctx.sql_total_ms = sum(q.duration_ms for q in ctx.sql_queries)
    ctx.duplicate_queries = 3
    ctx.memory_delta_kb = 256.0
    ctx.http_calls = [
        HTTPCall(method="GET", url="https://api.example.com/v1/data", status_code=200, duration_ms=50.0),
    ]
    ctx.http_total_ms = 50.0
    ctx.cache_hits = 3
    ctx.cache_misses = 1
    return ctx


@pytest.fixture
def sqlite_storage():
    """Create a temporary SQLite storage instance."""
    from api_autopsy.storage.sqlite import SQLiteStorage

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    storage = SQLiteStorage(dsn=path)
    yield storage
    storage.close()
    try:
        os.unlink(path)
    except OSError:
        pass


@pytest.fixture(autouse=True)
def reset_config():
    """Reset config singleton between tests."""
    from api_autopsy.config import reset_config

    reset_config()
    yield
    reset_config()

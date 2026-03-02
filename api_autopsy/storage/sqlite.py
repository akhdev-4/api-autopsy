"""
SQLite storage backend — zero-configuration default.

Uses stdlib sqlite3 for synchronous operations.
Tables are auto-created on first use.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

from api_autopsy.storage.base import BaseStorage

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS autopsy_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    endpoint TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT '',
    status_code INTEGER DEFAULT 0,
    timestamp REAL NOT NULL,
    duration_ms REAL DEFAULT 0,
    sql_query_count INTEGER DEFAULT 0,
    sql_total_ms REAL DEFAULT 0,
    duplicate_queries INTEGER DEFAULT 0,
    memory_delta_kb REAL DEFAULT 0,
    http_call_count INTEGER DEFAULT 0,
    http_total_ms REAL DEFAULT 0,
    cache_hits INTEGER DEFAULT 0,
    cache_misses INTEGER DEFAULT 0,
    serializer_time_ms REAL DEFAULT 0,
    performance_score REAL DEFAULT -1,
    score_breakdown TEXT DEFAULT '{}',
    findings TEXT DEFAULT '[]',
    async_violations TEXT DEFAULT '[]',
    is_async_endpoint INTEGER DEFAULT 0,
    sql_queries TEXT DEFAULT '[]',
    http_calls TEXT DEFAULT '[]'
);
"""

_CREATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_endpoint ON autopsy_requests(endpoint);",
    "CREATE INDEX IF NOT EXISTS idx_timestamp ON autopsy_requests(timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_score ON autopsy_requests(performance_score);",
]


class SQLiteStorage(BaseStorage):
    """Thread-safe SQLite storage backend."""

    def __init__(self, dsn: str = "autopsy.db") -> None:
        self._dsn = dsn
        self._local = threading.local()
        self._ensure_tables()

    def _get_conn(self) -> sqlite3.Connection:
        """Get a thread-local connection."""
        if not hasattr(self._local, "conn") or self._local.conn is None:
            conn = sqlite3.connect(self._dsn, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            self._local.conn = conn
        return self._local.conn

    def _ensure_tables(self) -> None:
        conn = self._get_conn()
        conn.execute(_CREATE_TABLE)
        for idx_sql in _CREATE_INDEXES:
            conn.execute(idx_sql)
        conn.commit()

    def store(self, data: Dict[str, Any]) -> None:
        conn = self._get_conn()
        conn.execute(
            """
            INSERT INTO autopsy_requests (
                request_id, endpoint, method, status_code, timestamp,
                duration_ms, sql_query_count, sql_total_ms, duplicate_queries,
                memory_delta_kb, http_call_count, http_total_ms,
                cache_hits, cache_misses, serializer_time_ms,
                performance_score, score_breakdown, findings,
                async_violations, is_async_endpoint,
                sql_queries, http_calls
            ) VALUES (
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?,
                ?, ?,
                ?, ?
            )
            """,
            (
                data.get("request_id", ""),
                data.get("endpoint", ""),
                data.get("method", ""),
                data.get("status_code", 0),
                data.get("timestamp", time.time()),
                data.get("duration_ms", 0),
                data.get("sql_query_count", 0),
                data.get("sql_total_ms", 0),
                data.get("duplicate_queries", 0),
                data.get("memory_delta_kb", 0),
                data.get("http_call_count", 0),
                data.get("http_total_ms", 0),
                data.get("cache_hits", 0),
                data.get("cache_misses", 0),
                data.get("serializer_time_ms", 0),
                data.get("performance_score", -1),
                json.dumps(data.get("score_breakdown", {})),
                json.dumps(data.get("findings", [])),
                json.dumps(data.get("async_violations", [])),
                1 if data.get("is_async_endpoint") else 0,
                json.dumps(data.get("sql_queries", [])),
                json.dumps(data.get("http_calls", [])),
            ),
        )
        conn.commit()

    def query(
        self,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        since_timestamp: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        sql = "SELECT * FROM autopsy_requests WHERE 1=1"
        params: list[Any] = []
        if endpoint:
            sql += " AND endpoint = ?"
            params.append(endpoint)
        if method:
            sql += " AND method = ?"
            params.append(method)
        if since_timestamp:
            sql += " AND timestamp >= ?"
            params.append(since_timestamp)
        sql += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = conn.execute(sql, params).fetchall()
        results = []
        for row in rows:
            d = dict(row)
            for json_field in (
                "score_breakdown", "findings", "async_violations",
                "sql_queries", "http_calls",
            ):
                if json_field in d and isinstance(d[json_field], str):
                    try:
                        d[json_field] = json.loads(d[json_field])
                    except (json.JSONDecodeError, TypeError):
                        pass
            results.append(d)
        return results

    def get_endpoint_summaries(self) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        rows = conn.execute(
            """
            SELECT
                endpoint,
                method,
                COUNT(*) as request_count,
                AVG(duration_ms) as avg_duration_ms,
                MAX(duration_ms) as max_duration_ms,
                MIN(duration_ms) as min_duration_ms,
                AVG(sql_query_count) as avg_queries,
                AVG(memory_delta_kb) as avg_memory_kb,
                AVG(performance_score) as avg_score,
                MIN(performance_score) as min_score,
                SUM(CASE WHEN duplicate_queries > 0 THEN 1 ELSE 0 END) as requests_with_duplicates
            FROM autopsy_requests
            WHERE endpoint != ''
            GROUP BY endpoint, method
            ORDER BY avg_score ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_timeline(
        self,
        endpoint: Optional[str] = None,
        hours: int = 24,
    ) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        since = time.time() - (hours * 3600)
        sql = """
            SELECT
                CAST(timestamp / 300 AS INTEGER) * 300 as bucket,
                AVG(duration_ms) as avg_duration,
                AVG(performance_score) as avg_score,
                COUNT(*) as request_count,
                AVG(sql_query_count) as avg_queries
            FROM autopsy_requests
            WHERE timestamp >= ?
        """
        params: list[Any] = [since]
        if endpoint:
            sql += " AND endpoint = ?"
            params.append(endpoint)
        sql += " GROUP BY bucket ORDER BY bucket"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def cleanup(self, before_timestamp: float) -> int:
        conn = self._get_conn()
        cursor = conn.execute(
            "DELETE FROM autopsy_requests WHERE timestamp < ?",
            (before_timestamp,),
        )
        conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        if hasattr(self._local, "conn") and self._local.conn:
            self._local.conn.close()
            self._local.conn = None

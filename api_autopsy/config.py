"""
Central configuration for API Autopsy.

Supports auto-detection of Django/FastAPI and sensible defaults
so users can start with zero configuration.
"""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


class Framework(Enum):
    DJANGO = "django"
    FASTAPI = "fastapi"
    UNKNOWN = "unknown"


class StorageBackend(Enum):
    SQLITE = "sqlite"
    POSTGRES = "postgres"
    REDIS = "redis"


@dataclass
class AutopsyConfig:
    """All configuration knobs for API Autopsy."""

    # Master switch
    enabled: bool = True

    # Storage
    storage_backend: StorageBackend = StorageBackend.SQLITE
    storage_dsn: str = "autopsy.db"

    # Sampling & retention
    sample_rate: float = 1.0  # 0.0–1.0
    retention_hours: int = 72

    # Dashboard
    dashboard_prefix: str = "/api-autopsy"

    # Scoring thresholds
    latency_ideal_ms: float = 200.0
    latency_max_ms: float = 5000.0
    query_count_ideal: int = 5
    query_count_max: int = 50
    memory_ideal_kb: float = 512.0
    memory_max_kb: float = 10240.0

    # Production safety
    async_logging: bool = True
    max_sql_capture: int = 200  # max SQL queries to capture per request
    max_body_capture_bytes: int = 0  # 0 = disabled

    # Auto-detected framework
    detected_framework: Framework = field(default=Framework.UNKNOWN, repr=False)

    # Extra user-supplied settings
    extra: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.detected_framework == Framework.UNKNOWN:
            self.detected_framework = detect_framework()
        self.sample_rate = max(0.0, min(1.0, self.sample_rate))


def detect_framework() -> Framework:
    """Probe installed packages to determine the active framework."""
    # Check Django first — it sets DJANGO_SETTINGS_MODULE
    if os.environ.get("DJANGO_SETTINGS_MODULE"):
        return Framework.DJANGO
    try:
        importlib.import_module("django")
        return Framework.DJANGO
    except ImportError:
        pass
    try:
        importlib.import_module("fastapi")
        return Framework.FASTAPI
    except ImportError:
        pass
    return Framework.UNKNOWN


# ---------------------------------------------------------------------------
# Singleton access
# ---------------------------------------------------------------------------
_config: Optional[AutopsyConfig] = None


def get_config(**overrides: Any) -> AutopsyConfig:
    """Return the global config, creating it on first access."""
    global _config
    if _config is None:
        # Try to pull from Django settings if available
        django_overrides = _load_django_settings()
        merged = {**django_overrides, **overrides}
        _config = AutopsyConfig(**merged)
    return _config


def configure(**kwargs: Any) -> AutopsyConfig:
    """Explicitly (re)configure. Useful in tests or FastAPI setup."""
    global _config
    _config = AutopsyConfig(**kwargs)
    return _config


def reset_config() -> None:
    """Reset the singleton (for testing)."""
    global _config
    _config = None


def _load_django_settings() -> Dict[str, Any]:
    """Extract API_AUTOPSY dict from Django settings, if available."""
    try:
        from django.conf import settings  # type: ignore[import-untyped]

        raw: Dict[str, Any] = getattr(settings, "API_AUTOPSY", {})
        mapped: Dict[str, Any] = {}
        for key, value in raw.items():
            lower = key.lower()
            if lower == "storage_backend" and isinstance(value, str):
                mapped[lower] = StorageBackend(value)
            else:
                mapped[lower] = value
        return mapped
    except Exception:
        return {}

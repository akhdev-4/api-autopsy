"""
Abstract base storage interface.
"""

from __future__ import annotations

import abc
from typing import Any, Dict, List, Optional


class BaseStorage(abc.ABC):
    """Base class for storage backends."""

    @abc.abstractmethod
    def store(self, data: Dict[str, Any]) -> None:
        """Store request data."""

    @abc.abstractmethod
    def query(
        self,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        since_timestamp: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Query stored request data."""

    @abc.abstractmethod
    def get_endpoint_summaries(self) -> List[Dict[str, Any]]:
        """Get aggregated summaries per endpoint."""

    @abc.abstractmethod
    def get_timeline(
        self,
        endpoint: Optional[str] = None,
        hours: int = 24,
    ) -> List[Dict[str, Any]]:
        """Get time-series data for the performance timeline."""

    @abc.abstractmethod
    def cleanup(self, before_timestamp: float) -> int:
        """Delete records older than the given timestamp. Returns count deleted."""

    @abc.abstractmethod
    def close(self) -> None:
        """Close the storage connection."""

"""
Abstract base class for all collectors.
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from api_autopsy.core.context import RequestContext


class BaseCollector(abc.ABC):
    """
    Base class for metric collectors.

    Lifecycle:
        on_request_start(ctx) -> called at the beginning of a request
        on_request_end(ctx)   -> called at the end of a request
    """

    @abc.abstractmethod
    def on_request_start(self, ctx: RequestContext) -> None:
        """Begin collecting metrics for a new request."""

    @abc.abstractmethod
    def on_request_end(self, ctx: RequestContext) -> None:
        """Finalize and store collected metrics into the context."""

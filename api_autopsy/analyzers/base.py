"""
Abstract base class for analyzers.
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from api_autopsy.core.context import Finding, RequestContext


class BaseAnalyzer(abc.ABC):
    """
    Base class for performance analyzers.

    Analyzers examine collected request data and produce findings
    with actionable recommendations.
    """

    @abc.abstractmethod
    def analyze(self, ctx: RequestContext) -> List[Finding]:
        """Analyze the collected data and return findings."""

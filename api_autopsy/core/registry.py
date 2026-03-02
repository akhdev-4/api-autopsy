"""
Collector and analyzer registry.

Provides decorators and functions to register/discover
custom collectors and analyzers (extensibility).
"""

from __future__ import annotations

from typing import Dict, List, Type

_collectors: Dict[str, Type] = {}
_analyzers: Dict[str, Type] = {}


def register_collector(cls: Type) -> Type:
    """Register a collector class."""
    _collectors[cls.__name__] = cls
    return cls


def register_analyzer(cls: Type) -> Type:
    """Register an analyzer class."""
    _analyzers[cls.__name__] = cls
    return cls


def get_collectors() -> List[Type]:
    """Return all registered collector classes."""
    return list(_collectors.values())


def get_analyzers() -> List[Type]:
    """Return all registered analyzer classes."""
    return list(_analyzers.values())


def clear_registry() -> None:
    """Clear all registrations (for testing)."""
    _collectors.clear()
    _analyzers.clear()

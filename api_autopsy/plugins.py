"""
Plugin system for API Autopsy.

Allows users to register custom analyzers, collectors,
and metrics via decorators or setuptools entry points.
"""

from __future__ import annotations

import importlib.metadata
import logging
from typing import Type

from api_autopsy.core.registry import register_analyzer, register_collector

logger = logging.getLogger("api_autopsy.plugins")

__all__ = [
    "register_analyzer",
    "register_collector",
    "discover_plugins",
]


def discover_plugins() -> None:
    """
    Discover and load plugins registered via setuptools entry points.

    Plugins can be registered in pyproject.toml like:

        [project.entry-points."api_autopsy.plugins"]
        my_plugin = "my_package.autopsy_plugin:register"

    The entry point callable will be invoked with no arguments.
    """
    try:
        eps = importlib.metadata.entry_points()
        # Python 3.9 compat
        if hasattr(eps, "select"):
            group_eps = eps.select(group="api_autopsy.plugins")
        else:
            group_eps = eps.get("api_autopsy.plugins", [])

        for ep in group_eps:
            try:
                plugin_fn = ep.load()
                if callable(plugin_fn):
                    plugin_fn()
                logger.info("Loaded plugin: %s", ep.name)
            except Exception as exc:
                logger.warning("Failed to load plugin %s: %s", ep.name, exc)
    except Exception as exc:
        logger.debug("Plugin discovery failed: %s", exc)

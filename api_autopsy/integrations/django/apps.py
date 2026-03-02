"""
Django AppConfig for API Autopsy.

When added to INSTALLED_APPS as 'api_autopsy', this auto-registers
the middleware and installs collector hooks.
"""

from __future__ import annotations

try:
    from django.apps import AppConfig  # type: ignore

    class APIAutopsyConfig(AppConfig):
        name = "api_autopsy"
        verbose_name = "API Autopsy"
        default_auto_field = "django.db.models.BigAutoField"

        def ready(self) -> None:
            from api_autopsy.config import get_config

            cfg = get_config()
            if not cfg.enabled:
                return

            # Force import collectors to install hooks
            import api_autopsy.collectors.sql  # noqa: F401
            import api_autopsy.collectors.cache  # noqa: F401
            import api_autopsy.collectors.http_calls  # noqa: F401

except ImportError:
    pass

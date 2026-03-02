"""
API Autopsy — Production-grade API performance analysis for Django and FastAPI.
"""

__version__ = "0.1.0"

from api_autopsy.config import AutopsyConfig, get_config

__all__ = ["__version__", "AutopsyConfig", "get_config"]

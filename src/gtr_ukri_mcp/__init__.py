"""gtr-ukri-mcp: MCP server for the UKRI Gateway to Research API v3."""

from .client import GtrApiError, GtrClient
from .server import mcp

__all__ = ["GtrApiError", "GtrClient", "mcp"]
__version__ = "0.1.0"

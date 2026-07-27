"""Runtime configuration with sensible local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    """Service URLs used by the local reference implementation."""

    gateway_url: str = os.getenv("APG_GATEWAY_URL", "http://127.0.0.1:8000")
    inventory_agent_url: str = os.getenv(
        "APG_INVENTORY_AGENT_URL", "http://127.0.0.1:9001"
    )
    shipping_agent_url: str = os.getenv(
        "APG_SHIPPING_AGENT_URL", "http://127.0.0.1:9002"
    )
    tool_server_url: str = os.getenv("APG_TOOL_SERVER_URL", "http://127.0.0.1:9100/mcp")
    request_timeout_seconds: float = float(os.getenv("APG_REQUEST_TIMEOUT_SECONDS", "5"))


settings = Settings()

"""Shipping specialist agent exposed through A2A."""

from __future__ import annotations

from typing import Any

from agent_protocol_gateway.config import settings
from agent_protocol_gateway.models import DelegatedOrderRequest
from agent_protocol_gateway.protocols.a2a import (
    AgentCard,
    AgentInterface,
    AgentSkill,
    create_agent_app,
)
from agent_protocol_gateway.protocols.mcp import MCPClient


async def handle_shipping_task(payload: dict[str, Any]) -> dict[str, Any]:
    request = DelegatedOrderRequest.model_validate(payload)
    if request.operation != "plan_order":
        raise ValueError(f"Unsupported operation: {request.operation}")

    async with MCPClient(
        settings.tool_server_url,
        allowed_tools={"estimate_shipping"},
        timeout_seconds=settings.request_timeout_seconds,
    ) as mcp:
        estimate = await mcp.call_tool(
            "estimate_shipping",
            {"postalCode": request.postal_code, "quantity": request.quantity},
        )

    return {**estimate, "toolsUsed": ["estimate_shipping"]}


card = AgentCard(
    name="Shipping Agent",
    description="Estimates U.S. delivery time and shipping cost through an MCP tool.",
    supported_interfaces=[AgentInterface(url=settings.shipping_agent_url)],
    skills=[
        AgentSkill(
            id="shipping-estimate",
            name="Shipping estimate",
            description="Calculates a delivery zone, cost, and delivery estimate.",
            tags=["shipping", "delivery", "commerce"],
            examples=["How much does delivery to 07044 cost?"],
        )
    ],
)

app = create_agent_app(card=card, handler=handle_shipping_task)

"""Inventory specialist agent exposed through A2A."""

from __future__ import annotations

import asyncio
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


async def handle_inventory_task(payload: dict[str, Any]) -> dict[str, Any]:
    request = DelegatedOrderRequest.model_validate(payload)
    if request.operation != "plan_order":
        raise ValueError(f"Unsupported operation: {request.operation}")

    async with MCPClient(
        settings.tool_server_url,
        allowed_tools={"check_inventory", "get_price"},
        timeout_seconds=settings.request_timeout_seconds,
    ) as mcp:
        inventory, price = await asyncio.gather(
            mcp.call_tool(
                "check_inventory",
                {"productId": request.product_id, "quantity": request.quantity},
            ),
            mcp.call_tool("get_price", {"productId": request.product_id}),
        )

    unit_price = float(price["unitPrice"])
    return {
        **inventory,
        "unitPrice": unit_price,
        "subtotal": round(unit_price * request.quantity, 2),
        "currency": price["currency"],
        "toolsUsed": ["check_inventory", "get_price"],
    }


card = AgentCard(
    name="Inventory Agent",
    description="Checks product availability and pricing through MCP tools.",
    supported_interfaces=[AgentInterface(url=settings.inventory_agent_url)],
    skills=[
        AgentSkill(
            id="inventory-pricing",
            name="Inventory and pricing",
            description="Checks stock and calculates the order subtotal.",
            tags=["inventory", "pricing", "commerce"],
            examples=["Can two wireless headphones be ordered?"],
        )
    ],
)

app = create_agent_app(card=card, handler=handle_inventory_task)

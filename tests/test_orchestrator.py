from typing import Any

import pytest

from agent_protocol_gateway.models import OrderPlanRequest
from agent_protocol_gateway.orchestrator import OrderOrchestrator
from agent_protocol_gateway.protocols.a2a import (
    AgentCard,
    AgentInterface,
    AgentSkill,
    Artifact,
    DataPart,
    Task,
    TaskStatus,
)


def make_card(name: str, url: str) -> AgentCard:
    return AgentCard(
        name=name,
        description=f"{name} test card",
        supported_interfaces=[AgentInterface(url=url)],
        skills=[
            AgentSkill(
                id=name.lower().replace(" ", "-"),
                name=name,
                description="Test skill",
                tags=["test"],
                examples=["test"],
            )
        ],
    )


class FakeA2AClient:
    async def discover(self, url: str) -> AgentCard:
        if "inventory" in url:
            return make_card("Inventory Agent", url)
        return make_card("Shipping Agent", url)

    async def send_data(
        self,
        card: AgentCard,
        payload: dict[str, Any],
        *,
        context_id: str,
    ) -> Task:
        if card.name == "Inventory Agent":
            result = {
                "productId": payload["productId"],
                "productName": "Wireless Headphones",
                "available": True,
                "availableStock": 12,
                "unitPrice": 129.99,
                "subtotal": 259.98,
                "toolsUsed": ["check_inventory", "get_price"],
            }
        else:
            result = {
                "zone": "East",
                "estimatedBusinessDays": 2,
                "shippingCost": 9.45,
                "toolsUsed": ["estimate_shipping"],
            }

        return Task(
            context_id=context_id,
            status=TaskStatus(state="TASK_STATE_COMPLETED"),
            artifacts=[Artifact(name="result", parts=[DataPart(data=result)])],
        )


@pytest.mark.asyncio
async def test_orchestrator_combines_agent_artifacts() -> None:
    orchestrator = OrderOrchestrator(
        a2a_client=FakeA2AClient(),  # type: ignore[arg-type]
        inventory_agent_url="http://inventory",
        shipping_agent_url="http://shipping",
    )

    result = await orchestrator.plan_order(
        OrderPlanRequest(
            productId="wireless-headphones",
            quantity=2,
            postalCode="07044",
        )
    )

    assert result.totals.order_total == 269.43
    assert result.inventory.available is True
    assert [delegation.agent for delegation in result.delegations] == [
        "Inventory Agent",
        "Shipping Agent",
    ]

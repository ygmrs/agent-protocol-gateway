"""Gateway orchestration for agent discovery, delegation, and aggregation."""

from __future__ import annotations

import asyncio
from uuid import uuid4

from agent_protocol_gateway.config import settings
from agent_protocol_gateway.models import (
    DelegatedOrderRequest,
    DelegationSummary,
    InventorySummary,
    OrderPlanRequest,
    OrderPlanResponse,
    ProductSummary,
    ShippingSummary,
    TotalsSummary,
)
from agent_protocol_gateway.protocols.a2a import (
    A2AClient,
    AgentCard,
    Task,
    TextPart,
    extract_data_artifact,
)


class OrderPlanningError(RuntimeError):
    """Raised when a specialist agent cannot complete a delegated task."""


class OrderOrchestrator:
    def __init__(
        self,
        a2a_client: A2AClient | None = None,
        *,
        inventory_agent_url: str = settings.inventory_agent_url,
        shipping_agent_url: str = settings.shipping_agent_url,
    ) -> None:
        self.a2a = a2a_client or A2AClient(settings.request_timeout_seconds)
        self.inventory_agent_url = inventory_agent_url
        self.shipping_agent_url = shipping_agent_url

    async def discover_agents(self) -> list[AgentCard]:
        inventory_card, shipping_card = await asyncio.gather(
            self.a2a.discover(self.inventory_agent_url),
            self.a2a.discover(self.shipping_agent_url),
        )
        return [inventory_card, shipping_card]

    async def plan_order(self, request: OrderPlanRequest) -> OrderPlanResponse:
        request_id = str(uuid4())
        inventory_card, shipping_card = await self.discover_agents()

        delegated_request = DelegatedOrderRequest(
            product_id=request.product_id,
            quantity=request.quantity,
            postal_code=request.postal_code,
        )
        payload = delegated_request.model_dump(by_alias=True)

        inventory_task, shipping_task = await asyncio.gather(
            self.a2a.send_data(inventory_card, payload, context_id=request_id),
            self.a2a.send_data(shipping_card, payload, context_id=request_id),
        )

        self._require_completed(inventory_card.name, inventory_task)
        self._require_completed(shipping_card.name, shipping_task)

        inventory = extract_data_artifact(inventory_task)
        shipping = extract_data_artifact(shipping_task)

        subtotal = round(float(inventory["subtotal"]), 2)
        shipping_cost = round(float(shipping["shippingCost"]), 2)
        order_total = round(subtotal + shipping_cost, 2)
        available = bool(inventory["available"])
        product_name = str(inventory["productName"])

        summary = self._build_summary(
            available=available,
            quantity=request.quantity,
            product_name=product_name,
            stock=int(inventory["availableStock"]),
            delivery_days=int(shipping["estimatedBusinessDays"]),
            order_total=order_total,
        )

        return OrderPlanResponse(
            request_id=request_id,
            product=ProductSummary(
                product_id=request.product_id,
                product_name=product_name,
                quantity=request.quantity,
            ),
            inventory=InventorySummary(
                available=available,
                available_stock=int(inventory["availableStock"]),
                unit_price=float(inventory["unitPrice"]),
                subtotal=subtotal,
            ),
            shipping=ShippingSummary(
                zone=str(shipping["zone"]),
                estimated_business_days=int(shipping["estimatedBusinessDays"]),
                shipping_cost=shipping_cost,
            ),
            totals=TotalsSummary(
                subtotal=subtotal,
                shipping=shipping_cost,
                order_total=order_total,
            ),
            delegations=[
                DelegationSummary(
                    agent=inventory_card.name,
                    task_id=inventory_task.id,
                    tools_used=list(inventory["toolsUsed"]),
                ),
                DelegationSummary(
                    agent=shipping_card.name,
                    task_id=shipping_task.id,
                    tools_used=list(shipping["toolsUsed"]),
                ),
            ],
            summary=summary,
        )

    @staticmethod
    def _require_completed(agent_name: str, task: Task) -> None:
        if task.status.state == "TASK_STATE_COMPLETED":
            return

        detail = "No failure detail was returned."
        if task.status.message:
            for part in task.status.message.parts:
                if isinstance(part, TextPart):
                    detail = part.text
                    break
        raise OrderPlanningError(f"{agent_name} failed: {detail}")

    @staticmethod
    def _build_summary(
        *,
        available: bool,
        quantity: int,
        product_name: str,
        stock: int,
        delivery_days: int,
        order_total: float,
    ) -> str:
        if not available:
            return (
                "The requested quantity is unavailable. "
                f"Current stock for {product_name}: {stock}."
            )
        return (
            f"{quantity} × {product_name} can be ordered for ${order_total:.2f}. "
            f"Estimated delivery: {delivery_days} business days."
        )

"""Business models exposed by the public gateway API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class ApiModel(BaseModel):
    """Base API model using camelCase JSON and strict validation."""

    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class OrderPlanRequest(ApiModel):
    product_id: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=100)
    postal_code: str

    @field_validator("product_id", "postal_code")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("postal_code")
    @classmethod
    def validate_postal_code(cls, value: str) -> str:
        if len(value) != 5 or not value.isdigit():
            raise ValueError("postalCode must contain exactly five digits")
        return value


class DelegatedOrderRequest(ApiModel):
    """Structured payload sent by the gateway to each specialist agent."""

    operation: str = "plan_order"
    product_id: str
    quantity: int = Field(ge=1, le=100)
    postal_code: str


class ProductSummary(ApiModel):
    product_id: str
    product_name: str
    quantity: int


class InventorySummary(ApiModel):
    available: bool
    available_stock: int
    unit_price: float
    subtotal: float


class ShippingSummary(ApiModel):
    zone: str
    estimated_business_days: int
    shipping_cost: float


class TotalsSummary(ApiModel):
    subtotal: float
    shipping: float
    order_total: float
    currency: str = "USD"


class DelegationSummary(ApiModel):
    agent: str
    task_id: str
    protocol: str = "A2A HTTP+JSON"
    tools_used: list[str]


class OrderPlanResponse(ApiModel):
    request_id: str
    product: ProductSummary
    inventory: InventorySummary
    shipping: ShippingSummary
    totals: TotalsSummary
    delegations: list[DelegationSummary]
    summary: str

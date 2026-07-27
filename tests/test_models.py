import pytest
from pydantic import ValidationError

from agent_protocol_gateway.models import OrderPlanRequest
from agent_protocol_gateway.protocols.a2a import AgentCard, AgentInterface, AgentSkill, Message


def test_public_api_models_use_camel_case() -> None:
    request = OrderPlanRequest(
        product_id="wireless-headphones",
        quantity=2,
        postal_code="07044",
    )

    assert request.model_dump(by_alias=True) == {
        "productId": "wireless-headphones",
        "quantity": 2,
        "postalCode": "07044",
    }


def test_postal_code_validation() -> None:
    with pytest.raises(ValidationError):
        OrderPlanRequest(productId="wireless-headphones", quantity=2, postalCode="ABC")


def test_agent_card_matches_discovery_shape() -> None:
    card = AgentCard(
        name="Inventory Agent",
        description="Checks inventory.",
        supported_interfaces=[AgentInterface(url="http://127.0.0.1:9001")],
        skills=[
            AgentSkill(
                id="inventory",
                name="Inventory",
                description="Checks inventory.",
                tags=["inventory"],
                examples=["Check stock"],
            )
        ],
    )
    payload = card.model_dump(by_alias=True)

    assert payload["supportedInterfaces"][0]["protocolBinding"] == "HTTP+JSON"
    assert payload["skills"][0]["inputModes"] == ["application/json"]


def test_message_requires_a_supported_role() -> None:
    with pytest.raises(ValidationError):
        Message(role="user", parts=[{"text": "hello"}])  # type: ignore[arg-type]

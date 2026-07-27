from typing import Any

import httpx
import pytest

from agent_protocol_gateway.protocols.a2a import (
    AgentCard,
    AgentInterface,
    AgentSkill,
    create_agent_app,
)


async def handler(payload: dict[str, Any]) -> dict[str, Any]:
    return {"received": payload["value"]}


@pytest.mark.asyncio
async def test_agent_discovery_and_send_message() -> None:
    card = AgentCard(
        name="Test Agent",
        description="Test agent.",
        supported_interfaces=[AgentInterface(url="http://test")],
        skills=[
            AgentSkill(
                id="test",
                name="Test",
                description="Test skill.",
                tags=["test"],
                examples=["Run test"],
            )
        ],
    )
    app = create_agent_app(card=card, handler=handler)
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        discovered = await client.get("/.well-known/agent-card.json")
        response = await client.post(
            "/message:send",
            headers={"Content-Type": "application/a2a+json"},
            json={
                "message": {
                    "messageId": "message-1",
                    "contextId": "context-1",
                    "role": "ROLE_USER",
                    "parts": [{"data": {"value": 42}}],
                }
            },
        )

    assert discovered.json()["name"] == "Test Agent"
    task = response.json()["task"]
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    assert task["artifacts"][0]["parts"][0]["data"] == {"received": 42}

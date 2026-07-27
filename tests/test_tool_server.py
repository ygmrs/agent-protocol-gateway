import httpx
import pytest

from agent_protocol_gateway.services.tool_server import app


@pytest.mark.asyncio
async def test_mcp_lifecycle_and_tool_call() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        initialized = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0"},
                },
            },
        )
        session_id = initialized.headers["Mcp-Session-Id"]
        headers = {"Mcp-Session-Id": session_id}

        notification = await client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            },
        )
        tools = await client.post(
            "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        called = await client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "get_price",
                    "arguments": {"productId": "wireless-headphones"},
                },
            },
        )

    assert notification.status_code == 202
    assert {tool["name"] for tool in tools.json()["result"]["tools"]} == {
        "check_inventory",
        "get_price",
        "estimate_shipping",
    }
    assert called.json()["result"]["structuredContent"]["unitPrice"] == 129.99

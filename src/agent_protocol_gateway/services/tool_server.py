"""MCP tool server for product, inventory, and shipping operations."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Header, Response, status
from fastapi.responses import JSONResponse

from agent_protocol_gateway.catalog import (
    CatalogError,
    check_inventory,
    estimate_shipping,
    get_price,
)
from agent_protocol_gateway.protocols.mcp import JsonRpcRequest, MCP_PROTOCOL_VERSION

app = FastAPI(
    title="Commerce Tools MCP Server",
    version="1.0.0",
    description="MCP tools used by the inventory and shipping agents.",
)

_ACTIVE_SESSIONS: set[str] = set()

TOOL_DEFINITIONS = [
    {
        "name": "check_inventory",
        "description": "Check whether a requested product quantity is available.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "productId": {"type": "string"},
                "quantity": {"type": "integer", "minimum": 1},
            },
            "required": ["productId", "quantity"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_price",
        "description": "Return the unit price for a product.",
        "inputSchema": {
            "type": "object",
            "properties": {"productId": {"type": "string"}},
            "required": ["productId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "estimate_shipping",
        "description": "Estimate shipping cost and delivery time for a U.S. postal code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "postalCode": {"type": "string", "pattern": "^[0-9]{5}$"},
                "quantity": {"type": "integer", "minimum": 1},
            },
            "required": ["postalCode", "quantity"],
            "additionalProperties": False,
        },
    },
]

ToolHandler = Callable[..., dict[str, Any]]
TOOL_HANDLERS: dict[str, ToolHandler] = {
    "check_inventory": check_inventory,
    "get_price": get_price,
    "estimate_shipping": estimate_shipping,
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "commerce-tools"}


@app.post("/mcp")
async def mcp_endpoint(
    request: JsonRpcRequest,
    mcp_session_id: str | None = Header(default=None, alias="Mcp-Session-Id"),
) -> Response:
    if request.method == "initialize":
        session_id = str(uuid4())
        _ACTIVE_SESSIONS.add(session_id)
        return _success(
            request.id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "commerce-tools", "version": "1.0.0"},
            },
            headers={"Mcp-Session-Id": session_id},
        )

    if not mcp_session_id or mcp_session_id not in _ACTIVE_SESSIONS:
        return _error(
            request.id,
            -32001,
            "Call initialize and provide a valid Mcp-Session-Id.",
            http_status=status.HTTP_400_BAD_REQUEST,
        )

    if request.method == "notifications/initialized":
        return Response(status_code=status.HTTP_202_ACCEPTED)

    if request.method == "tools/list":
        return _success(request.id, {"tools": TOOL_DEFINITIONS})

    if request.method == "tools/call":
        return _call_tool(request)

    return _error(request.id, -32601, f"Method not found: {request.method}")


def _call_tool(request: JsonRpcRequest) -> JSONResponse:
    name = request.params.get("name")
    arguments = request.params.get("arguments")

    if not isinstance(name, str) or name not in TOOL_HANDLERS:
        return _error(request.id, -32602, f"Unknown tool: {name}")
    if not isinstance(arguments, dict):
        return _error(request.id, -32602, "arguments must be an object")

    try:
        result = TOOL_HANDLERS[name](**_map_arguments(name, arguments))
    except (CatalogError, TypeError) as exc:
        return _success(
            request.id,
            {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            },
        )

    return _success(
        request.id,
        {
            "content": [{"type": "text", "text": "Tool completed successfully."}],
            "structuredContent": result,
            "isError": False,
        },
    )


def _map_arguments(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "check_inventory":
        return {
            "product_id": arguments.get("productId"),
            "quantity": arguments.get("quantity"),
        }
    if name == "get_price":
        return {"product_id": arguments.get("productId")}
    if name == "estimate_shipping":
        return {
            "postal_code": arguments.get("postalCode"),
            "quantity": arguments.get("quantity"),
        }
    return arguments


def _success(
    request_id: int | str | None,
    result: dict[str, Any],
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        content={"jsonrpc": "2.0", "id": request_id, "result": result},
        headers=headers,
    )


def _error(
    request_id: int | str | None,
    code: int,
    message: str,
    *,
    http_status: int = 200,
) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content={
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        },
    )

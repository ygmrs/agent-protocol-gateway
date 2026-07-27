"""Small MCP Streamable HTTP client for tool discovery and execution.

The client demonstrates the MCP lifecycle used by this project: initialize,
initialized notification, tools/list, and tools/call.
"""

from __future__ import annotations

from itertools import count
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

MCP_PROTOCOL_VERSION = "2025-11-25"


class MCPModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class JsonRpcRequest(MCPModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: int | str | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class MCPClientError(RuntimeError):
    """Raised when the MCP server or a tool call fails."""


class MCPClient:
    """MCP client with an explicit least-privilege tool allowlist."""

    def __init__(
        self,
        server_url: str,
        *,
        allowed_tools: set[str],
        timeout_seconds: float = 5.0,
    ) -> None:
        self.server_url = server_url
        self.allowed_tools = allowed_tools
        self.timeout_seconds = timeout_seconds
        self.session_id: str | None = None
        self.available_tools: set[str] = set()
        self._ids = count(1)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "MCPClient":
        self._client = httpx.AsyncClient(timeout=self.timeout_seconds)
        await self.initialize()
        self.available_tools = {tool["name"] for tool in await self.list_tools()}
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._client:
            await self._client.aclose()

    async def initialize(self) -> None:
        response = await self._post(
            method="initialize",
            params={
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "agent-protocol-gateway", "version": "1.0.0"},
            },
            include_session=False,
        )
        self.session_id = response.headers.get("Mcp-Session-Id")
        if not self.session_id:
            raise MCPClientError("MCP server did not return Mcp-Session-Id")
        await self._notify("notifications/initialized")

    async def list_tools(self) -> list[dict[str, Any]]:
        result = await self._call("tools/list")
        tools = result.get("tools")
        if not isinstance(tools, list):
            raise MCPClientError("MCP tools/list returned an invalid tool list")
        return [tool for tool in tools if isinstance(tool, dict)]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name not in self.allowed_tools:
            raise MCPClientError(f"Tool '{name}' is not allowed for this agent")
        if name not in self.available_tools:
            raise MCPClientError(f"Tool '{name}' was not advertised by the MCP server")

        result = await self._call("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            content = result.get("content", [])
            message = content[0].get("text", "MCP tool failed") if content else "MCP tool failed"
            raise MCPClientError(message)

        structured = result.get("structuredContent")
        if not isinstance(structured, dict):
            raise MCPClientError(f"Tool '{name}' did not return structuredContent")
        return structured

    async def _call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = await self._post(method=method, params=params or {})
        body = response.json()
        if body.get("error"):
            error = body["error"]
            raise MCPClientError(f"MCP error {error.get('code')}: {error.get('message')}")
        result = body.get("result")
        if not isinstance(result, dict):
            raise MCPClientError(f"MCP method '{method}' returned no result")
        return result

    async def _notify(self, method: str) -> None:
        await self._post(method=method, params={}, request_id=None)

    async def _post(
        self,
        *,
        method: str,
        params: dict[str, Any],
        request_id: int | str | None | object = ...,
        include_session: bool = True,
    ) -> httpx.Response:
        if not self._client:
            raise MCPClientError("MCP client is not open")

        actual_id = next(self._ids) if request_id is ... else request_id
        payload = JsonRpcRequest(id=actual_id, method=method, params=params)
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
        }
        if include_session and self.session_id:
            headers["Mcp-Session-Id"] = self.session_id

        try:
            response = await self._client.post(
                self.server_url,
                headers=headers,
                json=payload.model_dump(exclude_none=True),
            )
            response.raise_for_status()
            return response
        except httpx.HTTPError as exc:
            raise MCPClientError(f"MCP request '{method}' failed: {exc}") from exc

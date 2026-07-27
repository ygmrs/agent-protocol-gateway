"""Public API for Agent Protocol Gateway."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from agent_protocol_gateway.models import OrderPlanRequest, OrderPlanResponse
from agent_protocol_gateway.orchestrator import OrderOrchestrator, OrderPlanningError
from agent_protocol_gateway.protocols.a2a import A2AClientError, AgentCard

app = FastAPI(
    title="Agent Protocol Gateway",
    version="1.0.0",
    description=(
        "Delegates commerce tasks to independent A2A agents. "
        "The agents access business capabilities through MCP tools."
    ),
)
orchestrator = OrderOrchestrator()


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "project": "Agent Protocol Gateway",
        "scenario": "A2A task delegation with MCP-powered tool access",
        "docs": "/docs",
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-protocol-gateway"}


@app.get("/agents", response_model=list[AgentCard], response_model_by_alias=True)
async def agents() -> list[AgentCard]:
    try:
        return await orchestrator.discover_agents()
    except A2AClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post(
    "/orders/plan",
    response_model=OrderPlanResponse,
    response_model_by_alias=True,
)
async def plan_order(request: OrderPlanRequest) -> OrderPlanResponse:
    try:
        return await orchestrator.plan_order(request)
    except (A2AClientError, OrderPlanningError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

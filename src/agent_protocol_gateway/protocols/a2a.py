"""Small A2A HTTP+JSON contract used by the gateway and specialist agents.

The module keeps the wire format visible for learning purposes. It implements
only the discovery and synchronous Send Message behavior used by this project.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Literal
from uuid import uuid4

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field


def _to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class A2AModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class TextPart(A2AModel):
    text: str


class DataPart(A2AModel):
    data: dict[str, Any]


Part = TextPart | DataPart


class Message(A2AModel):
    message_id: str = Field(default_factory=lambda: str(uuid4()))
    role: Literal["ROLE_USER", "ROLE_AGENT"]
    parts: list[Part]
    context_id: str | None = None


class SendMessageRequest(A2AModel):
    message: Message


class TaskStatus(A2AModel):
    state: Literal["TASK_STATE_COMPLETED", "TASK_STATE_FAILED"]
    message: Message | None = None


class Artifact(A2AModel):
    artifact_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    parts: list[Part]


class Task(A2AModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    context_id: str
    status: TaskStatus
    artifacts: list[Artifact] = Field(default_factory=list)


class SendMessageResponse(A2AModel):
    task: Task


class AgentCapabilities(A2AModel):
    streaming: bool = False


class AgentSkill(A2AModel):
    id: str
    name: str
    description: str
    tags: list[str]
    examples: list[str]
    input_modes: list[str] = Field(default_factory=lambda: ["application/json"])
    output_modes: list[str] = Field(default_factory=lambda: ["application/json"])


class AgentInterface(A2AModel):
    url: str
    protocol_binding: Literal["HTTP+JSON"] = "HTTP+JSON"
    protocol_version: str = "1.0"


class AgentCard(A2AModel):
    name: str
    description: str
    version: str = "1.0.0"
    default_input_modes: list[str] = Field(default_factory=lambda: ["application/json"])
    default_output_modes: list[str] = Field(default_factory=lambda: ["application/json"])
    capabilities: AgentCapabilities = Field(default_factory=AgentCapabilities)
    supported_interfaces: list[AgentInterface]
    skills: list[AgentSkill]


class A2AClientError(RuntimeError):
    """Raised when agent discovery or task delegation fails."""


class A2AClient:
    """Client for the A2A discovery and Send Message flow used by this project."""

    def __init__(self, timeout_seconds: float = 5.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def discover(self, agent_base_url: str) -> AgentCard:
        card_url = f"{agent_base_url.rstrip('/')}/.well-known/agent-card.json"
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(card_url)
                response.raise_for_status()
            return AgentCard.model_validate(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            raise A2AClientError(f"Agent discovery failed at {card_url}: {exc}") from exc

    async def send_data(
        self,
        card: AgentCard,
        payload: dict[str, Any],
        *,
        context_id: str,
    ) -> Task:
        if not card.supported_interfaces:
            raise A2AClientError(f"{card.name} has no supported interface")

        endpoint = f"{card.supported_interfaces[0].url.rstrip('/')}/message:send"
        request = SendMessageRequest(
            message=Message(
                role="ROLE_USER",
                context_id=context_id,
                parts=[DataPart(data=payload)],
            )
        )
        headers = {
            "A2A-Version": "1.0",
            "Content-Type": "application/a2a+json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    endpoint,
                    headers=headers,
                    json=request.model_dump(by_alias=True, exclude_none=True),
                )
                response.raise_for_status()
            return SendMessageResponse.model_validate(response.json()).task
        except httpx.HTTPStatusError as exc:
            raise A2AClientError(
                f"{card.name} rejected the delegated task: {exc.response.text}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise A2AClientError(f"A2A call to {card.name} failed: {exc}") from exc


AgentHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


def create_agent_app(*, card: AgentCard, handler: AgentHandler) -> FastAPI:
    """Create a small A2A specialist agent with discovery and Send Message routes."""

    app = FastAPI(title=card.name, version=card.version, description=card.description)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": card.name}

    @app.get(
        "/.well-known/agent-card.json",
        response_model=AgentCard,
        response_model_by_alias=True,
    )
    async def agent_card() -> AgentCard:
        return card

    @app.post(
        "/message:send",
        response_model=SendMessageResponse,
        response_model_by_alias=True,
    )
    async def send_message(request: SendMessageRequest) -> SendMessageResponse:
        context_id = request.message.context_id or request.message.message_id

        try:
            payload = _extract_data_part(request.message)
            result = await handler(payload)
        except Exception as exc:  # The task contract carries agent-level failures.
            failure = Message(
                role="ROLE_AGENT",
                context_id=context_id,
                parts=[TextPart(text=str(exc))],
            )
            return SendMessageResponse(
                task=Task(
                    context_id=context_id,
                    status=TaskStatus(state="TASK_STATE_FAILED", message=failure),
                )
            )

        completed = Message(
            role="ROLE_AGENT",
            context_id=context_id,
            parts=[TextPart(text="Task completed")],
        )
        return SendMessageResponse(
            task=Task(
                context_id=context_id,
                status=TaskStatus(state="TASK_STATE_COMPLETED", message=completed),
                artifacts=[
                    Artifact(
                        name="structured-result",
                        parts=[DataPart(data=result)],
                    )
                ],
            )
        )

    return app


def _extract_data_part(message: Message) -> dict[str, Any]:
    for part in message.parts:
        if isinstance(part, DataPart):
            return part.data
    raise ValueError("A structured data part is required")


def extract_data_artifact(task: Task) -> dict[str, Any]:
    for artifact in task.artifacts:
        for part in artifact.parts:
            if isinstance(part, DataPart):
                return part.data
    raise A2AClientError(f"Task {task.id} did not return a structured artifact")

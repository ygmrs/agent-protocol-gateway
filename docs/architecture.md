# Architecture

## Objective

Agent Protocol Gateway demonstrates one architectural boundary clearly:

- **A2A** is used when the gateway discovers specialist agents and delegates tasks.
- **MCP** is used when those agents discover and invoke external tools.

The gateway does not access inventory or shipping data directly. It coordinates specialists and aggregates their structured results.

## Request sequence

```mermaid
sequenceDiagram
    participant Client
    participant Gateway
    participant Inventory as Inventory Agent
    participant Shipping as Shipping Agent
    participant MCP as Commerce Tools MCP Server

    Client->>Gateway: POST /orders/plan

    par Agent discovery
        Gateway->>Inventory: GET /.well-known/agent-card.json
        Inventory-->>Gateway: Inventory Agent Card
    and
        Gateway->>Shipping: GET /.well-known/agent-card.json
        Shipping-->>Gateway: Shipping Agent Card
    end

    par A2A task delegation
        Gateway->>Inventory: POST /message:send
        Inventory->>MCP: initialize + tools/list
        Inventory->>MCP: tools/call check_inventory
        Inventory->>MCP: tools/call get_price
        MCP-->>Inventory: Structured tool results
        Inventory-->>Gateway: Completed task + artifact
    and
        Gateway->>Shipping: POST /message:send
        Shipping->>MCP: initialize + tools/list
        Shipping->>MCP: tools/call estimate_shipping
        MCP-->>Shipping: Structured tool result
        Shipping-->>Gateway: Completed task + artifact
    end

    Gateway-->>Client: Combined order plan
```

## Service responsibilities

### Gateway

- validates the public request;
- discovers agent capabilities;
- delegates both tasks concurrently;
- verifies terminal task state;
- extracts structured artifacts; and
- produces the combined response.

### Inventory Agent

- accepts a structured order task over A2A;
- permits only `check_inventory` and `get_price`;
- invokes both MCP tools concurrently; and
- returns stock, price, and subtotal as an artifact.

### Shipping Agent

- accepts the same structured order context over A2A;
- permits only `estimate_shipping`; and
- returns delivery zone, days, and cost as an artifact.

### MCP Tool Server

- establishes a simple session after `initialize`;
- advertises tools through `tools/list`;
- invokes deterministic business functions through `tools/call`; and
- returns machine-readable `structuredContent`.

## Error boundaries

- Invalid public input returns HTTP `422` from FastAPI/Pydantic.
- Agent discovery or transport failures return HTTP `502` from the gateway.
- Agent business failures are represented as `TASK_STATE_FAILED`.
- Unknown or unauthorized MCP tools are rejected before execution.
- Tool-level business errors use MCP `isError: true` results.


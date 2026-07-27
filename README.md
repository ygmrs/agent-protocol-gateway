# Agent Protocol Gateway

Agent Protocol Gateway is a simple, end-to-end implementation showing how a gateway coordinates multiple independent AI agents in a real-world business workflow. The gateway discovers the appropriate agents, delegates tasks to them, and allows each agent to access the business tools and data it needs.

The project uses a practical order-planning scenario that keeps the setup simple while allowing reviewers to focus on agent communication, asynchronous task coordination, data validation, failure handling, and end-to-end system verification.

## What happens

A client asks whether a product can be ordered and delivered:

```json
{
  "productId": "wireless-headphones",
  "quantity": 2,
  "postalCode": "07044"
}
```

The gateway then:

1. Discovers the Inventory and Shipping agents from their Agent Cards;
2. Delegates both tasks concurrently through `POST /message:send`;
3. Receives structured A2A task artifacts;
4. Lets each specialist agent call only its permitted MCP tools; and
5. Combines inventory, pricing, and shipping results into one order plan.

## Overview

### High-Level Architecture

![High-Level Architecture](docs/high-level-architecture.png)

### End-to-End Request Flow

![End-to-End Request Flow](docs/request-flow.png)

| Service | Port | Responsibility |
|---|---:|---|
| Agent Protocol Gateway | `8000` | Public API, discovery, concurrent delegation, aggregation |
| Inventory Agent | `9001` | Stock and pricing specialist |
| Shipping Agent | `9002` | Shipping cost and delivery specialist |
| Commerce Tools MCP Server | `9100` | Inventory, pricing, and shipping tools |

## Quick Start

### 1. Install uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart Terminal if `uv` is not immediately available.

### 2. Install the project

```bash
git clone https://github.com/ygmrs/agent-protocol-gateway.git
cd agent-protocol-gateway
uv sync
```

`uv sync` creates `.venv`, resolves the project from `pyproject.toml`, and installs the development tools.

### 3. Start all services

```bash
uv run apg run
```

Open the gateway documentation:

```text
http://127.0.0.1:8000/docs
```

### 4. Run the demo

In a second Terminal window:

```bash
uv run apg demo
```

Try another product:

```bash
uv run apg demo --product-id mechanical-keyboard --quantity 2 --postal-code 94105
```

## Example response

```json
{
  "requestId": "generated-request-id",
  "product": {
    "productId": "wireless-headphones",
    "productName": "Wireless Headphones",
    "quantity": 2
  },
  "inventory": {
    "available": true,
    "availableStock": 12,
    "unitPrice": 129.99,
    "subtotal": 259.98
  },
  "shipping": {
    "zone": "East",
    "estimatedBusinessDays": 2,
    "shippingCost": 9.45
  },
  "totals": {
    "subtotal": 259.98,
    "shipping": 9.45,
    "orderTotal": 269.43,
    "currency": "USD"
  },
  "delegations": [
    {
      "agent": "Inventory Agent",
      "taskId": "generated-task-id",
      "protocol": "A2A HTTP+JSON",
      "toolsUsed": ["check_inventory", "get_price"]
    },
    {
      "agent": "Shipping Agent",
      "taskId": "generated-task-id",
      "protocol": "A2A HTTP+JSON",
      "toolsUsed": ["estimate_shipping"]
    }
  ],
  "summary": "2 × Wireless Headphones can be ordered for $269.43. Estimated delivery: 2 business days."
}
```

## Inspect the protocols

Discover the Inventory Agent:

```bash
curl http://127.0.0.1:9001/.well-known/agent-card.json | python3 -m json.tool
```

Discover both agents through the gateway:

```bash
curl http://127.0.0.1:8000/agents | python3 -m json.tool
```

Send a request directly to the gateway:

```bash
curl -X POST http://127.0.0.1:8000/orders/plan \
  -H 'Content-Type: application/json' \
  -d '{
    "productId": "wireless-headphones",
    "quantity": 2,
    "postalCode": "07044"
  }' | python3 -m json.tool
```

## Engineering decisions

- **Visible protocol boundaries:** A2A contracts and MCP contracts are implemented in separate modules.
- **Independent services:** the gateway, two agents, and tool server run as separate processes.
- **Concurrent delegation:** inventory and shipping tasks use `asyncio.gather`.
- **Structured artifacts:** agents return validated data rather than free-form text.
- **Least-privilege tools:** each agent has an explicit MCP tool allowlist.
- **Deterministic demo:** no API key or model response is required to verify the architecture.
- **Strict API models:** Pydantic rejects malformed input and unexpected fields.
- **Focused tests:** protocol shapes, MCP lifecycle, business rules, and orchestration are covered.

## Project structure

```text
agent-protocol-gateway/
├── .github/workflows/ci.yml
├── docs/architecture.md
├── src/agent_protocol_gateway/
│   ├── protocols/
│   │   ├── a2a.py
│   │   └── mcp.py
│   ├── services/
│   │   ├── gateway.py
│   │   ├── inventory_agent.py
│   │   ├── shipping_agent.py
│   │   └── tool_server.py
│   ├── catalog.py
│   ├── cli.py
│   ├── config.py
│   ├── models.py
│   └── orchestrator.py
├── tests/
├── LICENSE
├── pyproject.toml
└── README.md
```

## Quality checks

```bash
uv run ruff check .
uv run pytest
```

## Protocol scope

This repository implements the specific protocol subset needed for a small, readable portfolio project:

- A2A Agent Card discovery;
- A2A HTTP+JSON synchronous Send Message;
- structured task status and artifacts;
- MCP initialization and session propagation;
- MCP initialized notification;
- MCP `tools/list` and `tools/call`.

It is a reference implementation, not a complete A2A or MCP conformance suite. A production system should use the official SDKs and add authentication, persistent task storage, retries, observability, streaming, deployment configuration, and protocol conformance tests.

See [docs/architecture.md](docs/architecture.md) for the request sequence and extension path.

## License

See [LICENSE](LICENSE)

[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

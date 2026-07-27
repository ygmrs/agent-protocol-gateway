"""Command-line interface for running and demonstrating the local system."""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
from dataclasses import dataclass

import httpx

from agent_protocol_gateway.config import settings


@dataclass(frozen=True, slots=True)
class Service:
    name: str
    app: str
    port: int

    @property
    def health_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/health"


SERVICES = [
    Service("Commerce Tools MCP Server", "agent_protocol_gateway.services.tool_server:app", 9100),
    Service("Inventory Agent", "agent_protocol_gateway.services.inventory_agent:app", 9001),
    Service("Shipping Agent", "agent_protocol_gateway.services.shipping_agent:app", 9002),
    Service("Agent Protocol Gateway", "agent_protocol_gateway.services.gateway:app", 8000),
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apg",
        description="Run and demonstrate Agent Protocol Gateway.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("run", help="Start the gateway, two agents, and MCP tool server.")

    demo = subparsers.add_parser("demo", help="Send a sample order-planning request.")
    demo.add_argument("--product-id", default="wireless-headphones")
    demo.add_argument("--quantity", type=int, default=2)
    demo.add_argument("--postal-code", default="07044")

    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "run":
        run_services()
    elif args.command == "demo":
        run_demo(args.product_id, args.quantity, args.postal_code)


def run_services() -> None:
    occupied = [str(service.port) for service in SERVICES if _port_is_open(service.port)]
    if occupied:
        ports = ", ".join(occupied)
        raise SystemExit(f"Cannot start: local port(s) already in use: {ports}")

    processes: list[subprocess.Popen[bytes]] = []
    try:
        for service in SERVICES:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    service.app,
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(service.port),
                    "--log-level",
                    "warning",
                ]
            )
            processes.append(process)

        for service in SERVICES:
            _wait_until_healthy(service)

        print("\nAgent Protocol Gateway is running.")
        print("Gateway API:  http://127.0.0.1:8000")
        print("Swagger UI:   http://127.0.0.1:8000/docs")
        print("Agent cards:  http://127.0.0.1:8000/agents")
        print("Demo command: uv run apg demo")
        print("Stop:         Ctrl+C\n")

        while True:
            for service, process in zip(SERVICES, processes, strict=True):
                if process.poll() is not None:
                    raise RuntimeError(f"{service.name} stopped unexpectedly")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping services...")
    finally:
        _stop_processes(processes)


def run_demo(product_id: str, quantity: int, postal_code: str) -> None:
    try:
        response = httpx.post(
            f"{settings.gateway_url}/orders/plan",
            json={
                "productId": product_id,
                "quantity": quantity,
                "postalCode": postal_code,
            },
            timeout=10,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise SystemExit(f"Demo failed. Start the services with 'uv run apg run'.\n{exc}") from exc

    print(json.dumps(response.json(), indent=2))


def _wait_until_healthy(service: Service, timeout_seconds: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            response = httpx.get(service.health_url, timeout=0.5)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"{service.name} did not become healthy")


def _port_is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        connection.settimeout(0.1)
        return connection.connect_ex(("127.0.0.1", port)) == 0
    return None


def _stop_processes(processes: list[subprocess.Popen[bytes]]) -> None:
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

"""Deterministic commerce data exposed through MCP tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class CatalogError(ValueError):
    """Raised when an MCP tool receives an invalid business request."""


@dataclass(frozen=True, slots=True)
class Product:
    product_id: str
    name: str
    stock: int
    unit_price: float


PRODUCTS: dict[str, Product] = {
    "wireless-headphones": Product(
        product_id="wireless-headphones",
        name="Wireless Headphones",
        stock=12,
        unit_price=129.99,
    ),
    "mechanical-keyboard": Product(
        product_id="mechanical-keyboard",
        name="Mechanical Keyboard",
        stock=4,
        unit_price=89.50,
    ),
    "usb-c-dock": Product(
        product_id="usb-c-dock",
        name="USB-C Dock",
        stock=0,
        unit_price=149.00,
    ),
}


def _get_product(product_id: str) -> Product:
    try:
        return PRODUCTS[product_id]
    except KeyError as exc:
        raise CatalogError(f"Unknown productId: {product_id}") from exc


def check_inventory(product_id: str, quantity: int) -> dict[str, Any]:
    if quantity < 1:
        raise CatalogError("quantity must be at least 1")

    product = _get_product(product_id)
    return {
        "productId": product.product_id,
        "productName": product.name,
        "requestedQuantity": quantity,
        "availableStock": product.stock,
        "available": product.stock >= quantity,
    }


def get_price(product_id: str) -> dict[str, Any]:
    product = _get_product(product_id)
    return {
        "productId": product.product_id,
        "unitPrice": product.unit_price,
        "currency": "USD",
    }


def estimate_shipping(postal_code: str, quantity: int) -> dict[str, Any]:
    if len(postal_code) != 5 or not postal_code.isdigit():
        raise CatalogError("postalCode must contain exactly five digits")
    if quantity < 1:
        raise CatalogError("quantity must be at least 1")

    first_digit = int(postal_code[0])
    if first_digit <= 2:
        zone, days, base_cost = "East", 2, 7.95
    elif first_digit <= 6:
        zone, days, base_cost = "Central", 4, 10.95
    else:
        zone, days, base_cost = "West", 5, 13.95

    return {
        "postalCode": postal_code,
        "zone": zone,
        "estimatedBusinessDays": days,
        "shippingCost": round(base_cost + (0.75 * quantity), 2),
        "currency": "USD",
    }

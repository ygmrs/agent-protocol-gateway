from agent_protocol_gateway.catalog import check_inventory, estimate_shipping, get_price


def test_catalog_tools_return_deterministic_results() -> None:
    inventory = check_inventory("wireless-headphones", 2)
    price = get_price("wireless-headphones")
    shipping = estimate_shipping("07044", 2)

    assert inventory["available"] is True
    assert inventory["availableStock"] == 12
    assert price["unitPrice"] == 129.99
    assert shipping == {
        "postalCode": "07044",
        "zone": "East",
        "estimatedBusinessDays": 2,
        "shippingCost": 9.45,
        "currency": "USD",
    }


def test_out_of_stock_product_is_reported() -> None:
    result = check_inventory("usb-c-dock", 1)
    assert result["available"] is False
    assert result["availableStock"] == 0

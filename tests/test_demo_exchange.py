from decimal import Decimal

from exchange import DemoExchange


def test_demo_entry_order_is_filled_without_external_api():
    exchange = DemoExchange()

    order_id = exchange.place_order(
        symbol="BTCUSDT",
        side="buy",
        order_type="limit",
        price=Decimal("95000"),
        qty=Decimal("0.001"),
    )

    assert order_id is not None
    assert exchange.get_order_status("BTCUSDT", order_id) == "closed"
    assert exchange.get_filled_avg_price("BTCUSDT", order_id) == (
        Decimal("95000"),
        Decimal("0.001"),
    )


def test_demo_reduce_only_order_remains_open():
    exchange = DemoExchange()

    order_id = exchange.place_order(
        symbol="BTCUSDT",
        side="sell",
        order_type="limit",
        price=Decimal("98000"),
        qty=Decimal("0.001"),
        reduce_only=True,
    )

    assert order_id is not None
    assert exchange.get_order_status("BTCUSDT", order_id) == "open"


def test_demo_stop_order_remains_open():
    exchange = DemoExchange()

    order_id = exchange.place_stop_order(
        symbol="BTCUSDT",
        side="sell",
        trigger_price=Decimal("93000"),
        qty=Decimal("0.001"),
    )

    assert order_id is not None
    assert exchange.get_order_status("BTCUSDT", order_id) == "open"

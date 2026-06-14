import pytest

from exchange import PhemexExchange, create_exchange


class FakePhemexClient:
    def __init__(self):
        self.calls = []

    def create_order(self, **kwargs):
        self.calls.append(kwargs)
        return {"id": "stop-1"}


def test_phemex_adapter_uses_swap_testnet():
    exchange = PhemexExchange("key", "secret", testnet=True)

    assert exchange._exchange.id == "phemex"
    assert exchange._exchange.options["defaultType"] == "swap"
    assert "testnet-api.phemex.com" in exchange._exchange.urls["api"]["private"]


@pytest.mark.parametrize(
    ("side", "expected_direction"),
    [("sell", "descending"), ("buy", "ascending")],
)
def test_phemex_stop_order_sets_trigger_direction(side, expected_direction):
    exchange = PhemexExchange("key", "secret", testnet=True)
    client = FakePhemexClient()
    exchange._exchange = client

    order_id = exchange.place_stop_order(
        symbol="BTCUSDT",
        side=side,
        trigger_price=93000,
        qty=0.001,
    )

    assert order_id == "stop-1"
    assert client.calls[0]["params"]["triggerDirection"] == expected_direction
    assert client.calls[0]["params"]["reduceOnly"] is True


def test_live_adapter_requires_credentials():
    with pytest.raises(ValueError, match="PHEMEX_API_KEY"):
        create_exchange("", "", demo_mode=False)

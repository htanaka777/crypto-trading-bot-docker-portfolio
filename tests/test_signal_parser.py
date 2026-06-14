from signal_parser import is_valid_signal, parse_signal


def test_parse_valid_signal():
    parsed = parse_signal(
        "coin: BTCUSDT\n"
        "side: buy\n"
        "ep: 95000 ~ 96000\n"
        "tp1: 98000\n"
        "tp2: 100000\n"
        "tp3: 103000\n"
        "sl: 93000"
    )

    assert parsed.coin == "BTCUSDT"
    assert parsed.side == "buy"
    assert is_valid_signal(parsed)

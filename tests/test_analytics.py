from decimal import Decimal

from market_mcp.analytics import buy_sell_split, summarize_candles, vwap
from market_mcp.models import Candle, Trade

D = Decimal


def t(price, size, side="buy"):
    return Trade(D(price), D(size), side, "2026-10-30T00:00:00Z")


def test_vwap_weights_by_size():
    assert vwap([t("100", "1"), t("102", "3")]) == D("101.5")


def test_vwap_none_when_no_volume():
    assert vwap([]) is None
    assert vwap([t("100", "0")]) is None


def test_buy_sell_split():
    split = buy_sell_split([t("1", "2", "buy"), t("1", "5", "sell"), t("1", "1", "buy")])
    assert split == {"buy": D("3"), "sell": D("5")}


def test_summarize_candles():
    candles = [
        Candle(0, D("100"), D("110"), D("95"), D("105"), D("10")),
        Candle(60, D("105"), D("120"), D("100"), D("110"), D("5")),
    ]
    s = summarize_candles(candles)
    assert s["open"] == D("100") and s["close"] == D("110")
    assert s["high"] == D("120") and s["low"] == D("95")
    assert s["volume"] == D("15")
    assert s["change"] == D("10") and s["change_pct"] == D("10.00")


def test_summarize_empty():
    assert summarize_candles([]) is None

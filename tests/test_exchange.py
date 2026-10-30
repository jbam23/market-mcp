import httpx
import pytest

from market_mcp.exchange import CoinbaseClient, ExchangeError, UnknownSymbol


def fake_client(handler):
    transport = httpx.MockTransport(handler)
    return CoinbaseClient(httpx.AsyncClient(transport=transport, base_url="https://test"))


async def test_parses_order_book():
    def handler(request):
        assert request.url.path == "/products/BTC-USD/book"
        return httpx.Response(200, json={
            "bids": [["100.00", "1.5", 3], ["99.50", "2", 1]],
            "asks": [["100.50", "0.7", 2]],
        })

    book = await fake_client(handler).get_order_book("btc-usd")
    assert book.symbol == "BTC-USD"
    assert str(book.best_bid) == "100.00"
    assert str(book.spread) == "0.50"


async def test_unknown_symbol_raises():
    client = fake_client(lambda request: httpx.Response(404, json={"message": "NotFound"}))
    with pytest.raises(UnknownSymbol):
        await client.get_order_book("FAKE-USD")


async def test_bad_payload_raises_exchange_error():
    client = fake_client(lambda request: httpx.Response(200, json={"oops": True}))
    with pytest.raises(ExchangeError):
        await client.get_order_book("BTC-USD")


async def test_parses_trades():
    def handler(request):
        assert request.url.path == "/products/ETH-USD/trades"
        return httpx.Response(200, json=[
            {"time": "2026-10-30T00:00:01Z", "trade_id": 2, "price": "3000.10", "size": "0.5", "side": "buy"},
            {"time": "2026-10-30T00:00:00Z", "trade_id": 1, "price": "3000.00", "size": "1", "side": "sell"},
        ])

    trades = await fake_client(handler).get_trades("eth-usd", limit=2)
    assert [str(x.price) for x in trades] == ["3000.10", "3000.00"]
    assert trades[0].side == "buy"


async def test_candles_sorted_oldest_first_and_limited():
    def handler(request):
        assert request.url.params["granularity"] == "3600"
        # Coinbase format: [time, low, high, open, close, volume], newest first
        return httpx.Response(200, json=[
            [7200, 99, 105, 101, 104, 3.5],
            [3600, 98, 103, 100, 101, 2.0],
            [0, 97, 102, 99, 100, 1.0],
        ])

    candles = await fake_client(handler).get_candles("BTC-USD", interval="1h", limit=2)
    assert [c.start for c in candles] == [3600, 7200]
    assert str(candles[-1].close) == "104"


async def test_bad_interval_rejected():
    client = fake_client(lambda request: httpx.Response(200, json=[]))
    with pytest.raises(ValueError):
        await client.get_candles("BTC-USD", interval="2h")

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

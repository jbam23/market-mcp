from decimal import Decimal

from market_mcp import server
from market_mcp.exchange import UnknownSymbol
from market_mcp.models import Level, OrderBook


class FakeClient:
    async def get_order_book(self, symbol):
        if symbol == "FAKE-USD":
            raise UnknownSymbol(symbol)
        return OrderBook(symbol, (Level(Decimal("100"), Decimal("1")),),
                         (Level(Decimal("101"), Decimal("2")),))


async def test_tool_returns_summary(monkeypatch):
    monkeypatch.setattr(server, "client", FakeClient())
    result = await server.get_order_book("BTC-USD")
    assert result["spread"] == "1"


async def test_tool_reports_unknown_symbol(monkeypatch):
    monkeypatch.setattr(server, "client", FakeClient())
    result = await server.get_order_book("FAKE-USD")
    assert "unknown symbol" in result["error"]


async def test_tool_validates_depth():
    result = await server.get_order_book("BTC-USD", depth=0)
    assert "depth" in result["error"]


async def test_tool_is_registered():
    tools = await server.mcp.list_tools()
    assert "get_order_book" in [t.name for t in tools]


class FakeMarket:
    async def get_trades(self, symbol, limit=100):
        from market_mcp.models import Trade
        return [Trade(Decimal("102"), Decimal("3"), "buy", "t2"),
                Trade(Decimal("100"), Decimal("1"), "sell", "t1")]

    async def get_candles(self, symbol, interval="1h", limit=24):
        from market_mcp.models import Candle
        return [Candle(0, Decimal("100"), Decimal("110"), Decimal("95"), Decimal("105"), Decimal("10"))]


async def test_vwap_tool(monkeypatch):
    monkeypatch.setattr(server, "client", FakeMarket())
    r = await server.get_vwap("btc-usd")
    assert r["vwap"] == "101.50"
    assert r["last_price"] == "102"
    assert r["taker_buy_volume"] == "3" and r["taker_sell_volume"] == "1"


async def test_ohlc_tool(monkeypatch):
    monkeypatch.setattr(server, "client", FakeMarket())
    r = await server.get_ohlc("BTC-USD", interval="1h", limit=1)
    assert r["summary"]["change_pct"] == "5.00"
    assert len(r["candles"]) == 1


async def test_ohlc_rejects_bad_interval():
    r = await server.get_ohlc("BTC-USD", interval="2h")
    assert "interval" in r["error"]


async def test_all_tools_registered():
    names = {t.name for t in await server.mcp.list_tools()}
    assert {"get_order_book", "get_vwap", "get_ohlc"} <= names

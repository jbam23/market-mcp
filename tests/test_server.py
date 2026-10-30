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

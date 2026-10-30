"""The MCP server. Each @mcp.tool() function becomes a tool an AI assistant can call."""

from __future__ import annotations

from decimal import Decimal

from mcp.server.mcpserver import MCPServer

from .analytics import buy_sell_split, summarize_candles, vwap
from .exchange import GRANULARITIES, CoinbaseClient, ExchangeError, UnknownSymbol

mcp = MCPServer(
    name="market-mcp",
    instructions="Live crypto market data from Coinbase. Symbols look like BTC-USD or ETH-USD.",
)

client = CoinbaseClient()


@mcp.tool()
async def get_order_book(symbol: str, depth: int = 5) -> dict:
    """Get the live order book for a trading pair, like BTC-USD.

    Returns the best bid, best ask, spread, mid price, and the top `depth`
    price levels on each side.
    """
    if not 1 <= depth <= 50:
        return {"error": "depth must be between 1 and 50"}
    try:
        book = await client.get_order_book(symbol)
    except UnknownSymbol as e:
        return {"error": str(e)}
    except ExchangeError as e:
        return {"error": f"exchange problem: {e}"}
    return book.to_dict(depth=depth)


@mcp.tool()
async def get_vwap(symbol: str, trades: int = 100) -> dict:
    """Volume-weighted average price over the most recent trades for a pair, like BTC-USD.

    Also returns the last trade price and how much volume hit the bid vs the ask.
    """
    if not 1 <= trades <= 1000:
        return {"error": "trades must be between 1 and 1000"}
    try:
        recent = await client.get_trades(symbol, limit=trades)
    except UnknownSymbol as e:
        return {"error": str(e)}
    except ExchangeError as e:
        return {"error": f"exchange problem: {e}"}

    v = vwap(recent)
    split = buy_sell_split(recent)
    return {
        "symbol": symbol.upper(),
        "trades_used": len(recent),
        "vwap": None if v is None else str(v.quantize(Decimal("0.01"))),
        "last_price": str(recent[0].price) if recent else None,
        "taker_buy_volume": str(split["buy"]),
        "taker_sell_volume": str(split["sell"]),
    }


@mcp.tool()
async def get_ohlc(symbol: str, interval: str = "1h", limit: int = 24) -> dict:
    """OHLC candles for a pair, like BTC-USD.

    interval is one of 1m, 5m, 15m, 1h, 6h, 1d. Returns the candles (oldest first)
    plus a summary of the whole window: open, close, high, low, volume and % change.
    """
    if interval not in GRANULARITIES:
        return {"error": f"interval must be one of {', '.join(GRANULARITIES)}"}
    if not 1 <= limit <= 300:
        return {"error": "limit must be between 1 and 300"}
    try:
        candles = await client.get_candles(symbol, interval=interval, limit=limit)
    except UnknownSymbol as e:
        return {"error": str(e)}
    except ExchangeError as e:
        return {"error": f"exchange problem: {e}"}

    summary = summarize_candles(candles)
    return {
        "symbol": symbol.upper(),
        "interval": interval,
        "summary": None if summary is None else {k: str(v) for k, v in summary.items()},
        "candles": [
            {"start": c.start, "open": str(c.open), "high": str(c.high),
             "low": str(c.low), "close": str(c.close), "volume": str(c.volume)}
            for c in candles
        ],
    }


def main() -> None:
    mcp.run()  # stdio transport: Claude Desktop starts this process and talks over stdin/stdout


if __name__ == "__main__":
    main()

"""The MCP server. Each @mcp.tool() function becomes a tool an AI assistant can call."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .exchange import CoinbaseClient, ExchangeError, UnknownSymbol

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


def main() -> None:
    mcp.run()  # stdio transport: Claude Desktop starts this process and talks over stdin/stdout


if __name__ == "__main__":
    main()

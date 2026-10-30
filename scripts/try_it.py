"""Call the tools directly against the real Coinbase API, no AI needed.

Run from the project root:  python scripts/try_it.py BTC-USD
"""

import asyncio
import json
import sys

from market_mcp.server import get_ohlc, get_order_book, get_vwap


async def main() -> None:
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTC-USD"

    print("== order book ==")
    print(json.dumps(await get_order_book(symbol, depth=3), indent=2))

    print("\n== vwap (last 200 trades) ==")
    print(json.dumps(await get_vwap(symbol, trades=200), indent=2))

    print("\n== ohlc (last 6 hourly candles, summary only) ==")
    ohlc = await get_ohlc(symbol, interval="1h", limit=6)
    print(json.dumps(ohlc.get("summary", ohlc), indent=2))


if __name__ == "__main__":
    asyncio.run(main())

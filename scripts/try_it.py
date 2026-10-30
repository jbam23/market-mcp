"""Call the tool directly against the real Coinbase API, no AI needed.

Run from the project root:  python scripts/try_it.py BTC-USD
"""

import asyncio
import json
import sys

from market_mcp.server import get_order_book


async def main() -> None:
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTC-USD"
    result = await get_order_book(symbol, depth=3)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())

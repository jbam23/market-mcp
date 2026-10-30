# market-mcp

An MCP (Model Context Protocol) server that gives AI assistants like Claude live crypto market data tools.

## Tools

| Tool | What it does |
|---|---|
| `get_order_book(symbol, depth=5)` | Live order book from Coinbase: best bid/ask, spread, mid, and top levels |

More coming: VWAP, OHLC candles, and document search (RAG).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest -q
```

## Try it against the real exchange

```bash
python scripts/try_it.py BTC-USD
```

## Design notes

- Prices are `Decimal`, never `float`, so no rounding errors on money.
- The exchange client takes an injectable `httpx.AsyncClient`, so tests use a fake transport and never hit the network.
- Errors are typed (`ExchangeError`, `UnknownSymbol`) and turned into clear messages for the AI instead of crashing the tool.

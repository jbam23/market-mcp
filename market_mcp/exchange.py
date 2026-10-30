"""Client for Coinbase's public market data API (no account or API key needed)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

import httpx

from .models import Level, OrderBook

BASE_URL = "https://api.exchange.coinbase.com"


class ExchangeError(Exception):
    """Base class for anything that goes wrong talking to the exchange."""


class UnknownSymbol(ExchangeError):
    def __init__(self, symbol: str):
        super().__init__(f"unknown symbol: {symbol}")
        self.symbol = symbol


class CoinbaseClient:
    def __init__(self, http: httpx.AsyncClient | None = None):
        # Accepting an http client lets tests pass in a fake one.
        self._http = http or httpx.AsyncClient(base_url=BASE_URL, timeout=10.0)

    async def get_order_book(self, symbol: str) -> OrderBook:
        symbol = symbol.upper()
        try:
            resp = await self._http.get(f"/products/{symbol}/book", params={"level": 2})
        except httpx.HTTPError as e:
            raise ExchangeError(f"could not reach exchange: {e}") from e

        if resp.status_code == 404:
            raise UnknownSymbol(symbol)
        if resp.status_code != 200:
            raise ExchangeError(f"exchange returned HTTP {resp.status_code}")

        data = resp.json()
        try:
            bids = tuple(Level(Decimal(p), Decimal(s)) for p, s, *_ in data["bids"])
            asks = tuple(Level(Decimal(p), Decimal(s)) for p, s, *_ in data["asks"])
        except (KeyError, ValueError, InvalidOperation) as e:
            raise ExchangeError(f"unexpected order book format: {e}") from e

        return OrderBook(symbol=symbol, bids=bids, asks=asks)

    async def aclose(self) -> None:
        await self._http.aclose()

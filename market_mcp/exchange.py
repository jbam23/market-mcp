"""Client for Coinbase's public market data API (no account or API key needed)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

import httpx

from .models import Candle, Level, OrderBook, Trade

BASE_URL = "https://api.exchange.coinbase.com"


class ExchangeError(Exception):
    """Base class for anything that goes wrong talking to the exchange."""


class UnknownSymbol(ExchangeError):
    def __init__(self, symbol: str):
        super().__init__(f"unknown symbol: {symbol}")
        self.symbol = symbol


# Coinbase only supports these candle sizes (seconds).
GRANULARITIES = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "6h": 21600, "1d": 86400}


class CoinbaseClient:
    def __init__(self, http: httpx.AsyncClient | None = None):
        # Accepting an http client lets tests pass in a fake one.
        self._http = http or httpx.AsyncClient(base_url=BASE_URL, timeout=10.0)

    async def _get(self, symbol: str, path: str, params: dict) -> object:
        """Shared request logic: one place for network and HTTP error handling."""
        try:
            resp = await self._http.get(f"/products/{symbol}/{path}", params=params)
        except httpx.HTTPError as e:
            raise ExchangeError(f"could not reach exchange: {e}") from e
        if resp.status_code == 404:
            raise UnknownSymbol(symbol)
        if resp.status_code != 200:
            raise ExchangeError(f"exchange returned HTTP {resp.status_code}")
        return resp.json()

    async def get_order_book(self, symbol: str) -> OrderBook:
        symbol = symbol.upper()
        data = await self._get(symbol, "book", {"level": 2})
        try:
            bids = tuple(Level(Decimal(p), Decimal(s)) for p, s, *_ in data["bids"])
            asks = tuple(Level(Decimal(p), Decimal(s)) for p, s, *_ in data["asks"])
        except (KeyError, ValueError, InvalidOperation) as e:
            raise ExchangeError(f"unexpected order book format: {e}") from e

        return OrderBook(symbol=symbol, bids=bids, asks=asks)

    async def get_trades(self, symbol: str, limit: int = 100) -> list[Trade]:
        """Most recent trades, newest first (as Coinbase returns them)."""
        symbol = symbol.upper()
        data = await self._get(symbol, "trades", {"limit": limit})
        try:
            return [
                Trade(Decimal(t["price"]), Decimal(t["size"]), t["side"], t["time"])
                for t in data
            ]
        except (KeyError, TypeError, ValueError, InvalidOperation) as e:
            raise ExchangeError(f"unexpected trades format: {e}") from e

    async def get_candles(self, symbol: str, interval: str = "1h", limit: int = 24) -> list[Candle]:
        """OHLC candles, returned oldest first."""
        if interval not in GRANULARITIES:
            raise ValueError(f"interval must be one of {', '.join(GRANULARITIES)}")
        symbol = symbol.upper()
        data = await self._get(symbol, "candles", {"granularity": GRANULARITIES[interval]})
        try:
            # Coinbase rows are [time, low, high, open, close, volume], newest first.
            candles = [
                Candle(
                    start=int(row[0]),
                    low=Decimal(str(row[1])),
                    high=Decimal(str(row[2])),
                    open=Decimal(str(row[3])),
                    close=Decimal(str(row[4])),
                    volume=Decimal(str(row[5])),
                )
                for row in data
            ]
        except (IndexError, TypeError, ValueError, InvalidOperation) as e:
            raise ExchangeError(f"unexpected candles format: {e}") from e
        candles.sort(key=lambda c: c.start)
        return candles[-limit:]

    async def aclose(self) -> None:
        await self._http.aclose()

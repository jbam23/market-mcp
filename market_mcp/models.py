"""Data types for market data. Prices and sizes are Decimal, never float."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Level:
    """One price level in the book: a price and the total size resting there."""
    price: Decimal
    size: Decimal


@dataclass(frozen=True)
class OrderBook:
    """A snapshot of the top of an order book.

    bids are sorted highest price first, asks lowest price first,
    which is how exchanges return them.
    """
    symbol: str
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    @property
    def best_bid(self) -> Decimal | None:
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> Decimal | None:
        return self.asks[0].price if self.asks else None

    @property
    def spread(self) -> Decimal | None:
        if self.best_bid is None or self.best_ask is None:
            return None
        return self.best_ask - self.best_bid

    @property
    def mid(self) -> Decimal | None:
        if self.best_bid is None or self.best_ask is None:
            return None
        return (self.best_bid + self.best_ask) / 2

    def to_dict(self, depth: int = 5) -> dict:
        """JSON-friendly summary. Decimals become strings so no precision is lost."""
        def fmt(x: Decimal | None) -> str | None:
            return None if x is None else str(x)

        return {
            "symbol": self.symbol,
            "best_bid": fmt(self.best_bid),
            "best_ask": fmt(self.best_ask),
            "spread": fmt(self.spread),
            "mid": fmt(self.mid),
            "bids": [{"price": str(l.price), "size": str(l.size)} for l in self.bids[:depth]],
            "asks": [{"price": str(l.price), "size": str(l.size)} for l in self.asks[:depth]],
        }


@dataclass(frozen=True)
class Trade:
    """One executed trade. side is the taker side: "buy" or "sell"."""
    price: Decimal
    size: Decimal
    side: str
    time: str  # ISO 8601 timestamp from the exchange


@dataclass(frozen=True)
class Candle:
    """One OHLC bar. start is the bar's start time in Unix seconds."""
    start: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

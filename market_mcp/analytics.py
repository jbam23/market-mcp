"""Pure functions over market data. No network, so they're easy to test."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from .models import Candle, Trade


def vwap(trades: Sequence[Trade]) -> Decimal | None:
    """Volume-weighted average price: sum(price * size) / sum(size).

    Returns None when there's no volume, the same rule as the interview drill.
    """
    total_size = sum((t.size for t in trades), Decimal(0))
    if total_size == 0:
        return None
    notional = sum((t.price * t.size for t in trades), Decimal(0))
    return notional / total_size


def buy_sell_split(trades: Sequence[Trade]) -> dict[str, Decimal]:
    """Total taker volume on each side, a rough read on who's aggressive."""
    split = {"buy": Decimal(0), "sell": Decimal(0)}
    for t in trades:
        if t.side in split:
            split[t.side] += t.size
    return split


def summarize_candles(candles: Sequence[Candle]) -> dict[str, Decimal] | None:
    """Window summary over candles sorted oldest first."""
    if not candles:
        return None
    first, last = candles[0], candles[-1]
    change = last.close - first.open
    pct = (change / first.open * 100) if first.open else Decimal(0)
    return {
        "open": first.open,
        "close": last.close,
        "high": max(c.high for c in candles),
        "low": min(c.low for c in candles),
        "volume": sum((c.volume for c in candles), Decimal(0)),
        "change": change,
        "change_pct": pct.quantize(Decimal("0.01")),
    }

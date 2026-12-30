# src/analyzers/value_split.py
"""Split the value of one shareholding into where it came from.

Every day's change in value (in the base currency) goes to one of four parts:

  vested : value of shares received, at the vest price and that day's FX rate
  price  : share price moves
  fx     : exchange rate moves
  sold   : value turned into cash by sales (negative)

The four parts always add up to shares x close x FX. When price and FX move on
the same day, the overlap is shared equally between them.
"""

from typing import Any, Dict, List

import pandas as pd

MAX_GAP_DAYS = 7  # longest wait for a trading day (weekends plus holidays)


def _trading_day(index: pd.DatetimeIndex, day: str) -> pd.Timestamp:
    """First trading day on or after ``day``."""
    ts = pd.Timestamp(day)
    pos = index.searchsorted(ts)
    if pos == len(index) or (index[pos] - ts).days > MAX_GAP_DAYS:
        raise ValueError(f"No price within {MAX_GAP_DAYS} days after {day}")
    return index[pos]


def split_value(
    vests: List[Dict[str, Any]],
    sales: List[Dict[str, Any]],
    closes: pd.Series,
    fx: pd.Series,
) -> pd.DataFrame:
    """Build the daily split.

    Args:
        vests: ``{'date', 'shares', 'value'}``; ``value`` is the total in the
            listing currency, and defaults to shares x that day's close.
        sales: ``{'date', 'shares', 'price'}``; ``price`` per share, in the
            listing currency.
        closes: Daily close in the listing currency, adjusted for splits.
        fx: Base currency per 1 unit of the listing currency.

    Returns:
        DataFrame by trading day, from the first vest, with columns shares,
        value, price, fx, vested and sold.

    Raises:
        ValueError: if lots are missing or oversold, or prices or FX rates do
            not cover them.
    """
    if not vests:
        raise ValueError("No vests given")
    closes = closes.dropna().sort_index()
    fx = fx.dropna().sort_index()
    index = pd.DatetimeIndex(closes.index)

    received: Dict[pd.Timestamp, List[Dict[str, Any]]] = {}
    disposed: Dict[pd.Timestamp, List[Dict[str, Any]]] = {}
    for lots, by_day in ((vests, received), (sales, disposed)):
        for lot in lots:
            by_day.setdefault(_trading_day(index, lot['date']), []).append(lot)

    start = min(received)
    if disposed and min(disposed) < start:
        raise ValueError("A sale is dated before the first vest")
    if fx.empty or (fx.index[0] - start).days > MAX_GAP_DAYS:
        raise ValueError(f"No FX rate within {MAX_GAP_DAYS} days after {start.date()}")
    closes = closes[start:]
    rates = fx.reindex(closes.index, method='ffill').bfill()

    shares = 0.0
    parts = {'price': 0.0, 'fx': 0.0, 'vested': 0.0, 'sold': 0.0}
    prev_close, prev_rate = float(closes.iloc[0]), float(rates.iloc[0])
    rows = []
    for day, close, rate in zip(closes.index, closes, rates):
        # Shares already held
        parts['price'] += shares * (close - prev_close) * (rate + prev_rate) / 2
        parts['fx'] += shares * (rate - prev_rate) * (close + prev_close) / 2
        # Vests first, so shares sold on the day they vest are covered
        for lot in received.get(day, []):
            value = lot.get('value', lot['shares'] * close)
            parts['vested'] += value * rate
            parts['price'] += (lot['shares'] * close - value) * rate
            shares += lot['shares']
        for lot in disposed.get(day, []):
            parts['sold'] -= lot['shares'] * lot['price'] * rate
            parts['price'] += lot['shares'] * (lot['price'] - close) * rate
            shares -= lot['shares']
            if shares < -1e-9:
                raise ValueError(f"More shares sold than held by {lot['date']}")
        rows.append({'shares': shares, 'value': shares * close * rate, **parts})
        prev_close, prev_rate = close, rate
    return pd.DataFrame(rows, index=closes.index)

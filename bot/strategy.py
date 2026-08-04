"""EMA + RSI futures signal strategy."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import pandas as pd


class Side(str, Enum):
    FLAT = "flat"
    LONG = "long"
    SHORT = "short"


@dataclass
class Signal:
    side: Side
    reason: str
    price: float
    ema_fast: float
    ema_slow: float
    rsi: float


def _rsi(series: pd.Series, period: int) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    return 100 - (100 / (1 + rs))


def generate_signal(
    df: pd.DataFrame,
    ema_fast: int = 9,
    ema_slow: int = 21,
    rsi_period: int = 14,
    rsi_oversold: float = 30,
    rsi_overbought: float = 70,
    mode: str = "trend",
) -> Signal:
    """
    mode:
      - crossover: only trade on EMA cross (rare)
      - trend: follow EMA direction (opens sooner — better for testing)
    """
    if len(df) < max(ema_slow, rsi_period) + 5:
        raise ValueError("Not enough candles for strategy")

    closes = df["close"].astype(float)
    fast = closes.ewm(span=ema_fast, adjust=False).mean()
    slow = closes.ewm(span=ema_slow, adjust=False).mean()
    rsi = _rsi(closes, rsi_period)

    i = len(df) - 1
    price = float(closes.iloc[i])
    f0, f1 = float(fast.iloc[i - 1]), float(fast.iloc[i])
    s0, s1 = float(slow.iloc[i - 1]), float(slow.iloc[i])
    r = float(rsi.iloc[i])
    mode = (mode or "trend").lower()

    if mode == "crossover":
        if f0 <= s0 and f1 > s1 and r < rsi_overbought:
            return Signal(Side.LONG, "EMA bullish cross + RSI ok", price, f1, s1, r)
        if f0 >= s0 and f1 < s1 and r > rsi_oversold:
            return Signal(Side.SHORT, "EMA bearish cross + RSI ok", price, f1, s1, r)
        return Signal(Side.FLAT, "No crossover", price, f1, s1, r)

    # trend mode (default): open with EMA direction
    if f1 > s1 and r < rsi_overbought:
        return Signal(Side.LONG, "EMA trend up + RSI ok", price, f1, s1, r)
    if f1 < s1 and r > rsi_oversold:
        return Signal(Side.SHORT, "EMA trend down + RSI ok", price, f1, s1, r)
    return Signal(Side.FLAT, "No clear trend / RSI extreme", price, f1, s1, r)

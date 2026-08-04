"""Configuration loaded from environment / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_SYMBOLS = (
    "BTC/USDT:USDT,ETH/USDT:USDT,BNB/USDT:USDT,SOL/USDT:USDT,XRP/USDT:USDT,"
    "DOGE/USDT:USDT,ADA/USDT:USDT,AVAX/USDT:USDT,LINK/USDT:USDT,DOT/USDT:USDT,"
    "LTC/USDT:USDT,ATOM/USDT:USDT,NEAR/USDT:USDT,APT/USDT:USDT,ARB/USDT:USDT,"
    "OP/USDT:USDT,SUI/USDT:USDT,FIL/USDT:USDT,UNI/USDT:USDT,AAVE/USDT:USDT"
)


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _symbols() -> list[str]:
    raw = os.getenv("SYMBOLS", "").strip()
    if not raw:
        raw = os.getenv("SYMBOL", DEFAULT_SYMBOLS)
    return [s.strip() for s in raw.split(",") if s.strip()]


@dataclass(frozen=True)
class Settings:
    trading_mode: str
    exchanges: list[str]
    symbols: list[str]
    timeframe: str
    ema_fast: int
    ema_slow: int
    rsi_period: int
    rsi_oversold: float
    rsi_overbought: float
    leverage: int
    max_position_usdt: float
    stop_loss_pct: float
    take_profit_pct: float
    max_daily_loss_usdt: float
    risk_per_trade_pct: float
    paper_balance_usdt: float
    loop_seconds: int
    strategy_mode: str
    max_open_positions: int
    cycle_close: bool

    @property
    def symbol(self) -> str:
        """Primary symbol (first in list) — for connect checks."""
        return self.symbols[0] if self.symbols else "BTC/USDT:USDT"

    @property
    def is_paper(self) -> bool:
        return self.trading_mode == "PAPER"

    @property
    def is_demo(self) -> bool:
        return self.trading_mode == "DEMO"

    @property
    def is_live(self) -> bool:
        return self.trading_mode == "LIVE"

    @property
    def uses_exchange_orders(self) -> bool:
        return self.is_demo or self.is_live

    def api_keys(self, exchange: str) -> tuple[str, str]:
        prefix = exchange.upper()
        return (
            os.getenv(f"{prefix}_API_KEY", "").strip(),
            os.getenv(f"{prefix}_API_SECRET", "").strip(),
        )


def load_settings() -> Settings:
    exchanges = [
        e.strip().lower()
        for e in os.getenv("EXCHANGES", "binance").split(",")
        if e.strip()
    ]
    mode = os.getenv("TRADING_MODE", "PAPER").upper()
    if mode not in {"PAPER", "DEMO", "LIVE"}:
        mode = "PAPER"

    symbols = _symbols()
    cycle_close = os.getenv("CYCLE_CLOSE", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    return Settings(
        trading_mode=mode,
        exchanges=exchanges or ["binance"],
        symbols=symbols,
        timeframe=os.getenv("TIMEFRAME", "1m"),
        ema_fast=_int("EMA_FAST", 9),
        ema_slow=_int("EMA_SLOW", 21),
        rsi_period=_int("RSI_PERIOD", 14),
        rsi_oversold=_float("RSI_OVERSOLD", 30),
        rsi_overbought=_float("RSI_OVERBOUGHT", 70),
        leverage=_int("LEVERAGE", 2),
        max_position_usdt=_float("MAX_POSITION_USDT", 55),
        stop_loss_pct=_float("STOP_LOSS_PCT", 1.5),
        take_profit_pct=_float("TAKE_PROFIT_PCT", 3.0),
        max_daily_loss_usdt=_float("MAX_DAILY_LOSS_USDT", 200),
        risk_per_trade_pct=_float("RISK_PER_TRADE_PCT", 1.0),
        paper_balance_usdt=_float("PAPER_BALANCE_USDT", 1000),
        loop_seconds=_int("LOOP_SECONDS", 30),
        strategy_mode=os.getenv("STRATEGY_MODE", "trend").strip().lower() or "trend",
        max_open_positions=_int("MAX_OPEN_POSITIONS", 5),
        cycle_close=cycle_close,
    )

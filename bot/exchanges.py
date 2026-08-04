"""Exchange factory — Binance / MEXC / WEEX USDT-M futures via ccxt."""

from __future__ import annotations

from typing import Any

import ccxt

from bot.config import Settings

SUPPORTED = ("binance", "mexc", "weex")


def create_exchange(name: str, settings: Settings) -> ccxt.Exchange:
    name = name.lower().strip()
    if name not in SUPPORTED:
        raise ValueError(f"Unsupported exchange '{name}'. Use: {', '.join(SUPPORTED)}")

    if settings.is_demo and name != "binance":
        raise RuntimeError(
            "DEMO mode abhi sirf Binance ke liye hai. EXCHANGES=binance rakho."
        )

    api_key, secret = settings.api_keys(name)
    options: dict[str, Any] = {
        "defaultType": "swap",  # USDT perpetual futures
    }

    # Binance USDT-M futures
    if name == "binance":
        options["defaultType"] = "future"

    klass = getattr(ccxt, name)
    exchange: ccxt.Exchange = klass(
        {
            "apiKey": api_key or None,
            "secret": secret or None,
            "enableRateLimit": True,
            "options": options,
        }
    )

    # Binance Demo Trading (new demo — not old futures testnet)
    if settings.is_demo and name == "binance":
        if not api_key or not secret:
            raise RuntimeError(
                "DEMO mode needs BINANCE_API_KEY and BINANCE_API_SECRET "
                "(create from Binance Demo Trading, not live account keys)"
            )
        if not hasattr(exchange, "enable_demo_trading"):
            raise RuntimeError(
                "ccxt version too old for Binance Demo Trading. "
                "Run: pip install -U ccxt"
            )
        exchange.enable_demo_trading(True)

    # LIVE needs keys; PAPER can use public data without keys
    if settings.is_live and (not api_key or not secret):
        raise RuntimeError(
            f"LIVE mode needs {name.upper()}_API_KEY and {name.upper()}_API_SECRET in .env"
        )

    return exchange


def fetch_ohlcv_df(exchange: ccxt.Exchange, symbol: str, timeframe: str, limit: int = 120):
    import pandas as pd

    raw = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df

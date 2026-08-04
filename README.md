# Futures Trading Bot (Binance / MEXC / WEEX)

Simple **USDT perpetual futures** bot. Default mode is **PAPER** (fake money).

> **No bot can guarantee profit.** This is for learning / automation with risk limits.

## What it does

- Reads BTC futures candles from exchange (public data — no keys needed for paper)
- Strategy: **EMA crossover + RSI filter**
- Risk: position size cap, stop-loss, take-profit, daily loss halt
- Exchanges: `binance`, `mexc`, `weex` (via [ccxt](https://github.com/ccxt/ccxt))

## Quick start

```powershell
cd C:\AI\tradingbot
.\.venv\Scripts\Activate.ps1
python main.py demo
```

Commands:

| Command | Meaning |
|--------|---------|
| `python main.py demo` | Local paper (no keys) |
| `python main.py connect` | Test Binance DEMO API keys |
| `python main.py once` | Single scan / trade attempt |
| `python main.py loop` | Keep scanning every N seconds |

## Binance Demo account (fake money on Binance)

1. Open [Binance Demo Trading FAQ](https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd) and enable Demo Trading
2. Or go to [demo.binance.com](https://demo.binance.com) / Binance app → Demo Trading
3. Create **Demo API Key** (not live API Management keys)
4. Put keys in `.env` and set:
   ```
   TRADING_MODE=DEMO
   EXCHANGES=binance
   BINANCE_API_KEY=...
   BINANCE_API_SECRET=...
   ```
5. Run: `python main.py connect`

## Live trading (later)

1. Test DEMO mode first
2. Put **live** API keys in `.env` (futures ON, **withdraw OFF**)
3. Set `TRADING_MODE=LIVE`
4. Keep low leverage and small `MAX_POSITION_USDT`

## Config (.env)

See `.env.example` for all options: symbol, timeframe, EMA/RSI, risk limits, keys.

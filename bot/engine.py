"""Main trading loop for paper / demo / live futures bot."""

from __future__ import annotations

import time

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from bot.config import ROOT, Settings, load_settings
from bot.exchanges import create_exchange, fetch_ohlcv_df
from bot.live import LiveTrader
from bot.paper import PaperTrader
from bot.risk import RiskManager
from bot.strategy import Side, Signal, generate_signal

console = Console()


def build_risk(settings: Settings) -> RiskManager:
    return RiskManager(
        max_position_usdt=settings.max_position_usdt,
        stop_loss_pct=settings.stop_loss_pct,
        take_profit_pct=settings.take_profit_pct,
        max_daily_loss_usdt=settings.max_daily_loss_usdt,
        risk_per_trade_pct=settings.risk_per_trade_pct,
        leverage=settings.leverage,
    )


def _mode_label(settings: Settings) -> tuple[str, str]:
    if settings.is_demo:
        return "DEMO (Binance fake money)", "yellow"
    if settings.is_live:
        return "LIVE (real money)", "red"
    return "PAPER (local fake money)", "green"


def test_connection(settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    if settings.is_paper:
        console.print("[yellow]Set TRADING_MODE=DEMO + keys, then: python main.py connect[/yellow]")
        return

    for name in settings.exchanges:
        console.rule(f"[bold]Connect {name.upper()}[/bold]")
        try:
            exchange = create_exchange(name, settings)
            trader = LiveTrader(exchange, name, label="DEMO" if settings.is_demo else "LIVE")
            balance = trader.fetch_usdt_balance()
            console.print(f"[green]Connected![/green] mode={settings.trading_mode}")
            console.print(f"  Futures USDT free: [cyan]{balance:.4f}[/cyan]")
            console.print(f"  Watchlist: [cyan]{len(settings.symbols)}[/cyan] coins")
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]Connect failed: {exc}[/red]")


def _scan_symbol(exchange, settings: Settings, symbol: str) -> Signal | None:
    try:
        df = fetch_ohlcv_df(exchange, symbol, settings.timeframe)
        return generate_signal(
            df,
            ema_fast=settings.ema_fast,
            ema_slow=settings.ema_slow,
            rsi_period=settings.rsi_period,
            rsi_oversold=settings.rsi_oversold,
            rsi_overbought=settings.rsi_overbought,
            mode=settings.strategy_mode,
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"  [dim]skip {symbol}: {exc}[/dim]")
        return None


def _signal_score(signal: Signal) -> float:
    gap = abs(signal.ema_fast - signal.ema_slow) / max(signal.price, 1e-9)
    return gap * 1000 - abs(signal.rsi - 50.0)


def run_once(settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    risk = build_risk(settings)
    mode, border = _mode_label(settings)

    console.print(
        Panel.fit(
            f"[bold]Futures Bot[/bold]\n"
            f"Mode: [cyan]{mode}[/cyan]\n"
            f"Coins: {len(settings.symbols)} | TF: {settings.timeframe} | "
            f"Strategy: {settings.strategy_mode}\n"
            f"Cycle close: {settings.cycle_close} | Max open: {settings.max_open_positions}\n"
            f"Leverage: {settings.leverage}x | SL {settings.stop_loss_pct}% / "
            f"TP {settings.take_profit_pct}%",
            title="tradingbot",
            border_style=border,
        )
    )

    for name in settings.exchanges:
        console.rule(f"[bold]{name.upper()}[/bold]")
        try:
            exchange = create_exchange(name, settings)

            if settings.is_paper:
                signal = _scan_symbol(exchange, settings, settings.symbol)
                if not signal:
                    continue
                state_path = ROOT / "data" / f"paper_{name}.json"
                trader = PaperTrader(name, settings.paper_balance_usdt, state_path)
                events = trader.mark_to_market(signal.price, risk)
                events.extend(trader.apply_signal(signal, risk))
                for ev in events:
                    console.print(f"  • {ev}")
                continue

            label = "DEMO" if settings.is_demo else "LIVE"
            live = LiveTrader(exchange, name, label=label)
            bal = live.fetch_usdt_balance()
            console.print(f"  Balance: [cyan]{bal:.2f} USDT[/cyan]")

            # Dangerous mode — only if explicitly enabled
            if settings.cycle_close:
                console.print("  [red]CYCLE_CLOSE on — flattening (not recommended)[/red]")
                for ev in live.close_all():
                    console.print(f"  • {ev}")

            # Manage existing positions with SL/TP
            open_positions = live.fetch_all_open_positions()
            open_symbols = {p.get("symbol") for p in open_positions}
            for pos in open_positions:
                symbol = pos.get("symbol")
                try:
                    ticker = exchange.fetch_ticker(symbol)
                    mark = float(ticker.get("last") or pos.get("markPrice") or 0)
                except Exception:  # noqa: BLE001
                    mark = float(pos.get("markPrice") or pos.get("entryPrice") or 0)
                for ev in live.manage_open_position(pos, mark, risk):
                    console.print(f"  • {ev}")

            # Refresh after possible closes
            open_positions = live.fetch_all_open_positions()
            open_symbols = {p.get("symbol") for p in open_positions}
            slots = max(0, settings.max_open_positions - len(open_positions))
            if slots <= 0:
                console.print("  Max positions reached — waiting for SL/TP")
                continue

            scored: list[tuple[float, str, Signal]] = []
            for symbol in settings.symbols:
                if symbol in open_symbols:
                    continue
                signal = _scan_symbol(exchange, settings, symbol)
                if signal and signal.side != Side.FLAT:
                    scored.append((_signal_score(signal), symbol, signal))

            scored.sort(key=lambda x: x[0], reverse=True)
            picks = scored[:slots]

            if picks:
                table = Table(title="New entries")
                table.add_column("Symbol")
                table.add_column("Side")
                table.add_column("Price")
                table.add_column("RSI")
                for _, symbol, signal in picks:
                    table.add_row(
                        symbol,
                        signal.side.value.upper(),
                        f"{signal.price:.6g}",
                        f"{signal.rsi:.1f}",
                    )
                console.print(table)
                for _, symbol, signal in picks:
                    for ev in live.open_from_signal(symbol, signal, risk):
                        console.print(f"  • {ev}")
            else:
                console.print("  No new entry signals")

        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]Error on {name}: {exc}[/red]")


def run_loop(settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    console.print(
        f"Loop every {settings.loop_seconds}s | {len(settings.symbols)} symbols | "
        f"Ctrl+C to stop.\n"
    )
    while True:
        run_once(settings)
        time.sleep(settings.loop_seconds)


def demo() -> None:
    settings = load_settings()
    if not settings.is_paper:
        console.print("[yellow]Local paper: set TRADING_MODE=PAPER[/yellow]")
        return
    run_once(settings)

"""Exchange order helpers for DEMO and LIVE futures modes."""

from __future__ import annotations

from typing import Any

import ccxt

from bot.risk import RiskManager
from bot.strategy import Side, Signal


class LiveTrader:
    def __init__(
        self,
        exchange: ccxt.Exchange,
        exchange_name: str,
        label: str = "LIVE",
    ) -> None:
        self.exchange = exchange
        self.exchange_name = exchange_name
        self.label = label

    def set_leverage(self, symbol: str, leverage: int) -> None:
        try:
            self.exchange.set_leverage(leverage, symbol)
        except Exception as exc:  # noqa: BLE001
            print(f"[{self.exchange_name}] set_leverage warning: {exc}")

    def fetch_usdt_balance(self) -> float:
        bal = self.exchange.fetch_balance({"type": "future"})
        usdt = bal.get("USDT") or {}
        free = usdt.get("free")
        if free is None:
            free = bal.get("free", {}).get("USDT", 0)
        return float(free or 0)

    def fetch_open_position(self, symbol: str) -> dict[str, Any] | None:
        positions = self.exchange.fetch_positions([symbol])
        for pos in positions:
            contracts = float(pos.get("contracts") or 0)
            if contracts != 0:
                return pos
        return None

    def fetch_all_open_positions(self) -> list[dict[str, Any]]:
        positions = self.exchange.fetch_positions()
        return [p for p in positions if float(p.get("contracts") or 0) != 0]

    def close_position(self, pos: dict[str, Any], reason: str = "manual") -> str:
        symbol = pos.get("symbol")
        contracts = abs(float(pos.get("contracts") or 0))
        pos_side = (pos.get("side") or "").lower()
        if not symbol or contracts <= 0:
            return "SKIP close: empty position"
        close_side = "sell" if pos_side == "long" else "buy"
        order = self.exchange.create_order(
            symbol=symbol,
            type="market",
            side=close_side,
            amount=contracts,
            params={"reduceOnly": True},
        )
        pnl = pos.get("unrealizedPnl")
        return (
            f"{self.label} CLOSE {pos_side.upper()} {symbol} qty={contracts} "
            f"id={order.get('id')} pnl~{pnl} ({reason})"
        )

    def close_all(self) -> list[str]:
        events: list[str] = []
        for pos in self.fetch_all_open_positions():
            try:
                events.append(self.close_position(pos, reason="flatten"))
            except Exception as exc:  # noqa: BLE001
                events.append(f"CLOSE ERROR {pos.get('symbol')}: {exc}")
        if not events:
            events.append("No open positions to close")
        return events

    def manage_open_position(
        self,
        pos: dict[str, Any],
        mark_price: float,
        risk: RiskManager,
    ) -> list[str]:
        """Exit on stop-loss / take-profit. Hold otherwise."""
        pos_side = (pos.get("side") or "").lower()
        entry = float(pos.get("entryPrice") or 0)
        if entry <= 0 or mark_price <= 0:
            return []

        stop = risk.stop_price(entry, pos_side)
        take = risk.take_profit_price(entry, pos_side)
        hit = None
        if pos_side == "long":
            if mark_price <= stop:
                hit = "stop_loss"
            elif mark_price >= take:
                hit = "take_profit"
        elif pos_side == "short":
            if mark_price >= stop:
                hit = "stop_loss"
            elif mark_price <= take:
                hit = "take_profit"

        if hit:
            msg = self.close_position(pos, reason=hit)
            pnl = float(pos.get("unrealizedPnl") or 0)
            risk.record_pnl(pnl)
            return [msg]

        return [
            f"HOLD {pos_side.upper()} {pos.get('symbol')} entry={entry:.6g} "
            f"mark={mark_price:.6g} SL={stop:.6g} TP={take:.6g}"
        ]

    def open_from_signal(
        self,
        symbol: str,
        signal: Signal,
        risk: RiskManager,
    ) -> list[str]:
        ok, reason = risk.can_trade()
        if not ok:
            return [f"SKIP {symbol}: {reason}"]
        if signal.side == Side.FLAT:
            return [f"{symbol}: flat — no open"]

        if self.fetch_open_position(symbol):
            return [f"SKIP {symbol}: already in position"]

        balance = self.fetch_usdt_balance()
        qty = risk.position_size(balance, signal.price)
        if qty <= 0:
            return [f"SKIP {symbol}: position size is 0"]

        self.set_leverage(symbol, risk.leverage)
        side = "buy" if signal.side == Side.LONG else "sell"
        order = self.exchange.create_order(
            symbol=symbol,
            type="market",
            side=side,
            amount=qty,
        )
        return [
            f"{self.label} OPEN {side.upper()} {symbol} qty={qty} "
            f"id={order.get('id')} price~{signal.price:.6g} | {signal.reason}"
        ]

    def apply_signal(self, symbol: str, signal: Signal, risk: RiskManager) -> list[str]:
        events: list[str] = []
        open_pos = self.fetch_open_position(symbol)
        if open_pos:
            return self.manage_open_position(open_pos, signal.price, risk)

        if signal.side == Side.FLAT:
            return ["No signal — flat"]
        return self.open_from_signal(symbol, signal, risk)

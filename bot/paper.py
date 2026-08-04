"""Paper trading engine — simulates futures PnL without real orders."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bot.risk import RiskManager
from bot.strategy import Side, Signal


@dataclass
class PaperPosition:
    side: str
    qty: float
    entry: float
    stop: float
    take_profit: float
    opened_at: str


@dataclass
class PaperAccount:
    balance: float
    position: PaperPosition | None = None
    trades: list[dict[str, Any]] = field(default_factory=list)


class PaperTrader:
    def __init__(self, exchange_name: str, starting_balance: float, state_path: Path) -> None:
        self.exchange_name = exchange_name
        self.state_path = state_path
        self.account = PaperAccount(balance=starting_balance)
        self._load()

    def _load(self) -> None:
        if not self.state_path.exists():
            return
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        pos = data.get("position")
        self.account = PaperAccount(
            balance=float(data.get("balance", self.account.balance)),
            position=PaperPosition(**pos) if pos else None,
            trades=list(data.get("trades", [])),
        )

    def _save(self) -> None:
        payload = {
            "balance": self.account.balance,
            "position": asdict(self.account.position) if self.account.position else None,
            "trades": self.account.trades[-200:],
        }
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def mark_to_market(self, price: float, risk: RiskManager) -> list[str]:
        """Check SL/TP on open position. Returns event messages."""
        events: list[str] = []
        pos = self.account.position
        if not pos:
            return events

        hit = None
        if pos.side == "long":
            if price <= pos.stop:
                hit = "stop_loss"
            elif price >= pos.take_profit:
                hit = "take_profit"
        else:
            if price >= pos.stop:
                hit = "stop_loss"
            elif price <= pos.take_profit:
                hit = "take_profit"

        if hit:
            events.append(self._close(price, reason=hit, risk=risk))
        return events

    def apply_signal(self, signal: Signal, risk: RiskManager) -> list[str]:
        events: list[str] = []
        ok, reason = risk.can_trade()
        if not ok:
            return [f"SKIP: {reason}"]

        pos = self.account.position

        # Close opposite position first
        if pos and signal.side != Side.FLAT:
            if (pos.side == "long" and signal.side == Side.SHORT) or (
                pos.side == "short" and signal.side == Side.LONG
            ):
                events.append(self._close(signal.price, reason="signal_reverse", risk=risk))
                pos = self.account.position

        if signal.side == Side.FLAT:
            return events

        if pos:
            events.append(f"HOLD {pos.side.upper()} @ {pos.entry:.2f} (signal={signal.side.value})")
            return events

        qty = risk.position_size(self.account.balance, signal.price)
        if qty <= 0:
            return ["SKIP: position size is 0"]

        side = signal.side.value
        self.account.position = PaperPosition(
            side=side,
            qty=qty,
            entry=signal.price,
            stop=risk.stop_price(signal.price, side),
            take_profit=risk.take_profit_price(signal.price, side),
            opened_at=datetime.now(timezone.utc).isoformat(),
        )
        self._save()
        events.append(
            f"OPEN {side.upper()} qty={qty} entry={signal.price:.2f} "
            f"SL={self.account.position.stop:.2f} TP={self.account.position.take_profit:.2f} "
            f"| {signal.reason}"
        )
        return events

    def _close(self, price: float, reason: str, risk: RiskManager) -> str:
        pos = self.account.position
        if not pos:
            return "No position to close"

        if pos.side == "long":
            pnl = (price - pos.entry) * pos.qty
        else:
            pnl = (pos.entry - price) * pos.qty

        self.account.balance += pnl
        risk.record_pnl(pnl)
        trade = {
            "side": pos.side,
            "qty": pos.qty,
            "entry": pos.entry,
            "exit": price,
            "pnl": round(pnl, 4),
            "reason": reason,
            "closed_at": datetime.now(timezone.utc).isoformat(),
        }
        self.account.trades.append(trade)
        self.account.position = None
        self._save()
        return (
            f"CLOSE {pos.side.upper()} exit={price:.2f} pnl={pnl:+.4f} "
            f"({reason}) balance={self.account.balance:.2f}"
        )

    def summary(self) -> dict[str, Any]:
        pos = self.account.position
        return {
            "exchange": self.exchange_name,
            "balance": round(self.account.balance, 2),
            "open_position": asdict(pos) if pos else None,
            "trades_count": len(self.account.trades),
            "last_trades": self.account.trades[-5:],
        }

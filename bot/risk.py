"""Position sizing and daily loss limits."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class RiskState:
    day: date
    realized_pnl: float = 0.0
    halted: bool = False


class RiskManager:
    def __init__(
        self,
        max_position_usdt: float,
        stop_loss_pct: float,
        take_profit_pct: float,
        max_daily_loss_usdt: float,
        risk_per_trade_pct: float,
        leverage: int,
    ) -> None:
        self.max_position_usdt = max_position_usdt
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.max_daily_loss_usdt = max_daily_loss_usdt
        self.risk_per_trade_pct = risk_per_trade_pct
        self.leverage = max(1, leverage)
        self.state = RiskState(day=date.today())

    def _roll_day(self) -> None:
        today = date.today()
        if self.state.day != today:
            self.state = RiskState(day=today)

    def can_trade(self) -> tuple[bool, str]:
        self._roll_day()
        if self.state.halted:
            return False, "Daily loss limit hit — trading halted until tomorrow"
        if self.state.realized_pnl <= -abs(self.max_daily_loss_usdt):
            self.state.halted = True
            return False, "Daily loss limit hit — trading halted until tomorrow"
        return True, "ok"

    def record_pnl(self, pnl: float) -> None:
        self._roll_day()
        self.state.realized_pnl += pnl
        if self.state.realized_pnl <= -abs(self.max_daily_loss_usdt):
            self.state.halted = True

    def position_size(self, balance_usdt: float, price: float, min_notional: float = 55.0) -> float:
        """Return base-asset quantity for one futures order."""
        risk_budget = balance_usdt * (self.risk_per_trade_pct / 100.0)
        # Cap notional by max position and leverage
        notional = min(self.max_position_usdt, risk_budget * self.leverage, balance_usdt)
        # Binance USDT-M needs notional >= ~50
        notional = max(notional, min_notional)
        notional = min(notional, balance_usdt)
        if price <= 0 or notional <= 0:
            return 0.0
        qty = notional / price
        # Round up slightly so notional does not fall under exchange minimum
        qty = round(qty + 1e-9, 3)
        if qty * price < min_notional:
            qty = round((min_notional / price) + 0.0005, 3)
        return qty

    def stop_price(self, entry: float, side: str) -> float:
        pct = self.stop_loss_pct / 100.0
        if side == "long":
            return entry * (1 - pct)
        return entry * (1 + pct)

    def take_profit_price(self, entry: float, side: str) -> float:
        pct = self.take_profit_pct / 100.0
        if side == "long":
            return entry * (1 + pct)
        return entry * (1 - pct)

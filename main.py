#!/usr/bin/env python3
"""CLI entrypoint for the futures trading bot."""

from __future__ import annotations

import argparse

from bot.config import load_settings
from bot.engine import demo, run_loop, run_once, test_connection


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Futures bot — PAPER / Binance DEMO / LIVE"
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="demo",
        choices=["demo", "connect", "once", "loop"],
        help=(
            "demo=local paper | connect=test Binance demo keys | "
            "once=single scan | loop=keep running"
        ),
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    if settings.is_live:
        print("WARNING: TRADING_MODE=LIVE — real money at risk!")
        print("Type YES to continue:")
        if input().strip() != "YES":
            print("Aborted.")
            return 1

    if args.command == "demo":
        demo()
    elif args.command == "connect":
        test_connection(settings)
    elif args.command == "once":
        run_once(settings)
    else:
        run_loop(settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

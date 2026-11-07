#!/usr/bin/env python3
"""Cache Kalshi markets for one slug.

    ./cache-market kxnflgame-26nov01lvnyj
    ./cache-market --clear-cache kxnflgame-26nov01lvnyj
    ./cache-market --demo kx…   # demo host; default is --prod

Runs sports_trader.py --prod --backends kalshi --slugs SLUG --cache-market.
Does not pass --live.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
USAGE = "usage: cache-market [--prod|--demo] [--clear-cache] SLUG"


def cache_market_argv(argv: list[str] | None = None) -> list[str]:
    args = list(sys.argv[1:] if argv is None else argv)
    env = "--prod"
    extra: list[str] = []
    slug = ""
    for arg in args:
        if arg in {"--prod", "--demo"}:
            env = arg
            continue
        if arg.startswith("-"):
            extra.append(arg)
            continue
        if slug:
            raise SystemExit("error: extra argument: " + arg)
        slug = arg
    if not slug:
        raise SystemExit(USAGE)
    return [
        env,
        "--backends",
        "kalshi",
        "--slugs",
        slug,
        "--cache-market",
        *extra,
    ]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in {"-h", "--help"} for a in args):
        print(USAGE)
        print("  ./cache-market kxnflgame-26nov01lvnyj")
        return 0
    try:
        trader_args = cache_market_argv(args)
    except SystemExit as exc:
        msg = exc.code
        print(msg if isinstance(msg, str) else USAGE, file=sys.stderr)
        return 2
    trader = ROOT / "sports_trader.py"
    os.execv(sys.executable, [sys.executable, str(trader), *trader_args])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

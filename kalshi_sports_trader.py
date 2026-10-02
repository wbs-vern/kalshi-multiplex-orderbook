#!/usr/bin/env python3
"""Compatibility alias. Prefer ./sports_trader.py --backend kalshi."""

from sports_trader import *  # noqa: F403
from sports_trader import main

if __name__ == "__main__":
    raise SystemExit(main())

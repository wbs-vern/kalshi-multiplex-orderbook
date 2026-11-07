#!/usr/bin/env python3
"""cache-market wrapper argv. No network."""

from __future__ import annotations

import unittest

from cache_market import USAGE, cache_market_argv


class TestCacheMarket(unittest.TestCase):
    def test_slug_is_prod_kalshi_cache(self) -> None:
        self.assertEqual(
            cache_market_argv(["kxnflgame-26nov01lvnyj"]),
            [
                "--prod",
                "--backends",
                "kalshi",
                "--slugs",
                "kxnflgame-26nov01lvnyj",
                "--cache-market",
            ],
        )

    def test_clear_cache_and_demo(self) -> None:
        self.assertEqual(
            cache_market_argv(["--demo", "--clear-cache", "kxncaafgame-26nov08"]),
            [
                "--demo",
                "--backends",
                "kalshi",
                "--slugs",
                "kxncaafgame-26nov08",
                "--cache-market",
                "--clear-cache",
            ],
        )

    def test_missing_slug_exits(self) -> None:
        with self.assertRaises(SystemExit) as caught:
            cache_market_argv([])
        self.assertEqual(caught.exception.code, USAGE)


if __name__ == "__main__":
    unittest.main()

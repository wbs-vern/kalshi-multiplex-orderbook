#!/usr/bin/env python3
"""--dump-words: one word per line, SERIES-EVENT positional, no --prod required."""

from __future__ import annotations

import unittest
from unittest import mock

from kalshi_broadcast_word_trader import dump_word_lines, parse_args


class TestBroadcastDumpWords(unittest.TestCase):
    def test_lines_are_words_only(self) -> None:
        lines = dump_word_lines(
            [
                {"custom_strike": {"Word": "NATO"}, "ticker": "KXWORLD-NATO"},
                {
                    "yes_sub_title": "AI / Artificial Intelligence",
                    "ticker": "KXWORLD-AI",
                },
            ]
        )
        self.assertEqual(lines, ["AI / Artificial Intelligence", "NATO"])
        self.assertTrue(all("triggers=" not in line and "[" not in line for line in lines))

    def test_positional_series_event_defaults_prod(self) -> None:
        argv = [
            "kalshi_broadcast_word_trader.py",
            "kxworldnewsmention-26oct14",
            "--dump-words",
        ]
        with mock.patch("sys.argv", argv):
            args = parse_args()
        self.assertTrue(args.dump_words)
        self.assertEqual(args.kalshi_env, "prod")
        self.assertEqual(args.ticker, "KXWORLDNEWSMENTION")
        self.assertEqual(args.market_event, "26OCT14")

    def test_trading_still_requires_demo_or_prod(self) -> None:
        argv = ["kalshi_broadcast_word_trader.py", "KXVANCEMENTION-26MAY15"]
        with mock.patch("sys.argv", argv), self.assertRaises(SystemExit):
            parse_args()


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""--brute-price overrides 97¢ IOC YES. BUY NO stays on the book."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from kalshi_broadcast_word_trader import (
    brute_yes_limit_cents,
    is_brute_force_yes_buy,
    parse_args,
    parse_brute_price,
)


class TestBroadcastBrutePrice(unittest.TestCase):
    def test_parse_97_and_0_97(self) -> None:
        self.assertEqual(parse_brute_price("97"), 97)
        self.assertEqual(parse_brute_price("0.97"), 97)
        self.assertEqual(parse_brute_price("95"), 95)
        self.assertEqual(parse_brute_price("0.95"), 95)

    def test_parse_rejects_over_max(self) -> None:
        with self.assertRaises(Exception):
            parse_brute_price("99")

    def test_default_brute_is_97(self) -> None:
        argv = [
            "kalshi_broadcast_word_trader.py",
            "--prod",
            "KXWORLDNEWSMENTION-26OCT14",
            "--brute-force",
        ]
        with mock.patch("sys.argv", argv):
            args = parse_args()
        self.assertTrue(args.brute_force)
        self.assertIsNone(args.brute_price)
        self.assertEqual(brute_yes_limit_cents(args), 97)
        self.assertTrue(
            is_brute_force_yes_buy(args, side="yes", trade_action="buy")
        )
        self.assertFalse(
            is_brute_force_yes_buy(args, side="no", trade_action="buy")
        )

    def test_brute_price_overrides_and_implies_brute_force(self) -> None:
        argv = [
            "kalshi_broadcast_word_trader.py",
            "--prod",
            "KXWORLDNEWSMENTION-26OCT14",
            "--brute-price",
            "90",
        ]
        with mock.patch("sys.argv", argv):
            args = parse_args()
        self.assertTrue(args.brute_force)
        self.assertEqual(args.brute_price, 90)
        self.assertEqual(brute_yes_limit_cents(args), 90)
        self.assertTrue(
            is_brute_force_yes_buy(args, side="yes", trade_action="buy")
        )
        self.assertFalse(
            is_brute_force_yes_buy(args, side="no", trade_action="buy")
        )
        self.assertFalse(
            is_brute_force_yes_buy(args, side="yes", trade_action="sell")
        )

    def test_namespace_default_without_price(self) -> None:
        args = SimpleNamespace(brute_force=True, brute_price=None)
        self.assertEqual(brute_yes_limit_cents(args), 97)


if __name__ == "__main__":
    unittest.main()

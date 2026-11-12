#!/usr/bin/env python3
"""q then Enter is quit; Q-word catalogs need --enable-q-word."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from kalshi_broadcast_word_trader import (
    catalog_q_words,
    enforce_q_word_safety,
    is_quit_enter,
    parse_args,
)


class TestBroadcastQQuit(unittest.TestCase):
    def test_q_enter_is_quit_token(self) -> None:
        self.assertTrue(is_quit_enter(raw_token="q", recent_norm="q"))
        self.assertTrue(is_quit_enter(raw_token="Q", recent_norm="measles q"))
        self.assertFalse(is_quit_enter(raw_token="qa", recent_norm="qa"))
        self.assertFalse(is_quit_enter(raw_token="qatar", recent_norm="qatar"))

    def test_catalog_q_words(self) -> None:
        markets = [
            {"ticker": "KX-QAT", "yes_sub_title": "Qatar"},
            {"ticker": "KX-TAX", "yes_sub_title": "tax"},
            {"ticker": "KX-QUIN", "yes_sub_title": "Quinn / Quinn Murphy"},
        ]
        self.assertEqual(catalog_q_words(markets), ["Qatar", "Quinn / Quinn Murphy"])

    def test_no_q_words_is_empty(self) -> None:
        self.assertEqual(catalog_q_words([{"ticker": "KX-TAX", "yes_sub_title": "tax"}]), [])

    def test_enforce_blocks_without_flag(self) -> None:
        args = SimpleNamespace(enable_q_word=False)
        markets = [{"ticker": "KX-QAT", "yes_sub_title": "Qatar"}]
        with mock.patch("kalshi_broadcast_word_trader.safe_print"):
            with self.assertRaises(SystemExit) as raised:
                enforce_q_word_safety(markets, args)
        self.assertIn("enable-q-word", str(raised.exception))

    def test_enforce_allows_with_flag(self) -> None:
        args = SimpleNamespace(enable_q_word=True)
        markets = [{"ticker": "KX-QAT", "yes_sub_title": "Qatar"}]
        with mock.patch("kalshi_broadcast_word_trader.safe_print"):
            enforce_q_word_safety(markets, args)

    def test_parse_enable_q_word(self) -> None:
        argv = [
            "kalshi_broadcast_word_trader.py",
            "kxworldnewsmention-26nov12",
            "--prod",
            "--enable-q-word",
        ]
        with mock.patch("sys.argv", argv):
            args = parse_args()
        self.assertTrue(args.enable_q_word)


if __name__ == "__main__":
    unittest.main()

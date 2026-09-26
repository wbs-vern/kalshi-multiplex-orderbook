#!/usr/bin/env python3
"""Prompt palettes. No TTY required."""

from __future__ import annotations

import argparse
import unittest

from kalshi_sports_trader import format_game_stats, handle_prompt_line, make_headless_state
from sports_engine.term_color import RESET, color_order_echo, fill_role, paint
from tests.test_sports_ncaaf import args, fixture


class TestPromptColor(unittest.TestCase):
    def test_paint_off_is_plain(self) -> None:
        ns = argparse.Namespace(palette="cool", color="never")
        self.assertEqual(paint(ns, "live", "LIVE"), "LIVE")

    def test_game_ticker_and_ready_use_palette(self) -> None:
        state = make_headless_state(
            seed_series="KXNCAAFGAME",
            game_code="26SEP26MISSFLA",
            rows=fixture(),
            args=args(),
        )
        state.script_mode = False
        state.args.palette = "cool"
        state.args.color = "always"
        state.args._color = True
        state.args.live = True
        ticker = format_game_stats(state)
        self.assertIn("Q1", ticker)
        self.assertIn("MISS", ticker)
        self.assertIn("FLA", ticker)
        self.assertIn("LIVE", ticker)
        self.assertIn(RESET, ticker)
        armed = handle_prompt_line(state, "f td")
        self.assertTrue(any("READY" in line for line in armed))
        self.assertTrue(any("c cancels" in line for line in armed))
        self.assertTrue(any(RESET in line for line in armed))

    def test_status_fill_roles(self) -> None:
        self.assertEqual(fill_role(0, 20), "fill_zero")
        self.assertEqual(fill_role(5, 20), "fill_low")
        self.assertEqual(fill_role(10, 20), "fill_mid")
        self.assertEqual(fill_role(20, 20), "fill_full")
        ns = argparse.Namespace(palette="cool", color="always", _color=True)
        zero = color_order_echo(
            ns,
            "ORDER STATUS: LIVE SENT HTTP=201 BUY NO X count=20 limit=99c filled=0/20",
        )
        full = color_order_echo(
            ns,
            "ORDER STATUS: LIVE SENT HTTP=201 BUY YES X count=20 limit=99c filled=20/20",
        )
        submitting = color_order_echo(ns, "ORDER SUBMITTING: LIVE BUY NO X count=20")
        self.assertIn("filled=0/20", zero)
        self.assertIn("filled=20/20", full)
        self.assertNotEqual(zero, full)
        self.assertIn(RESET, zero)
        self.assertIn("ORDER SUBMITTING", submitting)


if __name__ == "__main__":
    unittest.main()

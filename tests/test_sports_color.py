#!/usr/bin/env python3
"""Prompt palettes. No TTY required."""

from __future__ import annotations

import argparse
import unittest

from kalshi_sports_trader import format_game_stats, handle_prompt_line, make_headless_state
from sports_engine.term_color import RESET, paint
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


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Ctrl-R board rows: word + book, no ticker/position/ws_age."""

from __future__ import annotations

import unittest

import re

from kalshi_broadcast_word_trader import (
    format_aligned_open_market_prob_lines,
    format_open_market_prob_line,
    format_trade_control_board_line,
    format_trade_control_board_lines,
)


def _plain(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _pipe_cols(text: str) -> list[int]:
    return [index for index, char in enumerate(_plain(text)) if char == "|"]


class TestBroadcastBoardLine(unittest.TestCase):
    def test_board_line_omits_ticker_position_and_ws_age(self) -> None:
        market = {
            "ticker": "KXWORLDNEWSMENTION-26NOV11-BESS",
            "yes_sub_title": "Bessent",
            "custom_strike": {"Word": "Bessent"},
        }
        book = "YES bid=58¢x18.5 ask=60¢x35 spr=2¢ | NO bid=40¢x35 ask=42¢x18.5 spr=2¢"
        line = format_trade_control_board_line(market, book)
        self.assertEqual(line, f"  Bessent | {book}")
        self.assertNotIn("[", line)
        self.assertNotIn("position=", line)
        self.assertNotIn("ws_age", line)
        self.assertNotIn("KXWORLDNEWSMENTION", line)

    def test_disqualified_suffix_stays(self) -> None:
        market = {"ticker": "KX-CHIN", "yes_sub_title": "China / Chinese"}
        line = format_trade_control_board_line(market, "YES bid=84¢", disqualified=True)
        self.assertEqual(line, "  China / Chinese | YES bid=84¢ | DISQUALIFIED")
        self.assertNotIn("KX-CHIN", line)

    def test_open_markets_row_drops_ticker_and_pipes_yes(self) -> None:
        market = {
            "ticker": "KXWORLDNEWSMENTION-26NOV12-AI",
            "yes_sub_title": "AI / Artificial Intelligence",
        }
        summary = "YES=76.5¢ NO≈23.5¢ | YES bid=75¢x5 ask=78¢x35 spr=3¢ | NO bid=22¢x35 ask=25¢x5 spr=3¢"
        line = format_open_market_prob_line(market, summary)
        self.assertEqual(
            line,
            "  • AI / Artificial Intelligence | YES=76.5¢ NO≈23.5¢ | YES bid=75¢x5 ask=78¢x35 spr=3¢ | NO bid=22¢x35 ask=25¢x5 spr=3¢",
        )
        self.assertNotIn("[", line)
        self.assertNotIn("KXWORLDNEWSMENTION", line)

    def test_open_markets_pipes_line_up(self) -> None:
        lines = format_aligned_open_market_prob_lines(
            [
                (
                    "AI / Artificial Intelligence",
                    "YES=76.5¢ NO≈23.5¢ | YES bid=75¢x5 ask=78¢x35 spr=3¢ | NO bid=22¢x35 ask=25¢x5 spr=3¢",
                    "",
                ),
                (
                    "ICE",
                    "YES=24¢ NO≈76¢ | YES bid=21¢x45.05 ask=27¢x3.96 spr=6¢ | NO bid=73¢x3.96 ask=79¢x45.05 spr=6¢",
                    "cdc note",
                ),
            ]
        )
        market_rows = [line for line in lines if line.startswith("  • ")]
        self.assertEqual(len(market_rows), 2)
        self.assertEqual(_pipe_cols(market_rows[0]), _pipe_cols(market_rows[1]))
        self.assertGreater(len(_pipe_cols(market_rows[0])), 1)
        self.assertTrue(any(line.startswith("     cdc note") for line in lines))

    def test_note_is_indented_under_word(self) -> None:
        market = {
            "ticker": "KXWORLDNEWSMENTION-26NOV11-BESS",
            "yes_sub_title": "Bessent",
            "custom_strike": {"Word": "Bessent"},
        }
        lines = format_trade_control_board_lines(
            market,
            "YES bid=58¢",
            note="treasury secretary moved to secure location due to iran",
        )
        self.assertEqual(
            lines,
            [
                "  Bessent | YES bid=58¢",
                "     treasury secretary moved to secure location due to iran",
            ],
        )


if __name__ == "__main__":
    unittest.main()

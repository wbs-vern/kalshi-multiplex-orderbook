#!/usr/bin/env python3
"""Command-deck mention letter pad and demo YES submit."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from command_deck.mention import filter_words, next_letters, repeat_need
from command_deck.mode import brute_default, slippage_no_default, slippage_yes_default
from command_deck.word import word_argv


WORDS = [
    "AI / Artificial Intelligence",
    "NATO",
    "Netanyahu",
    "Taiwan",
    "Trump",
]


class TestLetterPad(unittest.TestCase):
    def test_first_letters(self) -> None:
        self.assertEqual(next_letters(WORDS, ""), ["A", "N", "T"])

    def test_prefix_narrows(self) -> None:
        self.assertEqual(next_letters(WORDS, "N"), ["A", "E"])
        self.assertEqual(filter_words(WORDS, "N"), ["NATO", "Netanyahu"])
        self.assertEqual(filter_words(WORDS, "Ne"), ["Netanyahu"])

    def test_repeat_need_parses_n_plus_times(self) -> None:
        self.assertEqual(repeat_need("Trump"), 1)
        self.assertEqual(repeat_need("Trump (5+ times)"), 5)
        self.assertEqual(repeat_need("AI / Artificial Intelligence (3+ times)"), 3)

    def test_cli_trade_defaults_from_env(self) -> None:
        os.environ["COMMAND_DECK_BRUTE"] = "1"
        os.environ["COMMAND_DECK_SLIPPAGE_YES"] = "12"
        os.environ["COMMAND_DECK_SLIPPAGE_NO"] = "7"
        self.assertTrue(brute_default())
        self.assertEqual(slippage_yes_default(), 12)
        self.assertEqual(slippage_no_default(), 7)
        os.environ["COMMAND_DECK_BRUTE"] = "0"
        os.environ["COMMAND_DECK_SLIPPAGE_YES"] = "60"
        os.environ["COMMAND_DECK_SLIPPAGE_NO"] = "60"
        self.assertFalse(brute_default())

    def test_word_argv_count_defaults_to_one(self) -> None:
        demo = word_argv("kxworldnewsmention-26oct14", live=False)
        self.assertEqual(demo[demo.index("--count-yes") + 1], "1")
        self.assertNotIn("--live", demo)
        live = word_argv("kxworldnewsmention-26oct14", live=True, brute_force=True, count_yes=1)
        self.assertIn("--live", live)
        self.assertIn("--brute-force", live)


class TestWordBuyApi(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["COMMAND_DECK_MODE"] = "word"
        os.environ["COMMAND_DECK_PROD"] = "0"

    def test_words_endpoint_and_demo_buy(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from command_deck.app import app
        except ImportError:
            self.skipTest("fastapi not installed")
        rows = [
            {"word": "NATO", "ticker": "KXWORLDNEWSMENTION-26OCT14-NATO"},
            {"word": "Trump", "ticker": "KXWORLDNEWSMENTION-26OCT14-TRUMP"},
        ]
        with mock.patch("command_deck.app.load_event_words", return_value=rows), mock.patch(
            "command_deck.app.buy_yes",
            return_value={
                "ok": True,
                "live": False,
                "word": "NATO",
                "ticker": rows[0]["ticker"],
                "count": 1,
                "brute_force": True,
                "status": "DRY RUN BUY YES NATO count=1 BRUTE 97c",
                "filled_count": 0,
                "details": {},
            },
        ):
            client = TestClient(app)
            res = client.get("/api/mentions/kxworldnewsmention-26oct14/words")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["count"], 2)
            self.assertEqual(data["letters"], ["N", "T"])
            buy = client.post(
                "/api/word/buy",
                json={
                    "market": "kxworldnewsmention-26oct14",
                    "ticker": rows[0]["ticker"],
                    "live": False,
                    "brute_force": True,
                    "count_yes": 1,
                },
            )
            self.assertEqual(buy.status_code, 200)
            body = buy.json()
            self.assertTrue(body["ok"])
            self.assertFalse(body["live"])
            self.assertIn("DRY RUN", body["status"])

    def test_live_buy_blocked_without_prod(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from command_deck.app import app
        except ImportError:
            self.skipTest("fastapi not installed")
        client = TestClient(app)
        res = client.post(
            "/api/word/buy",
            json={
                "market": "kxworldnewsmention-26oct14",
                "ticker": "KXWORLDNEWSMENTION-26OCT14-NATO",
                "live": True,
                "count_yes": 1,
            },
        )
        self.assertEqual(res.status_code, 400)


if __name__ == "__main__":
    unittest.main()

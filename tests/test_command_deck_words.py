#!/usr/bin/env python3
"""Command-deck mention letter pad and demo YES submit."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from command_deck.mention import filter_words, next_letters, repeat_need
from command_deck.mode import (
    brute_default,
    brute_price_default,
    count_no_default,
    count_yes_default,
    include_letters_default,
    kalshi_env_default,
    live_enabled,
    live_only_default,
    slippage_no_default,
    slippage_yes_default,
)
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
        os.environ.pop("COMMAND_DECK_BRUTE_PRICE", None)
        self.assertFalse(brute_default())
        os.environ["COMMAND_DECK_BRUTE_PRICE"] = "90"
        self.assertEqual(brute_price_default(), 90)
        self.assertTrue(brute_default())
        os.environ.pop("COMMAND_DECK_BRUTE_PRICE", None)
        self.assertFalse(brute_default())
        os.environ["COMMAND_DECK_COUNT_YES"] = "10"
        os.environ["COMMAND_DECK_COUNT_NO"] = "3"
        self.assertEqual(count_yes_default(), 10)
        self.assertEqual(count_no_default(), 3)
        os.environ.pop("COMMAND_DECK_COUNT_YES", None)
        os.environ.pop("COMMAND_DECK_COUNT_NO", None)
        self.assertEqual(count_yes_default(), 1)
        self.assertEqual(count_no_default(), 1)
        os.environ.pop("COMMAND_DECK_INCLUDE_LETTERS", None)
        self.assertFalse(include_letters_default())
        os.environ["COMMAND_DECK_INCLUDE_LETTERS"] = "1"
        self.assertTrue(include_letters_default())
        os.environ.pop("COMMAND_DECK_INCLUDE_LETTERS", None)
        os.environ.pop("COMMAND_DECK_LIVE", None)
        os.environ.pop("COMMAND_DECK_PROD", None)
        os.environ["COMMAND_DECK_KALSHI_ENV"] = "prod"
        self.assertEqual(kalshi_env_default(), "prod")
        self.assertFalse(live_only_default())
        self.assertFalse(live_enabled())
        os.environ["COMMAND_DECK_LIVE"] = "1"
        self.assertTrue(live_only_default())
        self.assertTrue(live_enabled())
        os.environ.pop("COMMAND_DECK_LIVE", None)
        os.environ["COMMAND_DECK_KALSHI_ENV"] = "demo"
        self.assertEqual(kalshi_env_default(), "demo")
        os.environ.pop("COMMAND_DECK_KALSHI_ENV", None)
        os.environ["COMMAND_DECK_EVENT"] = "kxmelaniamention-26oct19"
        from command_deck.mode import event_default
        from command_deck.catalog import list_mentions

        self.assertEqual(event_default(), "kxmelaniamention-26oct19")
        pinned = list_mentions()
        self.assertEqual(len(pinned["games"]), 1)
        self.assertEqual(pinned["games"][0]["id"], "kxmelaniamention-26oct19")
        self.assertEqual(pinned["pinned"], "kxmelaniamention-26oct19")
        os.environ.pop("COMMAND_DECK_EVENT", None)

    def test_word_argv_count_defaults_to_one(self) -> None:
        demo = word_argv("kxworldnewsmention-26oct14", live=False, kalshi_env="prod")
        self.assertEqual(demo[demo.index("--count-yes") + 1], "1")
        self.assertIn("--prod", demo)
        self.assertNotIn("--live", demo)
        demo_env = word_argv("kxworldnewsmention-26oct14", live=False, kalshi_env="demo")
        self.assertIn("--demo", demo_env)
        self.assertNotIn("--live", demo_env)
        live = word_argv("kxworldnewsmention-26oct14", live=True, brute_force=True, count_yes=1, kalshi_env="prod")
        self.assertIn("--live", live)
        self.assertIn("--prod", live)
        live_demo = word_argv("kxworldnewsmention-26oct14", live=True, kalshi_env="demo")
        self.assertIn("--demo", live_demo)
        self.assertIn("--live", live_demo)
        self.assertIn("--brute-force", live)
        self.assertNotIn("--brute-price", live)
        self.assertNotIn("--slippage-yes", live)
        self.assertEqual(live[live.index("--slippage-no") + 1], "60")
        priced = word_argv(
            "kxworldnewsmention-26oct14",
            brute_price=90,
        )
        self.assertIn("--brute-force", priced)
        self.assertEqual(priced[priced.index("--brute-price") + 1], "90")


class TestWordBuyApi(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["COMMAND_DECK_MODE"] = "word"
        os.environ["COMMAND_DECK_LIVE"] = "0"
        os.environ["COMMAND_DECK_AUTH"] = "0"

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

    def test_empty_market_filter_is_empty_pad_not_crash(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from command_deck.app import app
            from command_deck.sports import SportsError
        except ImportError:
            self.skipTest("fastapi not installed")
        err = SportsError(
            "Market filter matched 0 active markets.\n"
            "Filter prefix(es): KXBERNIEMENTION-26OCT18-"
        )
        with mock.patch("command_deck.app.load_event_words", side_effect=err):
            client = TestClient(app)
            words = client.get("/api/mentions/kxberniemention-26oct18/words")
            prune = client.get("/api/mentions/kxberniemention-26oct18/prune")
        self.assertEqual(words.status_code, 200)
        self.assertTrue(words.json()["empty"])
        self.assertEqual(words.json()["count"], 0)
        self.assertIn("0 active markets", words.json()["detail"])
        self.assertEqual(prune.status_code, 200)
        self.assertTrue(prune.json()["empty"])

    def test_open_turns_systemexit_into_sportserror(self) -> None:
        from command_deck.mention import WordSession
        from command_deck.sports import SportsError

        session = WordSession()
        fake_args = mock.Mock()
        fake_args.log_file = None
        fake_args.api_log_file = None
        fake_args.kalshi_env = "prod"
        with mock.patch(
            "command_deck.mention._parse_trader_argv", return_value=fake_args
        ), mock.patch(
            "kalshi_broadcast_word_trader.setup_runtime_api_helpers"
        ), mock.patch(
            "kalshi_broadcast_word_trader.resolve_auth_settings"
        ), mock.patch(
            "kalshi_broadcast_word_trader.load_current_markets",
            side_effect=SystemExit(
                "Market filter matched 0 active markets.\n"
                "Filter prefix(es): KXBERNIEMENTION-26OCT18-"
            ),
        ):
            with self.assertRaises(SportsError) as caught:
                session.open("kxberniemention-26oct18")
        self.assertIn("0 active markets", str(caught.exception))

    def test_drop_ticker_removes_row(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.rows = [
            {"word": "NATO", "ticker": "T-NATO"},
            {"word": "Trump", "ticker": "T-TRUMP"},
        ]
        session.markets = {"T-NATO": {"ticker": "T-NATO"}, "T-TRUMP": {"ticker": "T-TRUMP"}}
        gone = session.drop_ticker("t-nato", "heard")
        self.assertEqual(gone["word"], "NATO")
        self.assertTrue(gone["gone"])
        self.assertEqual([row["ticker"] for row in session.rows], ["T-NATO", "T-TRUMP"])
        self.assertTrue(session.rows[0]["gone"])
        self.assertIn("T-NATO", session.markets)
        self.assertIn("T-NATO", session.heard_tickers)
        self.assertIsNone(session.drop_ticker("t-nato", "heard"))

    def test_disqualify_drops_without_order(self) -> None:
        from command_deck.mention import WordSession, disqualify

        session = WordSession()
        session.event_id = "kxworldnewsmention-26oct14"
        session.rows = [{"word": "NATO", "ticker": "T-NATO"}]
        session.markets = {"T-NATO": {"ticker": "T-NATO"}}
        with mock.patch("command_deck.mention.SESSION", session):
            body = disqualify("kxworldnewsmention-26oct14", "t-nato")
        self.assertTrue(body["removed"])
        self.assertEqual(body["reason"], "disqualify")
        self.assertEqual(len(session.rows), 1)
        self.assertTrue(session.rows[0]["gone"])
        self.assertEqual(session.rows[0]["reason"], "disqualify")
        self.assertIn("T-NATO", session.disqualified_tickers)
        self.assertNotIn("T-NATO", session.heard_tickers)

    def test_prune_drops_yes_at_99(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.args = object()
        session.rows = [
            {"word": "AI", "ticker": "T-AI"},
            {"word": "NATO", "ticker": "T-NATO"},
        ]
        session.markets = {
            "T-AI": {"ticker": "T-AI"},
            "T-NATO": {"ticker": "T-NATO"},
        }

        def fake_quote(_args, market):
            if market["ticker"] == "T-AI":
                return {"yes_bid_cents": 99, "mid_yes_cents": 99}
            return {"yes_bid_cents": 40, "mid_yes_cents": 41}

        with mock.patch(
            "kalshi_broadcast_word_trader.latest_quote_for_market",
            fake_quote,
        ):
            dropped = session.prune_finished_yes(99)
        self.assertEqual([row["ticker"] for row in dropped], ["T-AI"])
        self.assertEqual(dropped[0]["reason"], "yes_99")
        self.assertEqual([row["ticker"] for row in session.rows], ["T-AI", "T-NATO"])
        self.assertTrue(session.rows[0]["gone"])

    def test_remaining_rows_include_yes_ask(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.args = object()
        session.rows = [{"word": "AI", "ticker": "T-AI"}]
        session.markets = {"T-AI": {"ticker": "T-AI"}}

        def fake_quote(_args, _market):
            return {"yes_bid_cents": 12, "yes_ask_cents": 14}

        with mock.patch(
            "kalshi_broadcast_word_trader.latest_quote_for_market",
            fake_quote,
        ), mock.patch(
            "kalshi_broadcast_word_trader.quote_yes_low_finish_cents",
            return_value=12,
        ):
            session.prune_finished()
        row = session.remaining_rows()[0]
        self.assertEqual(row["yes_bid"], 12)
        self.assertEqual(row["yes_ask"], 14)

    def test_prune_drops_yes_ask_99_even_with_lower_bid(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.args = object()
        session.rows = [{"word": "AI", "ticker": "T-AI"}]
        session.markets = {"T-AI": {"ticker": "T-AI"}}

        def fake_quote(_args, _market):
            return {"yes_bid_cents": 40, "yes_ask_cents": 99.0, "mid_yes_cents": 69.5}

        with mock.patch(
            "kalshi_broadcast_word_trader.latest_quote_for_market",
            fake_quote,
        ):
            dropped = session.prune_finished()
        self.assertEqual([row["ticker"] for row in dropped], ["T-AI"])
        self.assertEqual(dropped[0]["reason"], "yes_99")
        self.assertEqual(len(session.rows), 1)
        self.assertTrue(session.rows[0]["gone"])

    def test_prune_drops_no_at_yes_1(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.args = object()
        session.rows = [
            {"word": "AI", "ticker": "T-AI"},
            {"word": "NATO", "ticker": "T-NATO"},
        ]
        session.markets = {
            "T-AI": {"ticker": "T-AI"},
            "T-NATO": {"ticker": "T-NATO"},
        }

        def fake_quote(_args, market):
            if market["ticker"] == "T-AI":
                return {"yes_ask_cents": 1, "mid_yes_cents": 1}
            return {"yes_bid_cents": 40, "mid_yes_cents": 41, "yes_ask_cents": 42}

        with mock.patch(
            "kalshi_broadcast_word_trader.latest_quote_for_market",
            fake_quote,
        ):
            dropped = session.prune_finished()
        self.assertEqual([row["ticker"] for row in dropped], ["T-AI"])
        self.assertEqual(dropped[0]["reason"], "no_1")
        self.assertEqual([row["ticker"] for row in session.rows], ["T-AI", "T-NATO"])
        self.assertTrue(session.rows[0]["gone"])

    def test_end_preview_skips_heard_and_disqualified(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.args = object()
        session.rows = [
            {"word": "Keep", "ticker": "T-KEEP"},
            {"word": "SkipD", "ticker": "T-D"},
            {"word": "SkipH", "ticker": "T-H"},
        ]
        session.markets = {
            "T-KEEP": {"ticker": "T-KEEP"},
            "T-D": {"ticker": "T-D"},
            "T-H": {"ticker": "T-H"},
        }
        session.disqualified_tickers = {"T-D"}
        session.heard_tickers = {"T-H"}

        with mock.patch.object(session, "prune_finished", return_value=[]), mock.patch(
            "kalshi_broadcast_word_trader.should_queue_end_no_order",
            return_value=(True, "ok", {"no_ask_cents": 12}, 20),
        ), mock.patch(
            "kalshi_broadcast_word_trader.market_word",
            lambda market: market["ticker"],
        ), mock.patch(
            "kalshi_broadcast_word_trader.end_no_queue_sort_key",
            lambda item, mode: item["ticker"],
        ):
            body = session.end_preview()
        self.assertEqual([row["ticker"] for row in body["candidates"]], ["T-KEEP"])
        reasons = {row["ticker"]: row["reason"] for row in body["skipped"]}
        self.assertEqual(reasons["T-D"], "disqualified")
        self.assertEqual(reasons["T-H"], "heard")

    def test_sweep_nos_dry_run_buys_no_not_yes(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.args = mock.Mock(api_host="https://example")
        session.rows = [{"word": "Keep", "ticker": "T-KEEP"}]
        session.markets = {"T-KEEP": {"ticker": "T-KEEP"}}
        placed: list[dict] = []

        def fake_place(**kwargs):
            placed.append(kwargs)
            return True, "DRY RUN BUY NO Keep", {"filled_count": 0}

        with mock.patch.object(session, "prune_finished", return_value=[]), mock.patch(
            "kalshi_broadcast_word_trader.should_queue_end_no_order",
            return_value=(True, "ok", {"no_ask_cents": 12}, 20),
        ), mock.patch(
            "kalshi_broadcast_word_trader.market_word",
            lambda _market: "Keep",
        ), mock.patch(
            "kalshi_broadcast_word_trader.end_no_queue_sort_key",
            lambda item, mode: 0,
        ), mock.patch(
            "kalshi_broadcast_word_trader.place_order_for_market",
            fake_place,
        ), mock.patch("kalshi_broadcast_word_trader.flush_deferred_logs"):
            body = session.sweep_nos(live=False, count_no=3, slippage_no=60)
        self.assertEqual(body["queued"], 1)
        self.assertEqual(placed[0]["side"], "no")
        self.assertEqual(placed[0]["count_override"], 3)
        self.assertFalse(placed[0]["args"].brute_force)
        self.assertEqual(len(session.rows), 1)
        self.assertTrue(session.rows[0]["gone"])
        self.assertEqual(session.rows[0]["reason"], "end_no")

    def test_sweep_requires_confirm_and_prod_for_live(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from command_deck.app import app
        except ImportError:
            self.skipTest("fastapi not installed")
        os.environ["COMMAND_DECK_AUTH"] = "0"
        os.environ["COMMAND_DECK_LIVE"] = "0"
        client = TestClient(app)
        missing = client.post(
            "/api/word/sweep-nos",
            json={"market": "kxworldnewsmention-26oct14", "confirm": False},
        )
        self.assertEqual(missing.status_code, 400)
        live = client.post(
            "/api/word/sweep-nos",
            json={
                "market": "kxworldnewsmention-26oct14",
                "confirm": True,
                "live": True,
            },
        )
        self.assertEqual(live.status_code, 400)
        self.assertIn("LIVE requires", live.json()["detail"])

    def test_open_reuses_same_event_until_force(self) -> None:
        from command_deck.mention import WordSession

        session = WordSession()
        session.event_id = "kxworldnewsmention-26oct19"
        session.rows = [{"word": "A", "ticker": "T-A"}]
        with mock.patch.object(session, "stop") as stop:
            out = session.open("kxworldnewsmention-26oct19")
            stop.assert_not_called()
            self.assertEqual(out[0]["ticker"], "T-A")

    def test_pty_and_pad_sessions_are_distinct(self) -> None:
        from command_deck.app import TERM, WORDS

        self.assertTrue(hasattr(TERM, "start_argv"))
        self.assertTrue(hasattr(WORDS, "open"))
        self.assertIsNot(TERM, WORDS)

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

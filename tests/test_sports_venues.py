#!/usr/bin/env python3
"""Canonical intents + Polymarket dry-run venue. No network."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from kalshi_sports_trader import handle_prompt_line, make_headless_state
from sports_engine.intents import (
    KIND_FIRST_10,
    KIND_OVERTIME,
    KIND_PERIOD_TOTAL,
    KIND_PERIOD_WINNER,
    infer_intent,
)
from sports_engine.models import BetSide
from sports_engine.venues.polymarket import PolymarketVenue, classify_polymarket_market
from sports_engine.venues.router import parse_backend_names
from tests.test_sports_nhl import args as nhl_args
from tests.test_sports_nhl import fixture as nhl_fixture


def _row(ticker, series, title, floor=None, game="26OCT01FLASJ"):
    raw = {}
    if floor is not None:
        raw["floor_strike"] = floor
    return SimpleNamespace(
        ticker=ticker,
        title=title,
        series_ticker=series,
        yes_sub_title=title,
        raw=raw,
        event_ticker=f"{series}-{game}",
    )


class TestIntents(unittest.TestCase):
    def test_nhl_period_total_and_winner(self) -> None:
        over = infer_intent(
            _row("KXNHL1PTOTAL-26OCT01FLASJ-1", "KXNHL1PTOTAL", "Over 0.5", 0.5),
            "yes",
            game_code="26OCT01FLASJ",
        )
        self.assertEqual(over.kind, KIND_PERIOD_TOTAL)
        self.assertEqual(over.period, 1)
        self.assertEqual(over.floor, 0.5)
        self.assertEqual(over.sport, "nhl")
        win = infer_intent(
            _row("KXNHL1P-26OCT01FLASJ-FLA", "KXNHL1P", "Florida wins the 1st period"),
            "yes",
            game_code="26OCT01FLASJ",
        )
        self.assertEqual(win.kind, KIND_PERIOD_WINNER)
        self.assertEqual(win.team, "FLA")

    def test_ot_and_f10(self) -> None:
        ot = infer_intent(
            _row("KXNHLOT-26OCT01FLASJ-1", "KXNHLOT", "overtime", 0.5),
            "yes",
        )
        self.assertEqual(ot.kind, KIND_OVERTIME)
        f10 = infer_intent(
            _row("KXNHLF10G-26OCT01FLASJ-Y", "KXNHLF10G", "first 10"),
            "yes",
        )
        self.assertEqual(f10.kind, KIND_FIRST_10)


class TestPolymarketVenue(unittest.TestCase):
    def test_classify_period_total(self) -> None:
        market = classify_polymarket_market(
            {
                "slug": "fla-sj-p1-over-05",
                "question": "1st period over 0.5 goals?",
                "sportsMarketType": "TOTAL",
                "line": 0.5,
            },
            sport="nhl",
        )
        self.assertEqual(market.kind, KIND_PERIOD_TOTAL)
        self.assertEqual(market.period, 1)
        self.assertEqual(market.floor, 0.5)

    def test_resolve_and_missing(self) -> None:
        venue = PolymarketVenue(
            [
                classify_polymarket_market(
                    {
                        "slug": "fla-sj-p1-over-05",
                        "question": "1st period over 0.5 goals?",
                        "sportsMarketType": "TOTAL",
                        "line": 0.5,
                    },
                    sport="nhl",
                )
            ],
            sport="nhl",
        )
        hit_intent = infer_intent(
            _row("KXNHL1PTOTAL-26OCT01FLASJ-1", "KXNHL1PTOTAL", "Over 0.5", 0.5),
            BetSide.YES,
            game_code="26OCT01FLASJ",
        )
        resolved = venue.resolve(hit_intent)
        assert resolved is not None
        self.assertEqual(resolved.market_id, "fla-sj-p1-over-05")
        result = venue.submit(hit_intent, resolved, quantity=1, live=True)
        self.assertTrue(result.dry_run)
        self.assertIn("DRY-RUN", result.note)
        self.assertIn("live ignored", result.note)
        miss = infer_intent(
            _row("KXNHLOT-26OCT01FLASJ-1", "KXNHLOT", "overtime", 0.5),
            BetSide.YES,
        )
        self.assertIsNone(venue.resolve(miss))
        skipped = venue.skip_missing(miss)
        self.assertEqual(skipped.status, "skipped")
        self.assertIn("no market", skipped.note)

    def test_all_backend_fans_out_without_failing(self) -> None:
        self.assertEqual(parse_backend_names("all"), ("kalshi", "polymarket"))
        payload = {
            "markets": [
                {
                    "slug": "fla-sj-p1-over-05",
                    "question": "1st period over 0.5 goals?",
                    "sportsMarketType": "TOTAL",
                    "line": 0.5,
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "poly.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            ns = nhl_args()
            ns.backend = "all"
            ns.polymarket_markets = str(path)
            state = make_headless_state(
                seed_series="KXNHLGAME",
                game_code="26OCT01FLASJ",
                rows=nhl_fixture(),
                args=ns,
            )
            state.script_mode = False
            handle_prompt_line(state, "fl g")
            sent = handle_prompt_line(state, "")
            blob = "\n".join(sent)
            self.assertIn("POLYMARKET", blob)
            self.assertTrue(
                "POLYMARKET DRY-RUN" in blob or "POLYMARKET SKIPPED" in blob
            )
            self.assertIn("polymarket_submitted", state.confirm_report)
            total = int(state.confirm_report["polymarket_submitted"]) + int(
                state.confirm_report["polymarket_skipped"]
            )
            self.assertEqual(total, int(state.confirm_report["ready"]))


if __name__ == "__main__":
    unittest.main()

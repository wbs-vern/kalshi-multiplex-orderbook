#!/usr/bin/env python3
"""Candidate series lists. No network."""

from __future__ import annotations

import unittest
import urllib.error
from unittest.mock import patch

import io
from contextlib import redirect_stdout

from kalshi_sports_trader import (
    MarketRow,
    as_hit_counts,
    build_candidate_series,
    discover_game_markets,
    league_prefix_from_series,
    looks_season_long,
    print_discovery_text,
    series_hit_counts,
)
from sports_engine.catalog import ncaaf_sibling_codes


class TestDiscovery(unittest.TestCase):
    def test_ncaaf_sibling_codes_roll_utc_date(self) -> None:
        codes = ncaaf_sibling_codes("26OCT16FLATEX")
        self.assertEqual(codes[0], "26OCT16FLATEX")
        self.assertIn("26OCT17FLATEX", codes)
        self.assertIn("26OCT15FLATEX", codes)

    def test_discover_tries_sibling_ncaaf_date(self) -> None:
        def fake_fetch(_host: str, event_ticker: str, **_kwargs):
            if event_ticker == "KXNCAAFGAME-26OCT16FLATEX":
                return [
                    {
                        "ticker": "KXNCAAFGAME-26OCT16FLATEX-TEX",
                        "title": "Texas wins",
                        "event_ticker": event_ticker,
                        "status": "active",
                    }
                ]
            if event_ticker == "KXNCAAFSPREAD-26OCT17FLATEX":
                return [
                    {
                        "ticker": "KXNCAAFSPREAD-26OCT17FLATEX-TEX12",
                        "title": "Texas wins by over 11.5",
                        "event_ticker": event_ticker,
                        "status": "active",
                    }
                ]
            raise urllib.error.HTTPError(
                event_ticker, 404, "not found", hdrs=None, fp=io.BytesIO()
            )

        with patch("sports_trader.fetch_markets_for_event", side_effect=fake_fetch):
            rows, hits, errors = discover_game_markets(
                "https://unused.example",
                game_code="26OCT16FLATEX",
                statuses={"active"},
                candidate_series=["KXNCAAFGAME", "KXNCAAFSPREAD"],
                pause_s=0,
                game_codes=["26OCT16FLATEX", "26OCT17FLATEX", "26OCT15FLATEX"],
            )
        tickers = {row.ticker for row in rows}
        self.assertIn("KXNCAAFGAME-26OCT16FLATEX-TEX", tickers)
        self.assertIn("KXNCAAFSPREAD-26OCT17FLATEX-TEX12", tickers)
        self.assertEqual(hits["KXNCAAFGAME"], 1)
        self.assertEqual(hits["KXNCAAFSPREAD"], 1)
        self.assertEqual(errors, [])

    def test_ncaaf_is_not_moneyline_only(self) -> None:
        prefix = league_prefix_from_series("KXNCAAFGAME")
        self.assertEqual(prefix, "KXNCAAF")
        cands = build_candidate_series(
            "https://unused.example",
            league_prefix=prefix,
            seed_series="KXNCAAFGAME",
            explicit_series=None,
            include_season_long=False,
            scan_all_series=False,
        )
        self.assertIn("KXNCAAFGAME", cands)
        self.assertIn("KXNCAAFSPREAD", cands)
        self.assertIn("KXNCAAFTOTAL", cands)
        self.assertIn("KXNCAAF1QTOTAL", cands)
        self.assertIn("KXNCAAFOT", cands)
        self.assertGreater(len(cands), 10)

    def test_nfl_still_has_priority_list(self) -> None:
        cands = build_candidate_series(
            "https://unused.example",
            league_prefix="KXNFL",
            seed_series="KXNFLGAME",
            explicit_series=None,
            include_season_long=False,
            scan_all_series=False,
        )
        self.assertIn("KXNFLFIRSTTD", cands)
        self.assertIn("KXNFLFG", cands)

    def test_ot_is_game_scoped(self) -> None:
        self.assertFalse(looks_season_long("KXNCAAFOT"))
        self.assertFalse(looks_season_long("KXNCAAFSPREAD"))
        self.assertTrue(looks_season_long("KXNCAAFPLAYOFF"))

    def test_nhl_game_scoped_not_moneyline_only(self) -> None:
        prefix = league_prefix_from_series("KXNHLGAME")
        self.assertEqual(prefix, "KXNHL")
        cands = build_candidate_series(
            "https://unused.example",
            league_prefix=prefix,
            seed_series="KXNHLGAME",
            explicit_series=None,
            include_season_long=False,
            scan_all_series=False,
        )
        self.assertIn("KXNHLGAME", cands)
        self.assertIn("KXNHLSPREAD", cands)
        self.assertIn("KXNHL1P", cands)
        self.assertIn("KXNHL3PTOTAL", cands)
        self.assertIn("KXNHLOT", cands)
        self.assertIn("KXNHLF10G", cands)
        self.assertNotIn("KXNHLWINS", cands)
        self.assertFalse(looks_season_long("KXNHL1P"))
        self.assertFalse(looks_season_long("KXNHLOT"))
        self.assertFalse(looks_season_long("KXNHLF10G"))
        self.assertTrue(looks_season_long("KXNHLWINS"))
        self.assertTrue(looks_season_long("KXNHLSERIES"))
        self.assertTrue(looks_season_long("KXNHLMVP"))

    def test_use_cache_hits_list_prints_coverage(self) -> None:
        rows = [
            MarketRow(
                ticker="KXNHLGAME-26OCT01FLASJ-FLA",
                title="Florida wins",
                event_ticker="KXNHLGAME-26OCT01FLASJ",
                series_ticker="KXNHLGAME",
                status="active",
            ),
            MarketRow(
                ticker="KXNHLGAME-26OCT01FLASJ-SJ",
                title="San Jose wins",
                event_ticker="KXNHLGAME-26OCT01FLASJ",
                series_ticker="KXNHLGAME",
                status="active",
            ),
            MarketRow(
                ticker="KXNHLOT-26OCT01FLASJ-1",
                title="Game goes to overtime",
                event_ticker="KXNHLOT-26OCT01FLASJ",
                series_ticker="KXNHLOT",
                status="active",
            ),
        ]
        names = sorted({r.series_ticker for r in rows})
        counts = as_hit_counts(names, rows)
        self.assertEqual(counts["KXNHLGAME"], 2)
        self.assertEqual(counts["KXNHLOT"], 1)
        self.assertEqual(series_hit_counts(rows)["KXNHLGAME"], 2)
        buf = io.StringIO()
        with redirect_stdout(buf):
            print_discovery_text(
                seed_series="KXNHLGAME",
                game_code="26OCT01FLASJ",
                rows=rows,
                hits=names,
                errors=[],
                elapsed=0.0,
            )
        text = buf.getvalue()
        self.assertIn("Coverage by series:", text)
        self.assertIn("KXNHLGAME", text)
        self.assertIn("KXNHLOT", text)
        self.assertIn("series_hits: 2", text)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""NFL Polymarket qend: signed spreads, tt vs tt1h, ties. No network."""

from __future__ import annotations

import argparse
import unittest
from dataclasses import replace

from kalshi_sports_trader import (
    handle_prompt_line,
    make_headless_state,
    rows_from_polymarket_event,
)
from sports_engine.catalog import team_abbrev_from_row
from sports_engine.intents import KIND_TEAM_TOTAL, infer_intent
from sports_engine.models import BetSide, EventType, GameEvent, GameState, TeamStats
from sports_engine.strategies.quarter_end import preview_qend
from sports_engine.venues.polymarket import (
    classify_polymarket_market,
    series_for_market,
)
from sports_engine.venues.router import parse_backend_names


def _pt(line: float) -> str:
    whole, frac = divmod(int(round(line * 10)), 10)
    if frac == 5:
        return f"{whole}pt5"
    return f"{whole}pt0"


def _sides(long_abbr: str, short_abbr: str, line: float) -> list[dict]:
    return [
        {
            "long": True,
            "description": f"+{line:.2f}",
            "team": {"abbreviation": long_abbr.lower(), "name": long_abbr},
        },
        {
            "long": False,
            "description": f"-{line:.2f}",
            "team": {"abbreviation": short_abbr.lower(), "name": short_abbr},
        },
    ]


def _spread(period_slug: str, line: float, sports_type: str, title_team: str) -> dict:
    return {
        "slug": f"tsc-nfl-buf-lar-2026-10-12-{period_slug}-pos-{_pt(line)}",
        "title": f"{title_team} wins by over {line} points",
        "question": f"{title_team} wins by over {line} points",
        "sportsMarketType": sports_type,
        "line": line,
        "marketSides": _sides("BUF", "LAR", line),
    }


def _tt(kind: str, team: str, line: float, sports_type: str) -> dict:
    return {
        "slug": f"tsc-nfl-buf-lar-2026-10-12-{kind}-{team.lower()}-{_pt(line)}",
        "title": f"{team} team total over {line}",
        "question": f"{team} team total over {line}",
        "sportsMarketType": sports_type,
        "line": line,
        "marketSides": [
            {
                "long": True,
                "description": f"Over {line}",
                "team": {"abbreviation": team.lower(), "name": team},
            }
        ],
    }


def _winner(period_slug: str, sports_type: str, *, tie: bool = False) -> list[dict]:
    if tie:
        return [
            {
                "slug": f"tsc-nfl-buf-lar-2026-10-12-{period_slug}-winner-tie",
                "title": "Tie",
                "sportsMarketType": sports_type,
                "marketSides": [{"long": True, "description": "Tie"}],
            }
        ]
    return [
        {
            "slug": f"tsc-nfl-buf-lar-2026-10-12-{period_slug}-winner",
            "title": "Quarter winner",
            "sportsMarketType": sports_type,
            "marketSides": [
                {
                    "long": True,
                    "description": "BUF",
                    "team": {"abbreviation": "buf", "name": "BUF"},
                },
                {
                    "long": False,
                    "description": "LAR",
                    "team": {"abbreviation": "lar", "name": "LAR"},
                },
            ],
        }
    ]


def buf_lar_event() -> dict:
    markets: list[dict] = []
    markets.extend(_winner("1q", "football_team_first_quarter_winner"))
    markets.extend(_winner("2q", "football_team_second_quarter_winner"))
    for line in (0.5, 1.5, 2.5):
        markets.append(
            _spread("2q", line, "football_team_second_quarter_spread", "LAR")
        )
    for line in (1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5):
        markets.append(
            _spread("1h", line, "football_team_first_half_spread", "LAR")
        )
    for line in (13.5, 14.5, 16.5):
        markets.append(
            _tt("tt", "BUF", line, "football_team_full_game_total")
        )
    for line in (14.5, 16.5, 17.5, 19.5):
        markets.append(
            _tt("tt", "LAR", line, "football_team_full_game_total")
        )
    markets.append(
        _tt("tt1h", "BUF", 7.5, "football_team_first_half_total")
    )
    markets.append(
        _tt("tt1h", "LAR", 4.5, "football_team_first_half_total")
    )
    return {"slug": "nfl-buf-lar-2026-10-12", "markets": markets}


def _rows():
    return rows_from_polymarket_event(buf_lar_event(), sport="nfl")


def _state_q2_half() -> GameState:
    gs = GameState(
        game_code="nfl-buf-lar-2026-10-12",
        away="BUF",
        home="LAR",
        quarter=2,
        away_stats=TeamStats(score=3),
        home_stats=TeamStats(score=10),
        away_score_at_q_start=3,
        home_score_at_q_start=3,
    )
    return gs


class TestNflPolyQend(unittest.TestCase):
    def test_tt_slug_is_full_game_not_first_half(self) -> None:
        raw = _tt("tt", "BUF", 13.5, "football_team_first_half_total")
        market = classify_polymarket_market(raw, sport="nfl")
        self.assertEqual(market.kind, KIND_TEAM_TOTAL)
        self.assertIsNone(market.period)
        self.assertEqual(series_for_market(market), "KXNFLTEAMTOTAL")
        half = classify_polymarket_market(
            _tt("tt1h", "BUF", 7.5, "football_team_first_half_total"),
            sport="nfl",
        )
        self.assertEqual(half.period, 1)
        self.assertEqual(series_for_market(half), "KXNFL1HTEAMTOTAL")

    def test_spread_team_is_long_api_yes(self) -> None:
        raw = _spread("2q", 2.5, "football_team_second_quarter_spread", "LAR")
        market = classify_polymarket_market(raw, sport="nfl")
        self.assertEqual(market.long_team, "BUF")
        self.assertEqual(market.short_team, "LAR")
        self.assertEqual(market.floor, 2.5)
        row = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
            sport="nfl",
        )[0]
        self.assertEqual(
            team_abbrev_from_row(row, "nfl-buf-lar-2026-10-12"),
            "BUF",
        )

    def test_q2_lar_cover_is_buy_short(self) -> None:
        rows = _rows()
        gs = _state_q2_half()
        cands = preview_qend(
            rows,
            gs,
            ended_quarter=2,
            away_this_q=0,
            home_this_q=7,
            away_this_h=3,
            home_this_h=10,
        )
        by_id = {c.market_id.upper(): c for c in cands}
        for line in (0.5, 1.5, 2.5):
            slug = f"TSC-NFL-BUF-LAR-2026-10-12-2Q-POS-{_pt(line).upper()}"
            self.assertIn(slug, by_id, slug)
            self.assertEqual(by_id[slug].side, BetSide.NO, slug)
            self.assertIn("LAR", by_id[slug].reason)
        for line in (1.5, 2.5, 3.5, 4.5, 5.5, 6.5):
            slug = f"TSC-NFL-BUF-LAR-2026-10-12-1H-POS-{_pt(line).upper()}"
            self.assertIn(slug, by_id, slug)
            self.assertEqual(by_id[slug].side, BetSide.NO, slug)
            self.assertIn("LAR", by_id[slug].reason)
        plus = f"TSC-NFL-BUF-LAR-2026-10-12-1H-POS-{_pt(7.5).upper()}"
        self.assertEqual(by_id[plus].side, BetSide.YES)
        self.assertIn("BUF", by_id[plus].reason)

    def test_full_game_tt_unresolved_at_half(self) -> None:
        rows = _rows()
        gs = _state_q2_half()
        cands = preview_qend(
            rows,
            gs,
            ended_quarter=2,
            away_this_q=0,
            home_this_q=7,
            away_this_h=3,
            home_this_h=10,
        )
        ids = [c.market_id.upper() for c in cands]
        self.assertFalse(any("-TT-BUF-" in i and "TT1H" not in i for i in ids))
        self.assertFalse(any("-TT-LAR-" in i and "TT1H" not in i for i in ids))
        self.assertTrue(any("TT1H-LAR" in i for i in ids))

    def test_tt_stamped_as_1h_still_skipped_at_half(self) -> None:
        raw = _tt("tt", "BUF", 13.5, "football_team_first_half_total")
        row = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
            sport="nfl",
        )[0]
        row = replace(row, series_ticker="KXNFL1HTEAMTOTAL")
        gs = _state_q2_half()
        cands = preview_qend(
            [row],
            gs,
            ended_quarter=2,
            away_this_q=0,
            home_this_q=7,
            away_this_h=3,
            home_this_h=10,
        )
        self.assertFalse(
            any("-TT-BUF-" in c.market_id.upper() for c in cands)
        )

    def test_duplicate_spread_slugs_collapse_to_one_book(self) -> None:
        a = _spread("2q", 1.5, "football_team_second_quarter_spread", "LAR")
        b = dict(a)
        b["slug"] = "tsc-nfl-buf-lar-2026-10-12-2q-pos-lar-1pt5"
        b["title"] = "Buffalo Bills wins by over 1.5 points"
        rows = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [a, b]},
            sport="nfl",
        )
        gs = _state_q2_half()
        cands = preview_qend(
            rows,
            gs,
            ended_quarter=2,
            away_this_q=0,
            home_this_q=7,
        )
        spreads = [c for c in cands if "POS-1PT5" in c.market_id.upper() or "POS-LAR-1PT5" in c.market_id.upper()]
        self.assertEqual(len(spreads), 1)
        self.assertEqual(spreads[0].side, BetSide.NO)

    def test_tied_quarter_skips_two_way_winner_no(self) -> None:
        rows = rows_from_polymarket_event(
            {
                "slug": "nfl-buf-lar-2026-10-12",
                "markets": _winner("1q", "football_team_first_quarter_winner"),
            },
            sport="nfl",
        )
        gs = GameState(
            game_code="nfl-buf-lar-2026-10-12",
            away="BUF",
            home="LAR",
            quarter=1,
            away_stats=TeamStats(score=3),
            home_stats=TeamStats(score=3),
        )
        cands = preview_qend(
            rows, gs, ended_quarter=1, away_this_q=3, home_this_q=3
        )
        self.assertEqual(cands, [])

    def test_tied_quarter_yes_tie_when_listed(self) -> None:
        rows = rows_from_polymarket_event(
            {
                "slug": "nfl-buf-lar-2026-10-12",
                "markets": _winner(
                    "1q", "football_team_first_quarter_winner", tie=True
                ),
            },
            sport="nfl",
        )
        gs = GameState(
            game_code="nfl-buf-lar-2026-10-12",
            away="BUF",
            home="LAR",
            quarter=1,
            away_stats=TeamStats(score=3),
            home_stats=TeamStats(score=3),
        )
        cands = preview_qend(
            rows, gs, ended_quarter=1, away_this_q=3, home_this_q=3
        )
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].side, BetSide.YES)
        self.assertIn("tie", cands[0].reason.lower())

    def test_buf_leading_yes_on_buf_if_buf_is_favorite_label(self) -> None:
        raw = _spread("2q", 2.5, "football_team_second_quarter_spread", "BUF")
        raw["marketSides"] = _sides("LAR", "BUF", 2.5)
        raw["title"] = "BUF wins by over 2.5 points"
        rows = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
            sport="nfl",
        )
        gs = GameState(
            game_code="nfl-buf-lar-2026-10-12",
            away="BUF",
            home="LAR",
            quarter=2,
            away_stats=TeamStats(score=7),
            home_stats=TeamStats(score=0),
            away_score_at_q_start=0,
            home_score_at_q_start=0,
        )
        cands = preview_qend(
            rows, gs, ended_quarter=2, away_this_q=7, home_this_q=0
        )
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].side, BetSide.NO)
        self.assertIn("BUF", cands[0].reason)

    def test_confirm_counts_poly_dry_run_as_sent(self) -> None:
        rows = rows_from_polymarket_event(
            {
                "slug": "nfl-buf-lar-2026-10-12",
                "markets": [
                    _spread("2q", 2.5, "football_team_second_quarter_spread", "LAR")
                ],
            },
            sport="nfl",
        )
        args = argparse.Namespace(
            live=False,
            count=1,
            count_yes=1,
            slippage_cents=1,
            color="never",
            backend="polymarket",
            brute_force=False,
        )
        self.assertEqual(parse_backend_names(args.backend), ("polymarket",))
        state = make_headless_state(
            seed_series="KXNFLGAME",
            game_code="nfl-buf-lar-2026-10-12",
            rows=rows,
            args=args,
        )
        state.script_mode = False
        from sports_engine.venues.polymarket import PolymarketVenue, markets_from_payload

        state.polymarket = PolymarketVenue(
            markets_from_payload(
                {
                    "slug": "nfl-buf-lar-2026-10-12",
                    "markets": [
                        _spread(
                            "2q",
                            2.5,
                            "football_team_second_quarter_spread",
                            "LAR",
                        )
                    ],
                },
                sport="nfl",
            ),
            sport="nfl",
        )
        sess = state.session
        sess.ingest(GameEvent(type=EventType.FIELD_GOAL, team="BUF"), evaluate=False)
        sess.ingest(GameEvent(type=EventType.FIELD_GOAL, team="LAR"), evaluate=False)
        handle_prompt_line(state, "qend")
        handle_prompt_line(state, "")
        sess.ingest(GameEvent(type=EventType.TOUCHDOWN, team="LAR"), evaluate=False)
        sess.ingest(GameEvent(type=EventType.EXTRA_POINT, team="LAR"), evaluate=False)
        armed = handle_prompt_line(state, "qend")
        self.assertTrue(any("READY" in line for line in armed))
        sent = handle_prompt_line(state, "")
        blob = "\n".join(sent) + "\n" + (state.message or "")
        self.assertIn("DRY-RUN simulated", blob)
        self.assertIn("sent 1/1", blob)
        self.assertNotIn("sent 0/", blob)
        self.assertNotIn("POLYMARKET SUBMITTED", blob)

    def test_infer_intent_full_game_team_total(self) -> None:
        raw = _tt("tt", "BUF", 13.5, "football_team_full_game_total")
        row = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
            sport="nfl",
        )[0]
        intent = infer_intent(row, BetSide.NO, game_code="nfl-buf-lar-2026-10-12")
        self.assertEqual(intent.kind, KIND_TEAM_TOTAL)
        self.assertIsNone(intent.period)


if __name__ == "__main__":
    unittest.main()

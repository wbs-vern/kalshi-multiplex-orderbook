#!/usr/bin/env python3
"""NFL Polymarket qend against real slug/title/description shapes. No network."""

from __future__ import annotations

import argparse
import json
import unittest
from dataclasses import replace
from pathlib import Path

from kalshi_sports_trader import (
    handle_prompt_line,
    make_headless_state,
    restamp_poly_rows,
    rows_from_polymarket_event,
)
from sports_engine.catalog import team_abbrev_from_row
from sports_engine.intents import KIND_GAME_TOTAL, KIND_TEAM_TOTAL, infer_intent
from sports_engine.models import BetSide, EventType, GameEvent, GameState, TeamStats
from sports_engine.strategies.quarter_end import preview_qend
from sports_engine.venues.polymarket import (
    PolymarketVenue,
    classify_polymarket_market,
    poly_api_side,
    poly_bet_words,
    series_for_market,
)
from sports_engine.venues.router import parse_backend_names

CACHE = Path("/var/tmp/prod-NFL-BUF-LAR-2026-10-12.json")


def _pt(line: float) -> str:
    whole, frac = divmod(int(round(abs(line) * 10)), 10)
    if frac == 5:
        return f"{whole}pt5"
    return f"{whole}pt0"


def _spread(*, period: str, line: float, title_team: str, title_short: str, sports_type: str) -> dict:
    mag = abs(line)
    sign = "neg" if line < 0 else "pos"
    long_desc = f"{line:+.2f}"
    short_desc = f"{-line:+.2f}"
    period_words = {
        "1q": "1st quarter",
        "2q": "2nd quarter",
        "1h": "1st half",
        "2h": "2nd half",
    }[period]
    return {
        "slug": f"asc-nfl-buf-lar-2026-10-12-{period}-{sign}-{_pt(mag)}",
        "title": f"{title_team} wins by over {mag} points in {period_words}",
        "titleShort": title_short,
        "question": f"{title_team} wins by over {mag} points in {period_words}",
        "description": (
            f"This market will settle to Yes if Buffalo Bills covers a {line:+.1f} "
            f"point spread in the {period_words}."
        ),
        "sportsMarketType": sports_type,
        "line": line,
        "marketSides": [
            {
                "id": f"long-{period}-{sign}-{_pt(mag)}",
                "long": True,
                "description": long_desc,
                "team": {"abbreviation": "buf", "name": "Buffalo Bills"},
            },
            {
                "id": f"short-{period}-{sign}-{_pt(mag)}",
                "long": False,
                "description": short_desc,
                "team": {"abbreviation": "lar", "name": "Los Angeles Rams"},
            },
        ],
    }


def _tt(kind: str, team: str, line: float, sports_type: str) -> dict:
    period = "points" if kind == "tt" else ("1st half" if kind == "tt1h" else "2nd half")
    return {
        "slug": f"tsc-nfl-buf-lar-2026-10-12-{kind}-{team.lower()}-{_pt(line)}",
        "title": f"{team} over {line} total {period}",
        "titleShort": f"{team} over {line}" + ("" if kind == "tt" else f" {kind[2:].upper()}"),
        "question": f"{team} over {line}",
        "description": f"Team Point Total settles Over if {team} scores more than {line} points.",
        "sportsMarketType": sports_type,
        "line": line,
        "marketSides": [
            {
                "id": f"over-{kind}-{team.lower()}-{_pt(line)}",
                "long": True,
                "description": "Over",
                "team": {"abbreviation": team.lower(), "name": team},
            },
            {
                "id": f"under-{kind}-{team.lower()}-{_pt(line)}",
                "long": False,
                "description": "Under",
                "team": {"abbreviation": team.lower(), "name": team},
            },
        ],
    }


def _q_total(line: float) -> dict:
    return {
        "slug": f"tsc-nfl-buf-lar-2026-10-12-1q-{_pt(line)}",
        "title": f"Over {line} total points in 1st quarter",
        "titleShort": f"Over {line} 1Q",
        "description": f"Yes if both teams combine for over {line} points in the first quarter.",
        "sportsMarketType": "football_game_first_quarter_total",
        "line": line,
        "marketSides": [
            {"id": f"over-1q-{_pt(line)}", "long": True, "description": "Over"},
            {"id": f"under-1q-{_pt(line)}", "long": False, "description": "Under"},
        ],
    }


def _winner(period: str, who: str, sports_type: str) -> dict:
    if who == "draw":
        title = f"Tie in {period}"
        title_short = f"Tie {period.upper()}"
        sides = [
            {"long": True, "description": "Yes"},
            {"long": False, "description": "No"},
        ]
    else:
        name = "Buffalo Bills" if who == "buf" else "Los Angeles Rams"
        title = f"{name} wins {period}"
        title_short = f"{who.upper()} {period.upper()}"
        sides = [
            {
                "long": True,
                "description": "Yes",
                "team": {"abbreviation": who, "name": name},
            },
            {
                "long": False,
                "description": "No",
                "team": {"abbreviation": who, "name": name},
            },
        ]
    return {
        "slug": f"atc-nfl-buf-lar-2026-10-12-winner-{period}-{who}",
        "title": title,
        "titleShort": title_short,
        "description": "This market will settle to the team that scores more points.",
        "sportsMarketType": sports_type,
        "marketSides": sides,
    }


def buf_lar_event() -> dict:
    markets: list[dict] = []
    for who in ("buf", "lar", "draw"):
        markets.append(_winner("1q", who, "football_team_first_quarter_winner"))
        markets.append(_winner("2q", who, "football_team_second_quarter_winner"))
    for mag in (0.5, 1.5, 2.5):
        if mag != 0.5:
            markets.append(
                _spread(
                    period="2q",
                    line=-mag,
                    title_team="Buffalo Bills",
                    title_short=f"BUF -{mag} 2Q",
                    sports_type="football_team_second_quarter_spread",
                )
            )
        markets.append(
            _spread(
                period="2q",
                line=mag,
                title_team="Los Angeles Rams",
                title_short=f"LAR -{mag} 2Q",
                sports_type="football_team_second_quarter_spread",
            )
        )
    for mag in (1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5):
        markets.append(
            _spread(
                period="1h",
                line=-mag,
                title_team="Buffalo Bills",
                title_short=f"BUF -{mag} 1H",
                sports_type="football_team_first_half_spread",
            )
        )
        markets.append(
            _spread(
                period="1h",
                line=mag,
                title_team="Los Angeles Rams",
                title_short=f"LAR -{mag} 1H",
                sports_type="football_team_first_half_spread",
            )
        )
    for line in (13.5, 14.5, 16.5):
        markets.append(
            _tt("tt", "BUF", line, "football_team_points_full_game_total")
        )
    for line in (14.5, 16.5, 17.5, 19.5):
        markets.append(
            _tt("tt", "LAR", line, "football_team_points_full_game_total")
        )
    markets.append(_tt("tt1h", "BUF", 7.5, "football_team_first_half_total"))
    markets.append(_tt("tt1h", "LAR", 4.5, "football_team_first_half_total"))
    markets.append(
        {
            "slug": "tsc-nfl-buf-lar-2026-10-12-total-26pt5",
            "title": "Over 26.5 points",
            "titleShort": "Over 26.5 points",
            "sportsMarketType": "football_team_full_game_total",
            "line": 26.5,
        }
    )
    return {"slug": "nfl-buf-lar-2026-10-12", "markets": markets}


def _rows():
    return rows_from_polymarket_event(buf_lar_event(), sport="nfl")


def _posted(raw: dict, side: BetSide) -> str:
    row = rows_from_polymarket_event(
        {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
        sport="nfl",
    )[0]
    market = classify_polymarket_market(raw, sport="nfl")
    venue = PolymarketVenue([market], sport="nfl")
    intent = infer_intent(row, side, game_code="nfl-buf-lar-2026-10-12")
    resolved = venue.resolve(intent)
    assert resolved is not None
    extra = resolved.extra if isinstance(resolved.extra, dict) else {}
    api = poly_api_side(
        intent,
        long_team=extra.get("long_team"),
        short_team=extra.get("short_team"),
    )
    return poly_bet_words(intent, resolved, api_side=api)


def _state_q2_half() -> GameState:
    return GameState(
        game_code="nfl-buf-lar-2026-10-12",
        away="BUF",
        home="LAR",
        quarter=2,
        away_stats=TeamStats(score=3),
        home_stats=TeamStats(score=10),
        away_score_at_q_start=3,
        home_score_at_q_start=3,
    )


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

    def test_combined_total_slug_is_game_total(self) -> None:
        raw = {
            "slug": "tsc-nfl-buf-lar-2026-10-12-total-26pt5",
            "title": "Over 26.5 points",
            "sportsMarketType": "football_team_full_game_total",
            "line": 26.5,
        }
        market = classify_polymarket_market(raw, sport="nfl")
        self.assertEqual(market.kind, KIND_GAME_TOTAL)
        self.assertEqual(series_for_market(market), "KXNFLTOTAL")

    def test_spread_team_from_title_short(self) -> None:
        raw = _spread(
            period="2q",
            line=2.5,
            title_team="Los Angeles Rams",
            title_short="LAR -2.5 2Q",
            sports_type="football_team_second_quarter_spread",
        )
        row = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
            sport="nfl",
        )[0]
        self.assertEqual(team_abbrev_from_row(row, "nfl-buf-lar-2026-10-12"), "LAR")
        buf = _spread(
            period="2q",
            line=-2.5,
            title_team="Buffalo Bills",
            title_short="BUF -2.5 2Q",
            sports_type="football_team_second_quarter_spread",
        )
        row_b = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [buf]},
            sport="nfl",
        )[0]
        self.assertEqual(team_abbrev_from_row(row_b, "nfl-buf-lar-2026-10-12"), "BUF")

    def test_q2_title_spreads_keep_pos_and_neg(self) -> None:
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
        by_id = {c.market_id.lower(): c for c in cands}
        for mag in (0.5, 1.5, 2.5):
            lar = f"asc-nfl-buf-lar-2026-10-12-2q-pos-{_pt(mag)}"
            self.assertIn(lar, by_id, lar)
            self.assertEqual(by_id[lar].side, BetSide.YES, lar)
            self.assertIn("LAR", by_id[lar].reason)
        for mag in (1.5, 2.5):
            buf = f"asc-nfl-buf-lar-2026-10-12-2q-neg-{_pt(mag)}"
            self.assertIn(buf, by_id, buf)
            self.assertEqual(by_id[buf].side, BetSide.NO, buf)
            self.assertIn("BUF", by_id[buf].reason)
        self.assertEqual(
            by_id["asc-nfl-buf-lar-2026-10-12-1h-pos-6pt5"].side, BetSide.YES
        )
        self.assertEqual(
            by_id["asc-nfl-buf-lar-2026-10-12-1h-pos-7pt5"].side, BetSide.NO
        )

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
        ids = [c.market_id.lower() for c in cands]
        self.assertFalse(any("-tt-buf-" in i for i in ids))
        self.assertFalse(any("-tt-lar-" in i for i in ids))
        self.assertFalse(any("-total-26pt5" in i for i in ids))
        self.assertTrue(any("tt1h-lar" in i for i in ids))

    def test_tt_stamped_as_1h_still_skipped_at_half(self) -> None:
        raw = _tt("tt", "BUF", 13.5, "football_team_points_full_game_total")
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
        self.assertFalse(any("-tt-buf-" in c.market_id.lower() for c in cands))

    def test_tied_quarter_yes_draw_no_both_teams(self) -> None:
        rows = rows_from_polymarket_event(
            {
                "slug": "nfl-buf-lar-2026-10-12",
                "markets": [
                    _winner("1q", "buf", "football_team_first_quarter_winner"),
                    _winner("1q", "lar", "football_team_first_quarter_winner"),
                    _winner("1q", "draw", "football_team_first_quarter_winner"),
                ],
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
        by_id = {c.market_id.lower(): c for c in cands}
        self.assertEqual(by_id["atc-nfl-buf-lar-2026-10-12-winner-1q-draw"].side, BetSide.YES)
        self.assertEqual(by_id["atc-nfl-buf-lar-2026-10-12-winner-1q-buf"].side, BetSide.NO)
        self.assertEqual(by_id["atc-nfl-buf-lar-2026-10-12-winner-1q-lar"].side, BetSide.NO)

    def test_confirm_counts_poly_dry_run_as_sent(self) -> None:
        rows = rows_from_polymarket_event(
            {
                "slug": "nfl-buf-lar-2026-10-12",
                "markets": [
                    _spread(
                        period="2q",
                        line=2.5,
                        title_team="Los Angeles Rams",
                        title_short="LAR -2.5 2Q",
                        sports_type="football_team_second_quarter_spread",
                    )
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
                            period="2q",
                            line=2.5,
                            title_team="Los Angeles Rams",
                            title_short="LAR -2.5 2Q",
                            sports_type="football_team_second_quarter_spread",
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

    def test_q1_total_under_is_buy_short_under(self) -> None:
        raw = _q_total(7.5)
        note = _posted(raw, BetSide.NO)
        self.assertTrue(note.startswith("BUY_SHORT"), note)
        self.assertIn("Under", note)
        self.assertIn("7.5", note)
        self.assertIn("Q1", note)
        self.assertIn("side=under-1q-7pt5", note)
        self.assertNotIn("BUY NO", note)
        over = _posted(raw, BetSide.YES)
        self.assertTrue(over.startswith("BUY_LONG"), over)
        self.assertIn("Over", over)
        self.assertIn("side=over-1q-7pt5", over)

    def test_spread_posted_outcome_matches_cover(self) -> None:
        neg = _spread(
            period="1q",
            line=-1.5,
            title_team="Buffalo Bills",
            title_short="BUF -1.5 1Q",
            sports_type="football_team_first_quarter_spread",
        )
        pos = _spread(
            period="1q",
            line=1.5,
            title_team="Los Angeles Rams",
            title_short="LAR -1.5 1Q",
            sports_type="football_team_first_quarter_spread",
        )
        # Q1 3-3: BUF -1.5 misses → BUY_SHORT LAR +1.50. LAR -1.5 misses → BUY_LONG BUF +1.50.
        miss_buf = _posted(neg, BetSide.NO)
        self.assertIn("BUY_SHORT", miss_buf)
        self.assertIn("LAR", miss_buf)
        self.assertIn("+1.50", miss_buf)
        self.assertIn("side=short-1q-neg-1pt5", miss_buf)
        miss_lar = _posted(pos, BetSide.NO)
        self.assertIn("BUY_LONG", miss_lar)
        self.assertIn("BUF", miss_lar)
        self.assertIn("+1.50", miss_lar)
        self.assertNotIn(" as NO", miss_lar)
        # Q2 LAR by 7: LAR -1.5 hits → BUY_SHORT LAR -1.50.
        cover_lar = _posted(pos, BetSide.YES)
        self.assertIn("BUY_SHORT", cover_lar)
        self.assertIn("LAR", cover_lar)
        self.assertIn("-1.50", cover_lar)
        self.assertIn("side=short-1q-pos-1pt5", cover_lar)

    def test_infer_intent_full_game_team_total(self) -> None:
        raw = _tt("tt", "BUF", 13.5, "football_team_points_full_game_total")
        row = rows_from_polymarket_event(
            {"slug": "nfl-buf-lar-2026-10-12", "markets": [raw]},
            sport="nfl",
        )[0]
        intent = infer_intent(row, BetSide.NO, game_code="nfl-buf-lar-2026-10-12")
        self.assertEqual(intent.kind, KIND_TEAM_TOTAL)
        self.assertIsNone(intent.period)


@unittest.skipUnless(CACHE.is_file(), "real BUF-LAR cache not mounted")
class TestNflPolyCacheQend(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        data = json.loads(CACHE.read_text())
        cls.rows = restamp_poly_rows(
            rows_from_polymarket_event(
                {"slug": data.get("game_code") or "nfl-buf-lar-2026-10-12", "markets": data["markets"]},
                sport="nfl",
            ),
            "nfl",
        )

    def test_q2_half_unique_slugs_and_tt_filter(self) -> None:
        gs = _state_q2_half()
        cands = preview_qend(
            self.rows,
            gs,
            ended_quarter=2,
            away_this_q=0,
            home_this_q=7,
            away_this_h=3,
            home_this_h=10,
        )
        ids = [c.market_id.lower() for c in cands]
        self.assertEqual(len(ids), len(set(ids)), "duplicate slugs in qend batch")
        self.assertFalse(any("-tt-buf-" in i or "-tt-lar-" in i for i in ids))
        self.assertFalse(any(re_total(i) for i in ids))
        self.assertTrue(any("tt1h-lar" in i for i in ids))
        by_id = {c.market_id.lower(): c for c in cands}
        self.assertEqual(by_id["asc-nfl-buf-lar-2026-10-12-2q-pos-0pt5"].side, BetSide.YES)
        self.assertEqual(by_id["asc-nfl-buf-lar-2026-10-12-2q-pos-2pt5"].side, BetSide.YES)
        self.assertEqual(by_id["asc-nfl-buf-lar-2026-10-12-2q-neg-1pt5"].side, BetSide.NO)
        self.assertEqual(by_id["asc-nfl-buf-lar-2026-10-12-1h-pos-6pt5"].side, BetSide.YES)
        self.assertEqual(by_id["asc-nfl-buf-lar-2026-10-12-1h-pos-7pt5"].side, BetSide.NO)
        self.assertEqual(by_id["atc-nfl-buf-lar-2026-10-12-winner-2q-lar"].side, BetSide.YES)
        self.assertEqual(by_id["atc-nfl-buf-lar-2026-10-12-winner-2q-buf"].side, BetSide.NO)
        self.assertEqual(by_id["atc-nfl-buf-lar-2026-10-12-winner-2q-draw"].side, BetSide.NO)

    def test_cache_posted_outcomes(self) -> None:
        data = json.loads(CACHE.read_text())
        by_slug = {m.get("slug"): m for m in data["markets"]}
        q1_total = by_slug["tsc-nfl-buf-lar-2026-10-12-1q-7pt5"]
        under = _posted(q1_total, BetSide.NO)
        self.assertIn("BUY_SHORT Under 7.5 Q1", under)
        self.assertIn("side=2273539", under)
        neg = by_slug["asc-nfl-buf-lar-2026-10-12-1q-neg-1pt5"]
        pos = by_slug["asc-nfl-buf-lar-2026-10-12-2q-pos-1pt5"]
        q1_miss = _posted(neg, BetSide.NO)
        self.assertIn("BUY_SHORT LAR +1.50 Q1", q1_miss)
        self.assertIn("side=2273335", q1_miss)
        q2_cover = _posted(pos, BetSide.YES)
        self.assertIn("BUY_SHORT LAR -1.50 Q2", q2_cover)
        self.assertIn("side=2273365", q2_cover)


def re_total(slug: str) -> bool:
    return "-total-" in slug and "-tt-" not in slug


if __name__ == "__main__":
    unittest.main()

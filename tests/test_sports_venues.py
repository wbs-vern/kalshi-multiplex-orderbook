#!/usr/bin/env python3
"""Canonical intents + Polymarket venue. No network."""

from __future__ import annotations

import base64
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from kalshi_sports_trader import (
    MarketRow,
    format_draft_lines,
    format_game_stats,
    format_startup_lines,
    handle_prompt_line,
    make_headless_state,
    polymarket_hit_lines,
    print_discovery_text,
)
from sports_engine.intents import (
    KIND_FIRST_10,
    KIND_OVERTIME,
    KIND_PERIOD_TOTAL,
    KIND_PERIOD_WINNER,
    KIND_QUARTER_SPREAD,
    KIND_QUARTER_TOTAL,
    infer_intent,
)
from sports_engine.models import BetSide
from sports_engine.venues.polymarket import (
    PolymarketVenue,
    classify_polymarket_market,
    looks_polymarket_game,
    parse_polymarket_game,
)
from sports_engine.venues.polymarket_client import unwrap_event
from sports_engine.catalog import sport_from_seed, teams_from_game_code
from sports_engine.venues.router import pair_venue_slugs, parse_backend_names
from sports_engine.browse import apply_fg_draft, arm_ncaaf_fg_draft
from sports_engine.play_protocol import parse_play_query
from sports_trader import parse_game_input, restamp_poly_rows, rows_from_polymarket_event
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


class TestVenueSlugs(unittest.TestCase):
    def test_csv_backends_pair_with_slugs(self) -> None:
        self.assertEqual(
            parse_backend_names("kalshi, polymarket"),
            ("kalshi", "polymarket"),
        )
        paired = pair_venue_slugs(
            ("kalshi", "polymarket"),
            ("kxnhlgame-26oct04flaana", "nhl-fla-ana-2026-10-04"),
        )
        self.assertEqual(
            paired,
            {
                "kalshi": "kxnhlgame-26oct04flaana",
                "polymarket": "nhl-fla-ana-2026-10-04",
            },
        )

    def test_positional_kalshi_only(self) -> None:
        self.assertEqual(
            pair_venue_slugs(("kalshi",), (), "kxnhlgame-26oct04flaana"),
            {"kalshi": "kxnhlgame-26oct04flaana"},
        )

    def test_all_without_slugs_errors(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            pair_venue_slugs(("kalshi", "polymarket"), (), "kxnhlgame-26oct04flaana")
        self.assertIn("--slugs", str(ctx.exception))

    def test_slug_count_must_match(self) -> None:
        with self.assertRaises(ValueError):
            pair_venue_slugs(("kalshi", "polymarket"), ("only-one",), None)

    def test_list_shows_both_venues(self) -> None:
        kalshi = [
            MarketRow(
                ticker="KXNHLGAME-26OCT04FLAANA-FLA",
                title="Florida wins",
                event_ticker="KXNHLGAME-26OCT04FLAANA",
                series_ticker="KXNHLGAME",
                status="active",
            )
        ]
        poly = [
            MarketRow(
                ticker="tsc-nhl-fla-ana-2026-10-04-tt-fla-0pt5",
                title="FLA over 0.5 goals",
                event_ticker="nhl-fla-ana-2026-10-04",
                series_ticker="KXNHLTEAMTOTAL",
                status="MARKET_STATUS_OPEN",
            )
        ]
        buf = io.StringIO()
        with redirect_stdout(buf):
            print_discovery_text(
                seed_series="KXNHLGAME",
                game_code="26OCT04FLAANA",
                rows=kalshi,
                hits={"KXNHLGAME": 1},
                errors=[],
                elapsed=0.1,
                poly_rows=poly,
                backends=("kalshi", "polymarket"),
                venue_slugs={
                    "kalshi": "kxnhlgame-26oct04flaana",
                    "polymarket": "nhl-fla-ana-2026-10-04",
                },
            )
        text = buf.getvalue()
        self.assertIn("POLYMARKET  1 markets", text)
        self.assertIn("<polymarket>", text)
        self.assertIn("tsc-nhl-fla-ana-2026-10-04-tt-fla-0pt5", text)
        self.assertIn("slug.polymarket=nhl-fla-ana-2026-10-04", text)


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


class TestPolymarketDiscovery(unittest.TestCase):
    def test_parse_slug_not_kalshi_series(self) -> None:
        self.assertTrue(looks_polymarket_game("nhl-fla-ana-2026-10-04"))
        seed, slug = parse_polymarket_game("nhl-fla-ana-2026-10-04")
        self.assertEqual(seed, "KXNHLGAME")
        cfb_seed, cfb_slug = parse_polymarket_game("cfb-ga-ala-2026-10-10")
        self.assertEqual(cfb_seed, "KXNCAAFGAME")
        self.assertEqual(cfb_slug, "cfb-ga-ala-2026-10-10")
        self.assertEqual(
            parse_game_input("cfb-ga-ala-2026-10-10", backend="polymarket"),
            ("KXNCAAFGAME", "cfb-ga-ala-2026-10-10"),
        )
        self.assertEqual(teams_from_game_code("cfb-ga-ala-2026-10-10"), ("UGA", "ALA"))
        self.assertEqual(
            sport_from_seed("KXNCAAFGAME", [_row("tsc-x", "KXNHLGAME", "win")]),
            "ncaaf",
        )
        self.assertEqual(seed, "KXNHLGAME")
        self.assertEqual(slug, "nhl-fla-ana-2026-10-04")
        seed2, code = parse_game_input(
            "nhl-fla-ana-2026-10-04", backend="polymarket"
        )
        self.assertEqual(seed2, "KXNHLGAME")
        self.assertEqual(code, "nhl-fla-ana-2026-10-04")

    def test_rows_from_event_payload(self) -> None:
        payload = {
            "event": {
                "slug": "nhl-fla-ana-2026-10-04",
                "title": "FLA Panthers vs. ANA Ducks",
                "markets": [
                    {
                        "slug": "tsc-nhl-fla-ana-2026-10-04-tt-fla-0pt5",
                        "question": "Will FLA Panthers score more than 0.5 goals?",
                        "title": "Panthers over 0.5 total goals",
                        "titleShort": "FLA over 0.5 goals",
                        "sportsMarketType": "hockey_team_total_goals",
                        "line": 0.5,
                        "status": "MARKET_STATUS_OPEN",
                        "marketSides": [
                            {
                                "long": True,
                                "team": {
                                    "abbreviation": "fla",
                                    "displayAbbreviation": "FLA",
                                },
                            }
                        ],
                    }
                ],
            }
        }
        event = unwrap_event(payload)
        assert event is not None
        rows = rows_from_polymarket_event(event, sport="nhl")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].ticker, "tsc-nhl-fla-ana-2026-10-04-tt-fla-0pt5")
        self.assertEqual(rows[0].series_ticker, "KXNHLTEAMTOTAL")
        classified = classify_polymarket_market(event["markets"][0], sport="nhl")
        self.assertEqual(classified.kind, "team_total")
        self.assertEqual(classified.team, "FLA")
        self.assertEqual(classified.floor, 0.5)
        hits = polymarket_hit_lines(rows)
        self.assertEqual(
            hits,
            ["hit POLYMARKET hockey_team_total_goals (KXNHLTEAMTOTAL): 1 markets"],
        )


class TestPolymarketVenue(unittest.TestCase):
    def test_cfb_pos_slug_is_spread_not_q_total(self) -> None:
        spread = classify_polymarket_market(
            {
                "slug": "asc-cfb-txam-missr-2026-10-10-3q-pos-2pt5",
                "question": "Will the Texas A&M cover 2.5 vs the Missouri in Texas A&M vs. Missouri?",
                "title": "Missouri wins by over 2.5 points in 3rd quarter",
                "sportsMarketType": "football_team_third_quarter_spread",
                "line": 2.5,
            },
            sport="ncaaf",
        )
        self.assertEqual(spread.kind, KIND_QUARTER_SPREAD)
        self.assertEqual(spread.period, 3)
        self.assertEqual(spread.floor, 2.5)
        total = classify_polymarket_market(
            {
                "slug": "tsc-cfb-txam-missr-2026-10-10-3q-10pt5",
                "question": "Will the total in Texas A&M vs. Missouri be more than 10.5?",
                "sportsMarketType": "football_game_third_quarter_total",
                "line": 10.5,
            },
            sport="ncaaf",
        )
        self.assertEqual(total.kind, KIND_QUARTER_TOTAL)
        self.assertEqual(total.period, 3)
        self.assertEqual(total.floor, 10.5)
        venue = PolymarketVenue([spread, total], sport="ncaaf")
        q_over_25 = infer_intent(
            _row(
                "KXNCAAF3QTOTAL-26OCT10TXAMMIZZ-3",
                "KXNCAAF3QTOTAL",
                "Q3 over 2.5",
                2.5,
                game="26OCT10TXAMMIZZ",
            ),
            BetSide.YES,
            game_code="26OCT10TXAMMIZZ",
        )
        self.assertEqual(q_over_25.kind, KIND_QUARTER_TOTAL)
        self.assertIsNone(venue.resolve(q_over_25))
        q_over_105 = infer_intent(
            _row(
                "KXNCAAF3QTOTAL-26OCT10TXAMMIZZ-11",
                "KXNCAAF3QTOTAL",
                "Q3 over 10.5",
                10.5,
                game="26OCT10TXAMMIZZ",
            ),
            BetSide.YES,
            game_code="26OCT10TXAMMIZZ",
        )
        hit = venue.resolve(q_over_105)
        assert hit is not None
        self.assertEqual(hit.market_id, "tsc-cfb-txam-missr-2026-10-10-3q-10pt5")
        half = classify_polymarket_market(
            {
                "slug": "tsc-cfb-txam-missr-2026-10-10-2h-22pt5",
                "question": "Will the total in Texas A&M vs. Missouri be more than 22.5?",
                "title": "Over 22.5 total points in 2nd half",
                "sportsMarketType": "football_game_second_half_total",
                "line": 22.5,
            },
            sport="ncaaf",
        )
        self.assertEqual(half.kind, "half_total")
        self.assertEqual(half.period, 2)
        two_h = infer_intent(
            _row(
                "KXNCAAF2HTOTAL-26OCT10TXAMMIZZ-3",
                "KXNCAAF2HTOTAL",
                "2H over 2.5",
                2.5,
                game="26OCT10TXAMMIZZ",
            ),
            BetSide.YES,
            game_code="26OCT10TXAMMIZZ",
        )
        self.assertEqual(two_h.kind, "half_total")
        self.assertIn("2nd half combined total over 2.5", two_h.label)
        self.assertIsNone(PolymarketVenue([spread, total, half], sport="ncaaf").resolve(two_h))

    def test_short_team_spread_posts_buy_short(self) -> None:
        raw = {
            "slug": "asc-cfb-txam-missr-2026-10-10-3q-pos-2pt5",
            "question": "Will the Texas A&M cover 2.5 vs the Missouri in Texas A&M vs. Missouri?",
            "title": "Missouri wins by over 2.5 points in 3rd quarter",
            "sportsMarketType": "football_team_third_quarter_spread",
            "line": 2.5,
            "marketSides": [
                {
                    "long": True,
                    "description": "+2.50",
                    "team": {"abbreviation": "txam", "name": "Texas A&M"},
                },
                {
                    "long": False,
                    "description": "-2.50",
                    "team": {"abbreviation": "missr", "name": "Missouri"},
                },
            ],
        }
        aliases = {
            "TXAM": ("txam",),
            "MIZZ": ("mizz", "missr", "missouri"),
        }
        market = classify_polymarket_market(raw, sport="ncaaf", team_aliases=aliases)
        self.assertEqual(market.kind, KIND_QUARTER_SPREAD)
        self.assertEqual(market.long_team, "TXAM")
        self.assertEqual(market.short_team, "MIZZ")
        venue = PolymarketVenue([market], sport="ncaaf", team_aliases=aliases)
        mizz_yes = infer_intent(
            _row(
                "KXNCAAF3QSPREAD-26OCT10TXAMMIZZ-MIZZ3",
                "KXNCAAF3QSPREAD",
                "Missouri wins Q3 by over 2.5",
                2.5,
                game="26OCT10TXAMMIZZ",
            ),
            BetSide.YES,
            game_code="26OCT10TXAMMIZZ",
        )
        self.assertEqual(mizz_yes.kind, KIND_QUARTER_SPREAD)
        self.assertEqual(str(mizz_yes.team).upper(), "MIZZ")
        resolved = venue.resolve(mizz_yes)
        assert resolved is not None
        posted: dict[str, str] = {}

        def _capture(*_args, **kwargs):
            posted["side"] = str(kwargs.get("side") or "")
            return {"id": "ord-short"}

        from unittest.mock import patch
        from sports_engine.venues.polymarket_auth import resolve_polymarket_auth

        fake = resolve_polymarket_auth(
            key_id="abc",
            secret_key=base64.b64encode(os.urandom(32)).decode(),
            environ={},
            config_dir=Path("/tmp"),
        )
        ctx = SimpleNamespace(_polymarket_auth=fake, brute_force=True, brute_price=97)
        with patch(
            "sports_engine.venues.polymarket_auth.create_order", side_effect=_capture
        ), patch(
            "sports_engine.venues.polymarket_auth.get_order",
            return_value={"order": {"id": "ord-short", "cumQuantity": 0, "quantity": 1, "state": "ORDER_STATE_CANCELED"}},
        ):
            live = venue.submit(mizz_yes, resolved, quantity=1, live=True, context=ctx)
        self.assertEqual(posted.get("side"), "NO")
        self.assertIn("BUY_SHORT", live.note)
        self.assertIn("MIZZ", live.note)
        self.assertIn("-2.50", live.note)
        self.assertNotIn(" as NO", live.note)
        self.assertIn("(", live.note)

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
        dry = venue.submit(hit_intent, resolved, quantity=1, live=False)
        self.assertTrue(dry.dry_run)
        self.assertIn("DRY-RUN", dry.note)
        self.assertIn("BUY_LONG Over 0.5 P1", dry.note)
        self.assertIn("fla-sj-p1-over-05", dry.note)
        self.assertNotIn("live ignored", dry.note)
        from unittest.mock import patch
        from sports_engine.venues.polymarket_auth import resolve_polymarket_auth

        fake = resolve_polymarket_auth(
            key_id="abc", secret_key=base64.b64encode(os.urandom(32)).decode(),
            environ={}, config_dir=Path("/tmp"),
        )
        ctx = SimpleNamespace(
            _polymarket_auth=fake, brute_force=True, brute_price=95, slippage_cents=1
        )
        with patch(
            "sports_engine.venues.polymarket_auth.create_order",
            return_value={"id": "ord-1"},
        ), patch(
            "sports_engine.venues.polymarket_client.best_contract_ask",
            return_value=None,
        ), patch(
            "sports_engine.venues.polymarket_auth.get_order",
            return_value={
                "order": {
                    "id": "ord-1",
                    "cumQuantity": 1,
                    "quantity": 1,
                    "state": "ORDER_STATE_FILLED",
                }
            },
        ):
            live = venue.submit(
                hit_intent, resolved, quantity=1, live=True, context=ctx
            )
        self.assertFalse(live.dry_run)
        self.assertIn("POLYMARKET LIVE", live.note)
        self.assertIn("brute-force limit=0.95", live.note)
        self.assertIn("ord-1", live.note)
        self.assertIn("filled=1/1", live.note)
        miss = infer_intent(
            _row("KXNHLOT-26OCT01FLASJ-1", "KXNHLOT", "overtime", 0.5),
            BetSide.YES,
        )
        self.assertIsNone(venue.resolve(miss))
        skipped = venue.skip_missing(miss)
        self.assertEqual(skipped.status, "skipped")
        self.assertIn("no market", skipped.note)

    def test_live_uses_book_ask_not_silent_brute(self) -> None:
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
        from unittest.mock import patch
        from sports_engine.venues.polymarket_auth import resolve_polymarket_auth

        fake = resolve_polymarket_auth(
            key_id="abc",
            secret_key=base64.b64encode(os.urandom(32)).decode(),
            environ={},
            config_dir=Path("/tmp"),
        )
        posted: dict[str, float] = {}

        def _capture(*_args, **kwargs):
            posted["price"] = float(kwargs.get("contract_price") or 0)
            return {"id": "ord-ask"}

        ctx = SimpleNamespace(
            _polymarket_auth=fake, brute_force=False, slippage_cents=1
        )
        with patch(
            "sports_engine.venues.polymarket_auth.create_order", side_effect=_capture
        ), patch(
            "sports_engine.venues.polymarket_client.best_contract_ask",
            return_value=0.40,
        ), patch(
            "sports_engine.venues.polymarket_auth.get_order",
            return_value={
                "order": {
                    "id": "ord-ask",
                    "cumQuantity": 0,
                    "quantity": 1,
                    "state": "ORDER_STATE_CANCELED",
                }
            },
        ):
            live = venue.submit(
                hit_intent, resolved, quantity=1, live=True, context=ctx
            )
        self.assertEqual(posted.get("price"), 0.41)
        self.assertIn("ask=0.40", live.note)
        self.assertIn("limit=0.41", live.note)
        self.assertNotIn("brute-force", live.note)
        self.assertIn("filled=0/1", live.note)
        self.assertIn("canceled", live.note)

        posted.clear()
        with patch(
            "sports_engine.venues.polymarket_auth.create_order", side_effect=_capture
        ), patch(
            "sports_engine.venues.polymarket_client.best_contract_ask",
            return_value=0.98,
        ), patch(
            "sports_engine.venues.polymarket_auth.get_order",
            return_value={
                "order": {
                    "id": "ord-ask",
                    "cumQuantity": 1,
                    "quantity": 1,
                    "state": "ORDER_STATE_FILLED",
                }
            },
        ):
            capped = venue.submit(
                hit_intent, resolved, quantity=1, live=True, context=ctx
            )
        self.assertEqual(posted.get("price"), 0.97)
        self.assertIn("ask=0.98", capped.note)
        self.assertIn("limit=0.97", capped.note)
        self.assertNotIn("brute-force", capped.note)

        posted.clear()
        with patch(
            "sports_engine.venues.polymarket_auth.create_order", side_effect=_capture
        ), patch(
            "sports_engine.venues.polymarket_client.best_contract_ask",
            return_value=None,
        ), patch(
            "sports_engine.venues.polymarket_auth.get_order",
            return_value={
                "order": {
                    "id": "ord-ask",
                    "cumQuantity": 0,
                    "quantity": 1,
                    "state": "ORDER_STATE_CANCELED",
                }
            },
        ):
            no_book = venue.submit(
                hit_intent, resolved, quantity=1, live=True, context=ctx
            )
        self.assertEqual(posted.get("price"), 0.97)
        self.assertEqual(no_book.status, "submitted")
        self.assertIn("limit=0.97", no_book.note)
        self.assertNotIn("brute-force", no_book.note)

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
            ns.venue_slugs = {
                "kalshi": "kxnhlgame-26oct01flasj",
                "polymarket": "nhl-fla-sj-2026-10-01",
            }
            header = "\n".join(format_startup_lines(state))
            self.assertIn("<kalshi>", header)
            self.assertIn("<polymarket>", header)
            self.assertIn("nhl-fla-sj-2026-10-01", header)
            armed = handle_prompt_line(state, "fl g")
            ready = "\n".join(armed)
            self.assertIn("READY 2", ready)
            self.assertIn("<kalshi>", ready)
            self.assertIn("<polymarket>", ready)
            self.assertIn("fla-sj-p1-over-05", ready)
            sent = handle_prompt_line(state, "")
            blob = "\n".join(sent)
            self.assertIn("POLYMARKET", blob)
            self.assertIn("KALSHI DRY-RUN", blob)
            self.assertTrue(
                "POLYMARKET DRY-RUN" in blob or "POLYMARKET SKIPPED" in blob
            )
            self.assertIn("polymarket_submitted", state.confirm_report)
            total = int(state.confirm_report["polymarket_submitted"]) + int(
                state.confirm_report["polymarket_skipped"]
            )
            self.assertEqual(total, int(state.confirm_report["ready"]))

    def test_ready_line_tags_polymarket(self) -> None:
        ns = nhl_args()
        ns.backend = "polymarket"
        ns.color = "never"
        state = make_headless_state(
            seed_series="KXNHLGAME",
            game_code="nhl-fla-ana-2026-10-04",
            rows=[
                MarketRow(
                    ticker="tsc-nhl-fla-ana-2026-10-04-p1-0pt5",
                    title="1st period over 0.5",
                    event_ticker="nhl-fla-ana-2026-10-04",
                    series_ticker="KXNHL1PTOTAL",
                    status="open",
                    raw={
                        "sportsMarketType": "hockey_team_first_period_total",
                        "line": 0.5,
                    },
                )
            ],
            args=ns,
        )
        from sports_engine.browse import DraftPlay
        from sports_engine.models import CandidateBet

        cand = CandidateBet(
            strategy_id="nhl_period",
            market_id="tsc-nhl-fla-ana-2026-10-04-p1-0pt5",
            side=BetSide.YES,
            reason="YES — P1 over 0.5",
        )
        state.session.arming.observe([cand])
        armed = state.session.arming.arm(cand.candidate_id, quantity=1)
        state.draft = DraftPlay(
            player="",
            name_tokens=(),
            kind="nhl_goal",
            armed_ids=[armed.armed_id],
            team="FLA",
        )
        blob = "\n".join(format_draft_lines(state))
        self.assertIn("<polymarket>", blob)
        self.assertNotIn("<kalshi>", blob)

    def test_poly_cfb_prompt_is_college_not_nhl(self) -> None:
        ns = nhl_args()
        ns.backend = "polymarket"
        ns.color = "never"
        state = make_headless_state(
            seed_series="KXNCAAFGAME",
            game_code="cfb-ga-ala-2026-10-10",
            rows=[
                MarketRow(
                    ticker="atc-cfb-ga-ala-2026-10-10-winner-ga",
                    title="Georgia wins",
                    event_ticker="cfb-ga-ala-2026-10-10",
                    series_ticker="KXNHLGAME",
                    status="open",
                    raw={"sportsMarketType": "football_team_full_game_winner"},
                )
            ],
            args=ns,
        )
        line = format_game_stats(state)
        self.assertIn("Q1", line)
        self.assertIn("UGA", line)
        self.assertIn("ALA", line)
        self.assertNotIn("P1", line)
        self.assertNotIn("AWAY", line)
        self.assertTrue(any(
            type(eng).__name__ == "FgLadderStrategy"
            for eng in state.session.strategy_engine._strategies
        ))

    def test_poly_fg_arms_uga_1h_team_total_after_3(self) -> None:
        stale = MarketRow(
            ticker="tsc-cfb-ga-ala-2026-10-10-tt1h-ga-4pt5",
            title="Georgia over 4.5 total points in 1st half",
            event_ticker="cfb-ga-ala-2026-10-10",
            series_ticker="KXNHLGAME",
            status="open",
            raw={
                "slug": "tsc-cfb-ga-ala-2026-10-10-tt1h-ga-4pt5",
                "sportsMarketType": "football_team_first_half_total",
                "line": 4.5,
                "title": "Georgia over 4.5 total points in 1st half",
                "marketSides": [
                    {"long": True, "team": {"abbreviation": "GA", "name": "Georgia"}},
                    {"long": False, "team": {"abbreviation": "ALA", "name": "Alabama"}},
                ],
            },
        )
        rows = restamp_poly_rows([stale], "ncaaf")
        self.assertEqual(rows[0].series_ticker, "KXNCAAF1HTEAMTOTAL")
        from sports_engine.browse import make_browse_session

        session = make_browse_session(
            "cfb-ga-ala-2026-10-10", rows, seed_series="KXNCAAFGAME"
        )
        self.assertEqual(session.state().away, "UGA")
        first, c0, _ = arm_ncaaf_fg_draft(session, rows, parse_play_query("u fg"))
        self.assertEqual(c0, [])
        assert first is not None
        apply_fg_draft(session, first)
        self.assertEqual(session.state().away_score, 3)
        _d2, c1, _ = arm_ncaaf_fg_draft(session, rows, parse_play_query("ga fg"))
        self.assertEqual(
            [c.market_id.lower() for c in c1],
            ["tsc-cfb-ga-ala-2026-10-10-tt1h-ga-4pt5"],
        )

    def test_ready_line_tags_polymarket_weblinks(self) -> None:
        ns = nhl_args()
        ns.backend = "polymarket"
        ns.color = "never"
        state = make_headless_state(
            seed_series="KXNHLGAME",
            game_code="nhl-fla-ana-2026-10-04",
            rows=[
                MarketRow(
                    ticker="tsc-nhl-fla-ana-2026-10-04-p1-0pt5",
                    title="1st period over 0.5",
                    event_ticker="nhl-fla-ana-2026-10-04",
                    series_ticker="KXNHL1PTOTAL",
                    status="open",
                    raw={
                        "sportsMarketType": "hockey_team_first_period_total",
                        "line": 0.5,
                    },
                )
            ],
            args=ns,
        )
        from sports_engine.browse import DraftPlay
        from sports_engine.models import CandidateBet

        cand = CandidateBet(
            strategy_id="nhl_period",
            market_id="tsc-nhl-fla-ana-2026-10-04-p1-0pt5",
            side=BetSide.YES,
            reason="YES — P1 over 0.5",
        )
        state.session.arming.observe([cand])
        armed = state.session.arming.arm(cand.candidate_id, quantity=1)
        state.draft = DraftPlay(
            player="",
            name_tokens=(),
            kind="nhl_goal",
            armed_ids=[armed.armed_id],
            team="FLA",
        )
        ns.verbose_weblinks = True
        ns.venue_slugs = {"polymarket": "nhl-fla-ana-2026-10-04"}
        linked = "\n".join(format_draft_lines(state))
        self.assertIn(
            "https://polymarket.us/sports/nhl/nhl-fla-ana-2026-10-04?market=tsc-nhl-fla-ana-2026-10-04-p1-0pt5",
            linked,
        )
        self.assertNotIn("TSC-NHL", linked)

    def test_fg_count_prop_is_not_team_total(self) -> None:
        prop = classify_polymarket_market(
            {
                "slug": "astatc-cfb-txam-missr-2026-10-10-fg-h-2pt5",
                "question": "Team Total Field Goals Made: Over 2.5",
                "title": "Missouri over 2.5 total field goals",
                "sportsMarketType": "football_team_total_field_goals_made",
                "line": 2.5,
            },
            sport="ncaaf",
            team_aliases={"MIZZ": ("mizz", "missr", "missouri")},
        )
        self.assertEqual(prop.kind, "")
        team_tot = infer_intent(
            _row(
                "KXNCAAF1HTEAMTOTAL-26OCT10TXAMMIZZ-MIZZ3",
                "KXNCAAF1HTEAMTOTAL",
                "MIZZ 1H over 2.5",
                2.5,
                game="26OCT10TXAMMIZZ",
            ),
            BetSide.YES,
            game_code="26OCT10TXAMMIZZ",
        )
        self.assertEqual(team_tot.kind, "team_total")
        self.assertIsNone(PolymarketVenue([prop], sport="ncaaf").resolve(team_tot))


class TestWeblinks(unittest.TestCase):
    def test_kalshi_and_poly_urls(self) -> None:
        from sports_engine.weblinks import kalshi_market_url, polymarket_market_url
        from sports_trader import build_arg_parser

        self.assertEqual(
            kalshi_market_url(
                "KXNCAAF1QTOTAL-26OCT10TXAMMIZZ-3",
                "KXNCAAF1QTOTAL",
            ),
            "https://kalshi.com/markets/kxncaaf1qtotal/kxncaaf1qtotal-26oct10txammizz-3",
        )
        self.assertEqual(
            polymarket_market_url(
                "astatc-cfb-txam-missr-2026-10-10-fg-h-2pt5",
                "cfb-txam-missr-2026-10-10",
            ),
            "https://polymarket.us/sports/cfb/cfb-txam-missr-2026-10-10?market=astatc-cfb-txam-missr-2026-10-10-fg-h-2pt5",
        )
        self.assertEqual(
            polymarket_market_url(
                "TSC-CFB-GA-ALA-2026-10-10-TT1H-GA-7PT5",
                "cfb-ga-ala-2026-10-10",
            ),
            "https://polymarket.us/sports/cfb/cfb-ga-ala-2026-10-10?market=tsc-cfb-ga-ala-2026-10-10-tt1h-ga-7pt5",
        )
        ns = build_arg_parser().parse_args(
            ["--demo", "--verbose-weblinks", "kxnhlgame-26oct01flasj"]
        )
        self.assertTrue(ns.verbose_weblinks)


if __name__ == "__main__":
    unittest.main()

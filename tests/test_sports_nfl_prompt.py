#!/usr/bin/env python3
"""NFL scrolling prompt: team fg/td like CFB, pp for player. No TTY."""

from __future__ import annotations

import argparse
import unittest
from types import SimpleNamespace

from kalshi_sports_trader import (
    format_game_stats,
    handle_prompt_line,
    make_headless_state,
    prompt_marker,
    run_key_script,
)
from tests.test_sports_play_protocol import fixture as player_fixture


def row(ticker, title, *, series, floor=None, team=None):
    raw: dict = {}
    if floor is not None:
        raw["floor_strike"] = floor
    if team:
        raw["custom"] = {"football_team": team}
    return SimpleNamespace(
        ticker=ticker.upper(),
        title=title,
        series_ticker=series.upper(),
        yes_sub_title=title,
        raw=raw,
    )


def team_fixture():
    g = "26SEP27KCMIA"
    return [
        row(f"KXNFLFIRSTTDTEAM-{g}-KC", "Kansas City scores first TD", series="KXNFLFIRSTTDTEAM"),
        row(f"KXNFLFIRSTTDTEAM-{g}-MIA", "Miami scores first TD", series="KXNFLFIRSTTDTEAM"),
        row(f"KXNFLFIRSTTDTEAM-{g}-NONE", "No team scores a TD", series="KXNFLFIRSTTDTEAM"),
        row(f"KXNFL1QTOTAL-{g}-3", "Over 2.5 1Q points scored", series="KXNFL1QTOTAL", floor=2.5),
        row(f"KXNFL1QTOTAL-{g}-6", "Over 5.5 1Q points scored", series="KXNFL1QTOTAL", floor=5.5),
        row(f"KXNFL1QTOTAL-{g}-8", "Over 7.5 1Q points scored", series="KXNFL1QTOTAL", floor=7.5),
        row(f"KXNFL1HTOTAL-{g}-3", "Over 2.5 1H points scored", series="KXNFL1HTOTAL", floor=2.5),
        row(f"KXNFL1HTEAMTOTAL-{g}-KC5", "Kansas City scores over 4.5 1H points", series="KXNFL1HTEAMTOTAL", floor=4.5),
        row(f"KXNFLFG-{g}-KC1", "Kansas City: 1+ Field Goals", series="KXNFLFG", floor=0.5),
        row(f"KXNFLGAME-{g}-KC", "Kansas City wins", series="KXNFLGAME"),
        row(f"KXNFL1Q-{g}-KC", "Kansas City wins the 1st quarter", series="KXNFL1Q"),
    ]


def args():
    return argparse.Namespace(
        live=False, count=1, count_yes=1, slippage_cents=1, color="never", backend="kalshi"
    )


class TestNflPrompt(unittest.TestCase):
    def _state(self, rows=None, game="26SEP27KCMIA"):
        state = make_headless_state(
            seed_series="KXNFLGAME",
            game_code=game,
            rows=rows or team_fixture(),
            args=args(),
        )
        state.script_mode = False
        return state

    def test_stats_are_quarter_not_filter(self) -> None:
        state = self._state()
        line = format_game_stats(state)
        self.assertIn("Q1", line)
        self.assertIn("KC", line)
        self.assertIn("MIA", line)
        self.assertNotIn("P1", line)

    def test_k_fg_arms_totals_not_fg_ladder(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "k fg")
        blob = "\n".join(armed)
        self.assertTrue(any(line.startswith("READY ") for line in armed))
        self.assertIn("1QTOTAL-26SEP27KCMIA-3", blob)
        self.assertIn("1HTOTAL-26SEP27KCMIA-3", blob)
        self.assertNotIn("KXNFLFG", blob)
        self.assertNotIn("KXNFLGAME-26SEP27KCMIA-KC", blob)
        self.assertEqual(state.session.state().away_score, 0)
        sent = handle_prompt_line(state, "")
        self.assertTrue(any("recorded" in line.lower() for line in sent))
        self.assertEqual(state.session.state().away_score, 3)

    def test_k_td_arms_first_team_and_overs_not_7pt5(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "k td")
        blob = "\n".join(armed)
        self.assertIn("FIRSTTDTEAM-26SEP27KCMIA-KC", blob)
        self.assertIn("FIRSTTDTEAM-26SEP27KCMIA-MIA", blob)
        self.assertIn("FIRSTTDTEAM-26SEP27KCMIA-NONE", blob)
        self.assertIn("1QTOTAL-26SEP27KCMIA-3", blob)
        self.assertIn("1QTOTAL-26SEP27KCMIA-6", blob)
        self.assertNotIn("1QTOTAL-26SEP27KCMIA-8", blob)
        self.assertNotIn("KXNFLGAME-26SEP27KCMIA-KC", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().away_score, 6)

    def test_script_b_fg_matches_prompt_not_ladder(self) -> None:
        state = make_headless_state(
            seed_series="KXNFLGAME",
            game_code="26SEP27KCMIA",
            rows=team_fixture(),
            args=args(),
        )
        report = run_key_script(state, "/ k fg Enter")
        self.assertIn("1QTOTAL", report.get("message") or "")
        self.assertNotIn("KXNFLFG", report.get("message") or "")
        self.assertNotIn("no FG ladder", report.get("message") or "")
        drafts = [e for e in report["log"] if e["event"] == "draft"]
        armed = {
            b["ticker"] for e in drafts for b in e.get("armed") or []
        }
        self.assertTrue(any("1QTOTAL" in t for t in armed), armed)
        self.assertFalse(any("KXNFLFG" in t for t in armed), armed)
        ladder = run_key_script(
            make_headless_state(
                seed_series="KXNFLGAME",
                game_code="26SEP27KCMIA",
                rows=team_fixture(),
                args=args(),
            ),
            "/ fg k Enter",
        )
        self.assertIn("KXNFLFG", ladder.get("message") or "")

    def test_qend_arms(self) -> None:
        state = self._state()
        handle_prompt_line(state, "k fg")
        handle_prompt_line(state, "")
        armed = handle_prompt_line(state, "qend")
        blob = "\n".join(armed)
        self.assertTrue(any(line.startswith("READY ") for line in armed))
        self.assertIn("KXNFL1Q", blob)

    def test_nopat_after_td_clears_extra_and_unblocks_qend(self) -> None:
        state = self._state()
        handle_prompt_line(state, "k fg")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "m fg")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().away_score, 3)
        self.assertEqual(state.session.state().home_score, 3)
        handle_prompt_line(state, "qend")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().quarter, 2)
        handle_prompt_line(state, "m td")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 9)
        self.assertEqual(state.session.state().game_tds, 1)
        self.assertEqual(state.session.pending_extra_team, "MIA")
        blocked = "\n".join(handle_prompt_line(state, "qend"))
        self.assertIn("extra MIA pending", blocked)
        self.assertIn("nopat", blocked)
        self.assertIn("no2pt", blocked)
        self.assertIn("defsp2pt", blocked)
        self.assertIsNone(state.draft)
        miss = "\n".join(handle_prompt_line(state, "nopat"))
        self.assertIn("missed PAT", miss)
        self.assertEqual(state.session.state().home_score, 9)
        self.assertEqual(state.session.state().game_tds, 1)
        self.assertIsNone(state.session.pending_extra_team)
        armed = handle_prompt_line(state, "qend")
        self.assertTrue(any(line.startswith("READY ") for line in armed))

    def test_no2pt_keeps_score_and_rejects_without_pending(self) -> None:
        state = self._state()
        none = "\n".join(handle_prompt_line(state, "no2pt"))
        self.assertIn("no TD waiting", none)
        handle_prompt_line(state, "m td")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.pending_extra_team, "MIA")
        miss = "\n".join(handle_prompt_line(state, "no2pt"))
        self.assertIn("failed 2PT", miss)
        self.assertEqual(state.session.state().home_score, 6)
        self.assertIsNone(state.session.pending_extra_team)

    def test_defsp2pt_gives_defense_two(self) -> None:
        state = self._state()
        none = "\n".join(handle_prompt_line(state, "defsp2pt"))
        self.assertIn("no TD waiting", none)
        handle_prompt_line(state, "m td")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.pending_extra_team, "MIA")
        self.assertEqual(state.session.state().home_score, 6)
        self.assertEqual(state.session.state().away_score, 0)
        armed = handle_prompt_line(state, "defsp2pt")
        self.assertTrue(any(line.startswith("READY ") for line in armed))
        self.assertTrue(any("7.5" in line for line in armed))
        sent = handle_prompt_line(state, "")
        blob = "\n".join(sent)
        self.assertIn("D/ST 2PT", blob)
        self.assertIn("KC", blob)
        self.assertEqual(state.session.state().home_score, 6)
        self.assertEqual(state.session.state().away_score, 2)
        self.assertIsNone(state.session.pending_extra_team)

    def test_script_nopat_after_td(self) -> None:
        state = make_headless_state(
            seed_series="KXNFLGAME",
            game_code="26SEP27KCMIA",
            rows=team_fixture(),
            args=args(),
        )
        report = run_key_script(state, "/ m td Enter Enter / nopat Enter")
        self.assertEqual(report["state"]["home_score"], 6)
        self.assertEqual(report["state"]["game_tds"], 1)
        self.assertIsNone(state.session.pending_extra_team)
        self.assertIn("missed PAT", report.get("message") or "")

    def test_pp_then_player_td_re(self) -> None:
        state = self._state(rows=player_fixture(), game="26SEP17DETBUF")
        opened = handle_prompt_line(state, "pp")
        self.assertEqual(prompt_marker(state), "pp> ")
        self.assertTrue(any("pp>" in line for line in opened))
        locked = handle_prompt_line(state, "shakir")
        self.assertEqual(prompt_marker(state), "pp shakir,khalil> ")
        self.assertTrue(any("player" in line.lower() and "td" in line.lower() for line in locked))
        armed = handle_prompt_line(state, "td re")
        blob = "\n".join(armed)
        self.assertIn("KXNFLFIRSTTD-26SEP17DETBUF-BUFKSHAKIR10", blob)
        self.assertIn("KXNFLPASSTDS", blob)
        self.assertEqual(state.session.state().away_score, 0)

    def test_pp_prefix_lists_last_names(self) -> None:
        g = "26SEP17DETBUF"
        rows = player_fixture() + [
            row(
                f"KXNFLTD-{g}-BUFWA1-1",
                "Carson Wentz: 1+ touchdowns",
                series="KXNFLTD",
                floor=0.5,
                team="team-buf",
            ),
            row(
                f"KXNFLTD-{g}-BUFWA2-1",
                "Deshaun Watson: 1+ touchdowns",
                series="KXNFLTD",
                floor=0.5,
                team="team-buf",
            ),
        ]
        state = self._state(rows=rows, game=g)
        handle_prompt_line(state, "pp")
        listed = handle_prompt_line(state, "w")
        blob = "\n".join(listed).lower()
        self.assertEqual(prompt_marker(state), "pp> ")
        self.assertTrue("wentz" in blob and "watson" in blob)

    def test_pp_one_liner(self) -> None:
        state = self._state(rows=player_fixture(), game="26SEP17DETBUF")
        armed = handle_prompt_line(state, "pp shakir td re")
        blob = "\n".join(armed)
        self.assertIn("KXNFLFIRSTTD-26SEP17DETBUF-BUFKSHAKIR10", blob)
        self.assertIn("PASSTDS", blob)


if __name__ == "__main__":
    unittest.main()

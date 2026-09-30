#!/usr/bin/env python3
"""NHL goal / pend / ot. No network."""

from __future__ import annotations

import argparse
import unittest
from types import SimpleNamespace

from kalshi_sports_trader import handle_prompt_line, make_headless_state
from sports_engine.catalog import teams_from_game_code
from sports_engine.play_protocol import parse_play_query


def row(ticker, title, *, series, floor=None):
    raw: dict = {}
    if floor is not None:
        raw["floor_strike"] = floor
    return SimpleNamespace(
        ticker=ticker.upper(),
        title=title,
        series_ticker=series.upper(),
        yes_sub_title=title,
        raw=raw,
    )


def fixture():
    g = "26OCT01FLASJ"
    rows = []
    for p, word in ((1, "1st"), (2, "2nd"), (3, "3rd")):
        rows.extend(
            [
                row(f"KXNHL{p}P-{g}-FLA", f"Florida wins the {word} period", series=f"KXNHL{p}P"),
                row(f"KXNHL{p}P-{g}-SJ", f"San Jose wins the {word} period", series=f"KXNHL{p}P"),
                row(f"KXNHL{p}P-{g}-TIE", f"{word} period tie", series=f"KXNHL{p}P"),
                row(
                    f"KXNHL{p}PSPREAD-{g}-FLA2",
                    f"Florida wins {word} Period by over 1.5 goals",
                    series=f"KXNHL{p}PSPREAD",
                    floor=1.5,
                ),
                row(
                    f"KXNHL{p}PSPREAD-{g}-SJ2",
                    f"San Jose wins {word} Period by over 1.5 goals",
                    series=f"KXNHL{p}PSPREAD",
                    floor=1.5,
                ),
                row(
                    f"KXNHL{p}PTOTAL-{g}-1",
                    f"{word} Period: Over 0.5 points scored",
                    series=f"KXNHL{p}PTOTAL",
                    floor=0.5,
                ),
                row(
                    f"KXNHL{p}PTOTAL-{g}-2",
                    f"{word} Period: Over 1.5 points scored",
                    series=f"KXNHL{p}PTOTAL",
                    floor=1.5,
                ),
                row(
                    f"KXNHL{p}PTOTAL-{g}-3",
                    f"{word} Period: Over 2.5 points scored",
                    series=f"KXNHL{p}PTOTAL",
                    floor=2.5,
                ),
            ]
        )
    rows.append(
        row(
            f"KXNHLF10G-{g}-Y",
            "Either team to score in the first 10 minutes",
            series="KXNHLF10G",
            floor=1,
        )
    )
    rows.extend(
        [
            row(f"KXNHLGAME-{g}-FLA", "Florida wins", series="KXNHLGAME"),
            row(f"KXNHLGAME-{g}-SJ", "San Jose wins", series="KXNHLGAME"),
            row(f"KXNHLOT-{g}-1", "Game goes to overtime", series="KXNHLOT", floor=0.5),
            row(f"KXNHLSPREAD-{g}-FLA2", "Florida wins by over 1.5 goals", series="KXNHLSPREAD", floor=1.5),
            row(f"KXNHLSPREAD-{g}-FLA3", "Florida wins by over 2.5 goals", series="KXNHLSPREAD", floor=2.5),
            row(f"KXNHLSPREAD-{g}-SJ2", "San Jose wins by over 1.5 goals", series="KXNHLSPREAD", floor=1.5),
            row(f"KXNHLSPREAD-{g}-SJ3", "San Jose wins by over 2.5 goals", series="KXNHLSPREAD", floor=2.5),
        ]
    )
    for team in ("FLA", "SJ"):
        for n, floor in ((2, 1.5), (3, 2.5), (4, 3.5), (5, 4.5), (6, 5.5)):
            rows.append(
                row(
                    f"KXNHLTEAMTOTAL-{g}-{team}{n}",
                    f"{team} over {floor} goals scored",
                    series="KXNHLTEAMTOTAL",
                    floor=floor,
                )
            )
    for n, floor in (
        (2, 1.5),
        (3, 2.5),
        (4, 3.5),
        (5, 4.5),
        (6, 5.5),
        (7, 6.5),
        (8, 7.5),
        (9, 8.5),
        (10, 9.5),
    ):
        rows.append(
            row(
                f"KXNHLTOTAL-{g}-{n}",
                f"Full Game: Over {floor} goals scored",
                series="KXNHLTOTAL",
                floor=floor,
            )
        )
    return rows


def args():
    return argparse.Namespace(live=False, count=1, count_yes=1, slippage_cents=1)


class TestNhlPrompt(unittest.TestCase):
    def _state(self):
        state = make_headless_state(
            seed_series="KXNHLGAME",
            game_code="26OCT01FLASJ",
            rows=fixture(),
            args=args(),
        )
        state.script_mode = False
        return state

    def test_teams_from_code(self) -> None:
        self.assertEqual(teams_from_game_code("26OCT01FLASJ"), ("FLA", "SJ"))
        q = parse_play_query("fl g")
        self.assertEqual(q.kind, "goal")
        self.assertEqual(q.name_tokens, ("fl",))

    def test_first_goal_clears_p1_over_and_f10g_not_game(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "fl g")
        blob = "\n".join(armed)
        self.assertTrue(any(line.startswith("READY ") for line in armed))
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-1", blob)
        self.assertIn("KXNHLF10G-26OCT01FLASJ-Y", blob)
        self.assertNotIn("KXNHLGAME-", blob)
        self.assertNotIn("KXNHLSPREAD-", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 0)
        self.assertEqual(state.session.state().away_score, 1)

    def test_second_goal_clears_team_and_game_1_5(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        armed = handle_prompt_line(state, "fl g")
        blob = "\n".join(armed)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-2", blob)
        self.assertIn("KXNHLTEAMTOTAL-26OCT01FLASJ-FLA2", blob)
        self.assertIn("KXNHLTOTAL-26OCT01FLASJ-2", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().away_score, 2)

    def test_pend_settles_period_not_game(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        pend = handle_prompt_line(state, "pend")
        blob = "\n".join(pend)
        self.assertIn("KXNHL1P-26OCT01FLASJ-FLA", blob)
        self.assertIn("KXNHL1P-26OCT01FLASJ-TIE", blob)
        self.assertNotIn("KXNHLGAME-", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().quarter, 2)

    def test_p3_not_tied_settles_game_and_no_ot(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().quarter, 3)
        pend = handle_prompt_line(state, "pend")
        blob = "\n".join(pend)
        self.assertIn("KXNHLGAME-26OCT01FLASJ-FLA", blob)
        self.assertIn("KXNHLOT-26OCT01FLASJ-1", blob)
        self.assertTrue(any("NO — overtime" in line for line in pend))
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().quarter, 3)

    def test_tied_p3_then_ot(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "sj g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        pend = handle_prompt_line(state, "pend")
        blob = "\n".join(pend)
        self.assertNotIn("KXNHLGAME-", blob)
        self.assertNotIn("KXNHLOT-", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().quarter, 4)
        ot = handle_prompt_line(state, "ot")
        self.assertTrue(any("KXNHLOT-26OCT01FLASJ-1" in line for line in ot))
        self.assertTrue(any("YES — overtime" in line for line in ot))
        handle_prompt_line(state, "")
        armed = handle_prompt_line(state, "fl g")
        blob = "\n".join(armed)
        self.assertIn("KXNHLGAME-26OCT01FLASJ-FLA", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().away_score, 2)
        self.assertEqual(state.session.state().home_score, 1)


if __name__ == "__main__":
    unittest.main()

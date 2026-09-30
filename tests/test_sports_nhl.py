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
        q = parse_play_query("fl g 8:23")
        self.assertEqual(q.kind, "goal")
        self.assertEqual(q.name_tokens, ("fl",))
        self.assertEqual(q.clock, "8:23")

    def test_goal_without_clock_does_not_arm_f10g(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "fl g")
        blob = "\n".join(armed)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-1", blob)
        self.assertNotIn("KXNHLF10G-", blob)
        self.assertNotIn("KXNHLGAME-", blob)
        self.assertNotIn("KXNHLSPREAD-", blob)
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().away_score, 1)
        self.assertEqual(state.session.state().home_score, 0)

    def test_p1_goal_before_10_arms_f10g_yes(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "fl g 7:30")
        blob = "\n".join(armed)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-1", blob)
        self.assertIn("YES — goal in first 10 min", blob)
        self.assertIn("KXNHLF10G-26OCT01FLASJ-Y", blob)

    def test_p1_first_goal_after_10_does_not_yes_f10g(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "fl g 14:30")
        blob = "\n".join(armed)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-1", blob)
        self.assertNotIn("YES — goal in first 10 min", blob)
        self.assertIn("NO — goal in first 10 min", blob)

    def test_p1_1_0_pend_resolves_and_accounts(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        pend = handle_prompt_line(state, "pend")
        blob = "\n".join(pend)
        self.assertIn("YES — FLA wins P1", blob)
        self.assertIn("NO — SJ wins P1", blob)
        self.assertIn("NO — P1 tie", blob)
        self.assertIn("NO — FLA P1 by 1.5+", blob)
        self.assertIn("NO — SJ P1 by 1.5+", blob)
        self.assertIn("NO — P1 over 1.5", blob)
        self.assertIn("NO — P1 over 2.5", blob)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-2", blob)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-3", blob)
        self.assertNotIn("KXNHLGAME-", blob)
        ready_n = int(next(line.split()[1] for line in pend if line.startswith("READY ")))
        self.assertEqual(ready_n, 7)
        sent = handle_prompt_line(state, "")
        report = state.confirm_report
        self.assertEqual(report["ready"], 7)
        self.assertEqual(report["submitted"] + report["skipped"] + report["failed"], 7)
        status_n = sum(1 for line in sent if line.startswith("ORDER STATUS:"))
        self.assertEqual(status_n, 7)
        self.assertTrue(any("KXNHL1PTOTAL-26OCT01FLASJ-2" in line for line in sent))
        self.assertTrue(any("KXNHL1PTOTAL-26OCT01FLASJ-3" in line for line in sent))
        self.assertEqual(state.session.state().quarter, 2)
        self.assertEqual(state.session.state().away_score, 1)

    def test_p2_period_score_not_game_score(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "sj g")
        handle_prompt_line(state, "")
        st = state.session.state()
        self.assertEqual(st.away_score, 1)
        self.assertEqual(st.home_score, 1)
        self.assertEqual(st.away_score - st.away_score_at_q_start, 0)
        self.assertEqual(st.home_score - st.home_score_at_q_start, 1)
        pend = handle_prompt_line(state, "pend")
        blob = "\n".join(pend)
        self.assertIn("YES — SJ wins P2", blob)
        self.assertIn("NO — FLA wins P2", blob)
        self.assertIn("NO — P2 tie", blob)
        self.assertNotIn("KXNHLGAME-", blob)

    def test_active_p3_tied_rejects_ot(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "sj g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        st = state.session.state()
        self.assertEqual(st.quarter, 3)
        self.assertEqual(st.away_score, st.home_score)
        self.assertFalse(st.regulation_ended)
        out = handle_prompt_line(state, "ot")
        blob = "\n".join(out)
        self.assertIn("ERROR", blob)
        self.assertIn("regulation has ended tied", blob)
        self.assertIsNone(state.draft)

    def test_p3_tied_pend_arms_ot_yes(self) -> None:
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
        self.assertIn("YES — overtime", blob)
        self.assertIn("KXNHLOT-26OCT01FLASJ-1", blob)
        self.assertNotIn("KXNHLGAME-", blob)
        handle_prompt_line(state, "")
        self.assertTrue(state.session.state().regulation_ended)
        self.assertEqual(state.session.state().quarter, 4)

    def test_p3_not_tied_pend_arms_ot_no(self) -> None:
        state = self._state()
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pend")
        handle_prompt_line(state, "")
        pend = handle_prompt_line(state, "pend")
        blob = "\n".join(pend)
        self.assertIn("KXNHLGAME-26OCT01FLASJ-FLA", blob)
        self.assertIn("NO — overtime", blob)
        handle_prompt_line(state, "")
        self.assertTrue(state.session.state().regulation_ended)
        self.assertEqual(state.session.state().quarter, 3)
        out = handle_prompt_line(state, "ot")
        self.assertIn("ERROR", "\n".join(out))

    def test_echo_orders_still_accounts_no_ask_legs(self) -> None:
        state = self._state()
        state.args._echo_orders = True
        handle_prompt_line(state, "fl g")
        handle_prompt_line(state, "")
        pend = handle_prompt_line(state, "pend")
        ready_n = int(next(line.split()[1] for line in pend if line.startswith("READY ")))
        sent = handle_prompt_line(state, "")
        report = state.confirm_report
        self.assertEqual(report["ready"], ready_n)
        self.assertEqual(report["submitted"] + report["skipped"] + report["failed"], ready_n)
        self.assertTrue(any(line.startswith("SUBMITTED ") for line in sent))
        echo = "\n".join(state.order_echo)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-2", echo)
        self.assertIn("KXNHL1PTOTAL-26OCT01FLASJ-3", echo)
        self.assertGreaterEqual(
            sum(1 for line in state.order_echo if line.startswith("ORDER STATUS:")),
            ready_n,
        )


if __name__ == "__main__":
    unittest.main()

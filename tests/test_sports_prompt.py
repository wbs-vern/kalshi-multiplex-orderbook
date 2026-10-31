#!/usr/bin/env python3
"""NCAAF scrolling prompt. No TTY."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kalshi_sports_trader import (
    SESSION_BETS,
    SessionBet,
    format_order_lines,
    handle_prompt_line,
    make_headless_state,
)
from sports_engine.game_save import import_session, load_save, prompt_history_path
from tests.test_sports_ncaaf import args, fixture


class TestNcaafPrompt(unittest.TestCase):
    def _state(self):
        state = make_headless_state(
            seed_series="KXNCAAFGAME",
            game_code="26SEP26MISSFLA",
            rows=fixture(),
            args=args(),
        )
        state.script_mode = False
        return state

    def test_f_td_then_empty_enter_sends(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "f td")
        self.assertTrue(any(line.startswith("READY ") for line in armed))
        self.assertTrue(any("c cancels" in line for line in armed))
        self.assertTrue(any("YES" in line and "FLA" in line for line in armed))
        self.assertTrue(any(line.startswith("  NO") and "MISS" in line for line in armed))
        blob = "\n".join(armed)
        self.assertNotIn("unknown", blob.lower())
        self.assertIn("FLA scores first TD", blob)
        self.assertIn("MISS scores first TD", blob)
        self.assertIn("no team scores a TD", blob)
        self.assertFalse(any("YES YES" in line for line in armed))
        self.assertEqual(state.session.state().home_score, 0)
        sent = handle_prompt_line(state, "")
        self.assertTrue(any("recorded" in line.lower() or "sent" in line.lower() for line in sent))
        self.assertEqual(state.session.state().home_score, 6)
        self.assertIsNone(state.draft)

    def test_pat_and_o_and_no_slash(self) -> None:
        state = self._state()
        handle_prompt_line(state, "f td")
        handle_prompt_line(state, "")
        pat = handle_prompt_line(state, "pat")
        self.assertTrue(any(line.startswith("READY ") for line in pat))
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 7)
        orders = handle_prompt_line(state, "o")
        self.assertTrue(orders[0].startswith("ORDERS") or orders == ["no orders"])
        # dry-run confirm records session bets
        self.assertNotEqual(orders, ["no orders"])

    def test_brute_force_buys_at_97(self) -> None:
        state = self._state()
        state.args.brute_force = True
        before = len(SESSION_BETS.bets)
        handle_prompt_line(state, "f td")
        sent = handle_prompt_line(state, "")
        self.assertTrue(any(line.startswith("ORDER STATUS:") for line in sent))
        self.assertTrue(any("brute-force" in line.lower() for line in sent))
        self.assertTrue(any("sent" in line.lower() for line in sent))
        new = SESSION_BETS.bets[before:]
        self.assertGreater(len(new), 0)
        self.assertTrue(all(b.limit_cents == 97 for b in new))
        self.assertTrue(any(b.side == "no" for b in new))
        self.assertTrue(any(b.side == "yes" for b in new))

    def test_live_o_uses_exchange_not_session_ghosts(self) -> None:
        state = self._state()
        state.args.live = True
        state.script_mode = True
        old_bets = list(SESSION_BETS.bets)
        old_pos = dict(SESSION_BETS.exchange_positions)
        old_ord = list(SESSION_BETS.exchange_orders)
        try:
            SESSION_BETS.bets[:] = [
                SessionBet(
                    ticker="KXNCAAFFIRSTTDTEAM-26SEP26MISSFLA-FLA",
                    title="Florida scores first TD",
                    count=1,
                    limit_cents=97,
                    ts=0.0,
                    live=True,
                    dry_run=False,
                )
            ]
            SESSION_BETS.exchange_positions = {}
            SESSION_BETS.exchange_orders = []
            lines = format_order_lines(state)
            blob = "\n".join(lines)
            self.assertIn("no resting orders", blob)
            self.assertNotIn("session-live", blob)
            SESSION_BETS.exchange_orders = [
                {
                    "ticker": "KXNCAAF1QTOTAL-26SEP26MISSFLA-3",
                    "side": "YES",
                    "qty": 1,
                    "filled": 0,
                    "initial": 1,
                    "status": "resting",
                    "source": "resting",
                    "title": "",
                }
            ]
            lines = format_order_lines(state)
            self.assertTrue(any(line.startswith("OPEN ORDERS 1") for line in lines))
            self.assertTrue(any("KXNCAAF1QTOTAL-26SEP26MISSFLA-3" in line for line in lines))
        finally:
            SESSION_BETS.bets[:] = old_bets
            SESSION_BETS.exchange_positions = old_pos
            SESSION_BETS.exchange_orders = old_ord

    def test_f_saf(self) -> None:
        state = self._state()
        handle_prompt_line(state, "f saf")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 2)
        self.assertIsNone(state.session.pending_extra_team)

    def test_f_fg(self) -> None:
        state = self._state()
        armed = handle_prompt_line(state, "f fg")
        self.assertTrue(any(line.startswith("READY ") for line in armed))
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 3)

    def test_rb_undoes_td_and_asks_sell(self) -> None:
        state = self._state()
        handle_prompt_line(state, "f td")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 6)
        rb = handle_prompt_line(state, "rb")
        self.assertEqual(state.session.state().home_score, 0)
        self.assertTrue(any("rolled back" in line for line in rb))
        self.assertTrue(any("sell them" in line for line in rb))
        self.assertIsNotNone(state.rollback_offer)
        keep = handle_prompt_line(state, "n")
        self.assertEqual(keep, ["kept those positions"])
        armed = handle_prompt_line(state, "f td")
        self.assertTrue(any("FIRSTTDTEAM" in line for line in armed))

    def test_rb_then_y_sells(self) -> None:
        state = self._state()
        handle_prompt_line(state, "f td")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "rb")
        sold = handle_prompt_line(state, "y")
        self.assertTrue(any(line.startswith("SELL ") or line.startswith("sold ") for line in sold))
        self.assertTrue(any("DRY-RUN SELL" in line or line.startswith("sold ") for line in sold))

    def test_rb_pat_restores_extra_window(self) -> None:
        state = self._state()
        handle_prompt_line(state, "f td")
        handle_prompt_line(state, "")
        handle_prompt_line(state, "pat")
        handle_prompt_line(state, "")
        self.assertEqual(state.session.state().home_score, 7)
        handle_prompt_line(state, "rb")
        self.assertEqual(state.session.state().home_score, 6)
        self.assertEqual(state.session.pending_extra_team, "FLA")

    def test_save_and_load_restores_state_not_orders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = self._state()
            state.args.save_root = tmp
            handle_prompt_line(state, "f td")
            handle_prompt_line(state, "")
            self.assertEqual(state.session.state().home_score, 6)
            self.assertEqual(state.session.pending_extra_team, "FLA")
            sent_before = set(state.session.sent_markets)
            self.assertTrue(sent_before)
            out = handle_prompt_line(state, "save q1")
            self.assertTrue(any(line.startswith("saved q1") for line in out))
            loaded = make_headless_state(
                seed_series="KXNCAAFGAME",
                game_code="26SEP26MISSFLA",
                rows=fixture(),
                args=args(),
            )
            loaded.script_mode = False
            data = load_save(
                env="prod",
                game_code="26SEP26MISSFLA",
                name="q1",
                root=Path(tmp),
            )
            import_session(loaded.session, data)
            self.assertEqual(loaded.session.state().home_score, 6)
            self.assertEqual(loaded.session.pending_extra_team, "FLA")
            self.assertEqual(loaded.session.sent_markets, sent_before)
            self.assertEqual(loaded.session.state().home_score, state.session.state().home_score)
            handle_prompt_line(state, "pat")
            handle_prompt_line(state, "")
            self.assertEqual(state.session.state().home_score, 7)
            loaded_in_prompt = handle_prompt_line(state, "load q1")
            self.assertTrue(any(line.startswith("loaded q1") for line in loaded_in_prompt))
            self.assertTrue(any("no orders submitted" in line for line in loaded_in_prompt))
            self.assertEqual(state.session.state().home_score, 6)
            self.assertEqual(state.session.pending_extra_team, "FLA")
            self.assertEqual(state.session.sent_markets, sent_before)
            self.assertIsNone(state.draft)
            again = handle_prompt_line(state, "load")
            self.assertTrue(any(line.startswith("loaded q1") for line in again))

    def test_prompt_history_path_is_per_slug(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = prompt_history_path("prod", "nfl-mia-nyj-2026-10-25", root=root)
            b = prompt_history_path("prod", "NFL-MIA-NYJ-2026-10-25", root=root)
            c = prompt_history_path("prod", "nfl-buf-lar-2026-10-12", root=root)
            self.assertEqual(a, b)
            self.assertNotEqual(a, c)
            self.assertEqual(a.name, "history")
            self.assertTrue(str(a).startswith(str(root)))

    def test_c_cancels_armed_bundle(self) -> None:
        state = self._state()
        handle_prompt_line(state, "f td")
        self.assertIsNotNone(state.draft)
        out = handle_prompt_line(state, "c")
        self.assertTrue(any("cancelled" in line and "f td" in line for line in out))
        self.assertTrue(any("not sent" in line for line in out))
        self.assertIsNone(state.draft)
        self.assertEqual(state.session.state().home_score, 0)
        self.assertFalse(state.session.sent_markets)

    def test_quit(self) -> None:
        state = self._state()
        self.assertEqual(handle_prompt_line(state, "q"), ["quit"])


if __name__ == "__main__":
    unittest.main()

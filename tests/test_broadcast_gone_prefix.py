#!/usr/bin/env python3
"""Closed mention words must not unique-snap Enter onto a live sibling."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from kalshi_broadcast_word_trader import (
    SharedBroadcastState,
    autocomplete_suggestions_for_prefix,
    colliding_prefix_groups,
    format_autocomplete_suggestion,
    select_autocomplete_suggestion,
)


def _args() -> SimpleNamespace:
    return SimpleNamespace(
        min_word_len=1,
        count=1,
        count_yes=1,
        count_no=1,
        autocomplete=True,
        autocomplete_min_chars=1,
        autocomplete_limit=20,
        trade_controls=True,
        ws_orderbook=False,
        ws_required=False,
        mention_side="yes",
        allow_orders_after_end=False,
        live=False,
        brute_force=False,
        brute_price=None,
        transcript_file=None,
    )


def _word(ticker: str, word: str) -> dict:
    return {
        "ticker": ticker,
        "yes_sub_title": word,
        "custom_strike": {"Word": word},
    }


class TestGonePrefix(unittest.TestCase):
    def _state(self) -> SharedBroadcastState:
        return SharedBroadcastState(
            [_word("KX-TAX", "tax"), _word("KX-TALERICO", "talerico")],
            args=_args(),
        )

    def test_colliding_prefix_tax_talerico(self) -> None:
        groups = colliding_prefix_groups(
            {"tax": ["KX-TAX"], "talerico": ["KX-TALERICO"]}
        )
        self.assertEqual(groups, [("ta", ("talerico", "tax"))])

    def test_same_market_aliases_are_not_collisions(self) -> None:
        groups = colliding_prefix_groups(
            {
                "ai": ["KX-AI"],
                "artificial intelligence": ["KX-AI"],
                "europe": ["KX-EU"],
                "european": ["KX-EU"],
                "flood": ["KX-FL"],
                "flooding": ["KX-FL"],
                "impeach": ["KX-IMP"],
                "impeachment": ["KX-IMP"],
                "poland": ["KX-PL"],
                "polish": ["KX-PL"],
            }
        )
        self.assertEqual(groups, [])

    def test_collisions_are_distinct_markets_only(self) -> None:
        groups = dict(
            colliding_prefix_groups(
                {
                    "data center": ["KX-DC"],
                    "dow": ["KX-DOW"],
                    "ice": ["KX-ICE"],
                    "impeach": ["KX-IMP"],
                    "impeachment": ["KX-IMP"],
                    "iran": ["KX-IR"],
                    "iranian": ["KX-IR"],
                    "measles": ["KX-MEAS"],
                    "midterm": ["KX-MID"],
                    "poland": ["KX-PL"],
                    "polish": ["KX-PL"],
                    "pope leo": ["KX-POPE"],
                }
            )
        )
        self.assertEqual(groups["d"], ("data center", "dow"))
        self.assertEqual(groups["i"], ("ice", "impeach", "iran"))
        self.assertEqual(groups["m"], ("measles", "midterm"))
        self.assertEqual(groups["po"], ("poland", "pope leo"))
        self.assertNotIn("pol", groups)
        self.assertNotIn("impeach", groups)
        self.assertNotIn("iran", groups)
        self.assertNotIn("a", groups)
        self.assertNotIn("europe", groups)

    def test_tal_keeps_closed_talerico_not_only_tax(self) -> None:
        state = self._state()
        args = _args()
        state.finished_market_keys.add("KX-TALERICO")
        hits = autocomplete_suggestions_for_prefix(state, args, "tal")
        words = [h.market_word.lower() for h in hits]
        self.assertIn("talerico", words)
        gone = next(h for h in hits if h.market_word.lower() == "talerico")
        self.assertTrue(gone.gone)
        self.assertIn("GONE", format_autocomplete_suggestion(gone, False))
        tax_hits = [h for h in hits if h.market_word.lower() == "tax"]
        self.assertEqual(tax_hits, [])

    def test_ta_shows_both_after_talerico_closes(self) -> None:
        state = self._state()
        args = _args()
        state.finished_market_keys.add("KX-TALERICO")
        hits = autocomplete_suggestions_for_prefix(state, args, "ta")
        words = sorted(h.market_word.lower() for h in hits)
        self.assertEqual(words, ["talerico", "tax"])

    def test_enter_on_gone_does_not_send(self) -> None:
        state = self._state()
        args = _args()
        state.finished_market_keys.add("KX-TALERICO")
        hits = autocomplete_suggestions_for_prefix(state, args, "tal")
        gone = next(h for h in hits if h.gone)
        with mock.patch("kalshi_broadcast_word_trader.handle_detected_word") as queued, mock.patch(
            "kalshi_broadcast_word_trader.safe_print"
        ):
            select_autocomplete_suggestion(
                state=state, args=args, suggestion=gone, typed_tail="tal"
            )
            queued.assert_not_called()

    def test_p_prioritizes_live_poland_over_gone_pope(self) -> None:
        state = SharedBroadcastState(
            [
                _word("KX-PL", "poland"),
                _word("KX-POPE", "pope leo"),
                _word("KX-ICE", "ice"),
                _word("KX-IR", "iran"),
            ],
            args=_args(),
        )
        args = _args()
        state.finished_market_keys.update({"KX-POPE", "KX-ICE"})
        p_hits = autocomplete_suggestions_for_prefix(state, args, "p")
        self.assertEqual([h.market_word.lower() for h in p_hits], ["poland", "pope leo"])
        self.assertFalse(p_hits[0].gone)
        self.assertTrue(p_hits[1].gone)
        po_hits = autocomplete_suggestions_for_prefix(state, args, "po")
        self.assertEqual(po_hits[0].market_word.lower(), "poland")
        self.assertTrue(any(h.market_word.lower() == "pope leo" and h.gone for h in po_hits))
        pop_hits = autocomplete_suggestions_for_prefix(state, args, "pop")
        self.assertEqual([h.market_word.lower() for h in pop_hits], ["pope leo"])
        self.assertTrue(pop_hits[0].gone)
        i_hits = autocomplete_suggestions_for_prefix(state, args, "i")
        self.assertEqual(i_hits[0].market_word.lower(), "iran")
        self.assertFalse(i_hits[0].gone)
        self.assertTrue(any(h.market_word.lower() == "ice" and h.gone for h in i_hits))

    def test_tax_still_sends_when_typed_in_full(self) -> None:
        state = self._state()
        args = _args()
        state.finished_market_keys.add("KX-TALERICO")
        hits = autocomplete_suggestions_for_prefix(state, args, "tax")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].market_word.lower(), "tax")
        self.assertFalse(hits[0].gone)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Per-event mention notes: --add-note and Ctrl-R load."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from kalshi_broadcast_word_trader import (
    SharedBroadcastState,
    load_mention_notes,
    mention_notes_path,
    note_for_market,
    parse_args,
    remaining_actionable_market_prob_lines,
    run_add_note,
)


def _args(**kwargs):
    base = dict(ticker="KXWORLDNEWSMENTION", market_event="26NOV11", add_note="bessent", note=None)
    base.update(kwargs)
    return SimpleNamespace(**base)


class TestBroadcastNotes(unittest.TestCase):
    def test_path_is_event_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = mention_notes_path(_args(), state_dir=Path(tmp))
            self.assertEqual(path.name, "kxworldnewsmention-26nov11.json")

    def test_add_note_writes_and_matches_bessent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = _args(note="treasury secretary moved to secure location due to iran")
            self.assertEqual(run_add_note(args, state_dir=root), 0)
            path = root / "kxworldnewsmention-26nov11.json"
            payload = json.loads(path.read_text())
            self.assertEqual(
                payload["bessent"],
                "treasury secretary moved to secure location due to iran",
            )
            notes = load_mention_notes(args, state_dir=root)
            market = {
                "ticker": "KXWORLDNEWSMENTION-26NOV11-BESS",
                "yes_sub_title": "Bessent",
                "custom_strike": {"Word": "Bessent"},
            }
            self.assertIn("treasury secretary", note_for_market(market, notes))

    def test_empty_note_clears(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = _args(note="keep me")
            run_add_note(args, state_dir=root)
            args.note = ""
            run_add_note(args, state_dir=root)
            notes = load_mention_notes(args, state_dir=root)
            self.assertEqual(notes, {})

    def test_missing_file_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            notes = load_mention_notes(_args(), state_dir=Path(tmp))
            self.assertEqual(notes, {})

    def test_add_note_parse_defaults_prod(self) -> None:
        argv = [
            "kalshi_broadcast_word_trader.py",
            "kxworldnewsmention-26nov11",
            "--add-note",
            "bessent",
            "--note",
            "treasury",
        ]
        with mock.patch("sys.argv", argv):
            args = parse_args()
        self.assertEqual(args.add_note, "bessent")
        self.assertEqual(args.note, "treasury")
        self.assertEqual(args.kalshi_env, "prod")
        self.assertEqual(args.ticker, "KXWORLDNEWSMENTION")
        self.assertEqual(args.market_event, "26NOV11")

    def test_open_market_list_shows_note_without_ctrl_r(self) -> None:
        trader_args = SimpleNamespace(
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
            ticker="KXWORLDNEWSMENTION",
            market_event="26NOV11",
            display_wide_spread_cents=15,
        )
        state = SharedBroadcastState(
            [
                {
                    "ticker": "KXWORLDNEWSMENTION-26NOV11-BESS",
                    "yes_sub_title": "Bessent",
                    "custom_strike": {"Word": "Bessent"},
                }
            ],
            args=trader_args,
        )
        with mock.patch(
            "kalshi_broadcast_word_trader.load_mention_notes",
            return_value={"bessent": "treasury secretary moved to secure location due to iran"},
        ):
            lines = remaining_actionable_market_prob_lines(state, trader_args, limit=10)
        joined = "\n".join(lines)
        self.assertIn("Bessent", joined)
        self.assertIn(" | YES=", joined)
        self.assertNotIn("KXWORLDNEWSMENTION", joined)
        self.assertIn("     treasury secretary moved to secure location due to iran", joined)


if __name__ == "__main__":
    unittest.main()

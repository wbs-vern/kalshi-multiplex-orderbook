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
    load_mention_notes,
    mention_notes_path,
    note_for_market,
    parse_args,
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


if __name__ == "__main__":
    unittest.main()

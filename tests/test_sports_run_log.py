#!/usr/bin/env python3
"""Prompt run save/replay. No network."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kalshi_sports_trader import handle_prompt_line, make_headless_state, replay_prompt_lines
from sports_engine.run_log import load_run, start_run
from tests.test_sports_ncaaf import args, fixture


class TestPromptRunLog(unittest.TestCase):
    def test_save_last_and_named_replay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = start_run(
                env="prod",
                game_code="26SEP26MISSFLA",
                name="q1",
                root=root,
            )
            first.append("f td")
            first.append("")
            first.append("pat")
            last = load_run(env="prod", game_code="26SEP26MISSFLA", name="last", root=root)
            named = load_run(env="prod", game_code="26SEP26MISSFLA", name="q1", root=root)
            self.assertEqual(last.lines, ["f td", "", "pat"])
            self.assertEqual(named.name, "q1")
            self.assertEqual(named.lines, last.lines)

    def test_replay_prompt_lines_sends(self) -> None:
        state = make_headless_state(
            seed_series="KXNCAAFGAME",
            game_code="26SEP26MISSFLA",
            rows=fixture(),
            args=args(),
        )
        state.script_mode = False
        out = replay_prompt_lines(state, ["f td", "", "q"])
        self.assertTrue(any("READY" in line for line in out))
        self.assertTrue(any("sent" in line.lower() for line in out))
        self.assertEqual(state.session.state().home_score, 6)
        self.assertNotEqual(out[-1], "quit")


if __name__ == "__main__":
    unittest.main()

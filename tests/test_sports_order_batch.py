#!/usr/bin/env python3
"""Submit all Kalshi legs, then STATUS from the list. No network."""

from __future__ import annotations

import threading
import time
import unittest

from sports_engine.kalshi_batch import KalshiPending, run_kalshi_batch


def _item(ticker: str, *, live: bool = True) -> KalshiPending:
    return KalshiPending(
        ticker=ticker,
        side="yes",
        summary=f"KALSHI LIVE BUY YES {ticker}",
        title=ticker,
        count=1,
        limit_cents=97,
        v2={"ticker": ticker},
        live=live,
    )


class TestKalshiBatch(unittest.TestCase):
    def test_echo_all_submitting_before_any_status(self) -> None:
        lines: list[str] = []
        items = [_item("A"), _item("B"), _item("C")]
        started = threading.Barrier(3)

        def post(item: KalshiPending):
            started.wait(timeout=1)
            time.sleep(0.02)
            return {"http_status": 201, "response": {"order": {"ticker": item.ticker}}}

        def finish(item, info, err):
            self.assertIsNone(err)
            return True, f"LIVE SENT {item.ticker}"

        out = run_kalshi_batch(
            items,
            echo=lines.append,
            post=post,
            finish_live=finish,
            record_dry=lambda _i: None,
        )
        self.assertEqual([p.ticker for p, _ok, _s in out], ["A", "B", "C"])
        submitting = [i for i, line in enumerate(lines) if line.startswith("ORDER SUBMITTING:")]
        status = [i for i, line in enumerate(lines) if line.startswith("ORDER STATUS:")]
        self.assertEqual(len(submitting), 3)
        self.assertEqual(len(status), 3)
        self.assertLess(max(submitting), min(status))

    def test_dry_run_skips_post(self) -> None:
        posted: list[str] = []
        items = [_item("A", live=False), _item("B", live=False)]
        items[0].v2 = None
        items[1].v2 = None
        lines: list[str] = []
        run_kalshi_batch(
            items,
            echo=lines.append,
            post=lambda item: posted.append(item.ticker),
            finish_live=lambda *_a: (True, "nope"),
            record_dry=lambda _i: None,
        )
        self.assertEqual(posted, [])
        self.assertTrue(all("not submitted" in line for line in lines if line.startswith("ORDER STATUS:")))


class TestConfirmBatchEcho(unittest.TestCase):
    def test_td_echo_submitting_then_status(self) -> None:
        from tests.test_sports_ncaaf import args, fixture
        from kalshi_sports_trader import handle_prompt_line, make_headless_state

        ns = args()
        state = make_headless_state(
            seed_series="KXNCAAFGAME",
            game_code="26SEP26MISSFLA",
            rows=fixture(),
            args=ns,
        )
        state.script_mode = False
        handle_prompt_line(state, "f td")
        handle_prompt_line(state, "")
        echo = list(state.order_echo)
        submitting = [i for i, line in enumerate(echo) if line.startswith("ORDER SUBMITTING:")]
        status = [i for i, line in enumerate(echo) if line.startswith("ORDER STATUS:")]
        self.assertGreaterEqual(len(submitting), 2)
        self.assertEqual(len(submitting), len(status))
        self.assertLess(max(submitting), min(status))


if __name__ == "__main__":
    unittest.main()

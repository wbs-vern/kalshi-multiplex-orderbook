#!/usr/bin/env python3
"""Fill-count parsing from Kalshi submit bodies. No network."""

from __future__ import annotations

import unittest

from kalshi_sports_trader import extract_filled_count_from_submit_info


class TestFillCount(unittest.TestCase):
    def test_direct_fill_count(self) -> None:
        filled, src = extract_filled_count_from_submit_info(
            {"response": {"order": {"fill_count": "3.00"}}},
            5,
        )
        self.assertEqual(filled, 3)
        self.assertEqual(src, "response_fill_count")

    def test_remaining_count(self) -> None:
        filled, src = extract_filled_count_from_submit_info(
            {"response": {"order": {"count": "5", "remaining_count": "2"}}},
            5,
        )
        self.assertEqual(filled, 3)
        self.assertEqual(src, "response_remaining_count")

    def test_missing(self) -> None:
        filled, src = extract_filled_count_from_submit_info({"response": {"order": {}}}, 1)
        self.assertIsNone(filled)
        self.assertEqual(src, "fill_count_unavailable")


if __name__ == "__main__":
    unittest.main()

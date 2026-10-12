from __future__ import annotations

import base64
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from sports_engine.venues.polymarket_auth import (
    auth_headers,
    format_poly_fill,
    order_payload,
    parse_poly_positions,
    resolve_polymarket_auth,
)
from sports_engine.venues.polymarket_client import best_contract_ask
from check_api_keys import format_kalshi_balance, format_polymarket_balance


def _secret() -> str:
    return base64.b64encode(os.urandom(32)).decode("ascii")


class TestPolymarketAuth(unittest.TestCase):
    def test_loads_config_files(self) -> None:
        secret = _secret()
        with self._tmp() as root:
            (root / "polymarket-key-id.txt").write_text(" key-uuid-1 \n", encoding="utf-8")
            (root / "polymarket-secret-key.txt").write_text(secret + "\n", encoding="utf-8")
            auth = resolve_polymarket_auth(config_dir=root, environ={})
        assert auth is not None
        self.assertEqual(auth.key_id, "key-uuid-1")
        self.assertEqual(auth.secret_key, secret)
        self.assertIn("polymarket-key-id.txt", auth.key_id_source)
        self.assertNotIn(secret, auth.key_id_hint)
        self.assertNotIn(secret, auth.key_id_source)

    def test_env_overrides_files(self) -> None:
        secret = _secret()
        with self._tmp() as root:
            (root / "polymarket-key-id.txt").write_text("file-id", encoding="utf-8")
            (root / "polymarket-secret-key.txt").write_text(_secret(), encoding="utf-8")
            auth = resolve_polymarket_auth(
                config_dir=root,
                environ={
                    "POLYMARKET_KEY_ID": "env-id",
                    "POLYMARKET_SECRET_KEY": secret,
                },
            )
        assert auth is not None
        self.assertEqual(auth.key_id, "env-id")
        self.assertEqual(auth.secret_key, secret)
        self.assertEqual(auth.key_id_source, "env:POLYMARKET_KEY_ID")

    def test_missing_required(self) -> None:
        with self._tmp() as root:
            with self.assertRaises(RuntimeError) as ctx:
                resolve_polymarket_auth(config_dir=root, environ={})
            self.assertIn("polymarket-key-id.txt", str(ctx.exception))
            self.assertIsNone(
                resolve_polymarket_auth(config_dir=root, environ={}, required=False)
            )

    def test_signed_headers_do_not_include_secret(self) -> None:
        secret = _secret()
        auth = resolve_polymarket_auth(
            key_id="abc",
            secret_key=secret,
            environ={},
            config_dir=Path("/tmp"),
        )
        assert auth is not None
        headers = auth_headers(auth, "GET", "/v1/account/balances")
        blob = " ".join(headers.values())
        self.assertIn("X-PM-Access-Key", headers)
        self.assertEqual(headers["X-PM-Access-Key"], "abc")
        self.assertNotIn(secret, blob)
        self.assertTrue(headers["X-PM-Signature"])

    def test_balance_formatters(self) -> None:
        self.assertIn(
            "cash=$12.34",
            format_kalshi_balance({"balance": 1234}),
        )
        text = format_polymarket_balance(
            {
                "balances": [
                    {
                        "currency": "USD",
                        "currentBalance": 50.5,
                        "buyingPower": 40,
                    }
                ]
            }
        )
        self.assertIn("USD", text)
        self.assertIn("current=$50.50", text)
        self.assertNotIn("secret", text.lower())

    def test_order_payload_yes_and_no(self) -> None:
        yes = order_payload(
            market_slug="abc", side="YES", quantity=2, contract_price=0.97
        )
        self.assertEqual(yes["intent"], "ORDER_INTENT_BUY_LONG")
        self.assertEqual(yes["price"]["value"], "0.97")
        self.assertEqual(yes["quantity"], 2)
        self.assertTrue(yes["synchronousExecution"])
        no = order_payload(
            market_slug="abc", side="NO", quantity=1, contract_price=0.97
        )
        self.assertEqual(no["intent"], "ORDER_INTENT_BUY_SHORT")
        self.assertEqual(no["price"]["value"], "0.03")

    def test_book_uses_offers_and_bbo(self) -> None:
        from unittest.mock import patch

        bbo = {"marketData": {"bestAsk": {"value": "0.42", "currency": "USD"}}}
        with patch(
            "sports_engine.venues.polymarket_client._http_get_json", return_value=bbo
        ):
            self.assertEqual(best_contract_ask("tsc-nfl-buf-lar-1q", "YES"), 0.42)
        from sports_engine.venues.polymarket_client import market_bbo

        bbo2 = {
            "marketData": {
                "bestBid": {"value": "0.41", "currency": "USD"},
                "bestAsk": {"value": "0.42", "currency": "USD"},
            }
        }
        with patch(
            "sports_engine.venues.polymarket_client._http_get_json", return_value=bbo2
        ):
            self.assertEqual(market_bbo("tsc-nfl-buf-lar-1q"), (0.41, 0.42))
        book = {
            "marketData": {
                "offers": [{"px": {"value": "0.55", "currency": "USD"}, "qty": "3"}],
                "bids": [{"px": {"value": "0.54", "currency": "USD"}, "qty": "2"}],
            }
        }
        with patch(
            "sports_engine.venues.polymarket_client._http_get_json", return_value=book
        ):
            self.assertEqual(best_contract_ask("tsc-nfl-buf-lar-1q", "YES"), 0.55)
            self.assertEqual(best_contract_ask("tsc-nfl-buf-lar-1q", "NO"), 0.46)

    def test_fill_line(self) -> None:
        self.assertIn(
            "filled=0/1",
            format_poly_fill(
                {
                    "order": {
                        "cumQuantity": 0,
                        "quantity": 1,
                        "state": "ORDER_STATE_CANCELED",
                    }
                },
                1,
            ),
        )
        self.assertIn(
            "filled=1/1",
            format_poly_fill(
                {"cumQuantity": 1, "quantity": 1, "state": "ORDER_STATE_FILLED"}, 1
            ),
        )
        self.assertIn(
            "filled=1/1",
            format_poly_fill(
                {
                    "id": "ord-1",
                    "executions": [
                        {
                            "type": "EXECUTION_TYPE_FILL",
                            "lastShares": "1",
                            "order": {
                                "cumQuantity": 1,
                                "quantity": 1,
                                "state": "ORDER_STATE_FILLED",
                            },
                        }
                    ],
                },
                1,
            ),
        )

    def test_parse_poly_positions(self) -> None:
        parsed = parse_poly_positions(
            {
                "positions": {
                    "tsc-nfl-buf-lar-2026-10-12-1q-1pt5": {
                        "netPositionDecimal": "1",
                        "cost": {"value": "0.97", "currency": "USD"},
                        "cashValue": {"value": "0.01", "currency": "USD"},
                        "marketMetadata": {
                            "slug": "tsc-nfl-buf-lar-2026-10-12-1q-1pt5",
                            "title": "Over 1.5 total points in 1st quarter",
                        },
                    },
                    "other-market": {"netPositionDecimal": "0"},
                }
            }
        )
        hit = parsed["TSC-NFL-BUF-LAR-2026-10-12-1Q-1PT5"]
        self.assertEqual(hit["net"], 1)
        self.assertEqual(hit["paid_dollars"], 0.97)
        self.assertEqual(hit["avg_cents"], 97)
        self.assertEqual(hit["now_cents"], 98)
        self.assertNotIn("OTHER-MARKET", parsed)

    def test_parse_brute_price(self) -> None:
        from sports_trader import brute_limit_cents, limit_ceiling_cents, parse_brute_price

        self.assertEqual(parse_brute_price("97"), 97)
        self.assertEqual(parse_brute_price("0.95"), 95)
        self.assertEqual(parse_brute_price("95c"), 95)
        self.assertEqual(brute_limit_cents(SimpleNamespace()), 97)
        self.assertEqual(brute_limit_cents(SimpleNamespace(brute_price=90)), 90)
        self.assertEqual(limit_ceiling_cents(SimpleNamespace()), 97)
        self.assertEqual(limit_ceiling_cents(SimpleNamespace(limit_ceiling=99)), 99)

    def _tmp(self):
        import tempfile
        from contextlib import contextmanager

        @contextmanager
        def ctx():
            with tempfile.TemporaryDirectory() as name:
                yield Path(name)

        return ctx()


if __name__ == "__main__":
    unittest.main()

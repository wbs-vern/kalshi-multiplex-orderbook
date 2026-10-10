#!/usr/bin/env python3
"""Prove Kalshi and Polymarket US API keys by fetching wallet balances.

Does not print secrets. Default is both venues.

    ./check_api_keys.py --prod
    ./check_api_keys.py --prod --venue polymarket
    ./check_api_keys.py --demo --venue kalshi

Kalshi: ~/.config/kalshi-multiplex-orderbook/prod.env + prod.private-key.pem
Polymarket US: polymarket-key-id.txt + polymarket-secret-key.txt in that same dir
  (or POLYMARKET_KEY_ID / POLYMARKET_SECRET_KEY).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sports_engine.venues.polymarket_auth import (
    get_account_balances,
    resolve_polymarket_auth,
)


def _kx_auth():
    try:
        from kx_orderbooks import auth as auth_mod
        return auth_mod
    except Exception:
        pass
    import importlib.util
    import sys

    path = ROOT / "kx_orderbooks" / "auth.py"
    spec = importlib.util.spec_from_file_location("kx_orderbooks.auth", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load kx_orderbooks.auth")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["kx_orderbooks.auth"] = mod
    spec.loader.exec_module(mod)
    return mod

PROD_REST = "https://api.elections.kalshi.com/trade-api/v2"
DEMO_REST = "https://demo-api.kalshi.co/trade-api/v2"
KALSHI_BALANCE_PATH = "/trade-api/v2/portfolio/balance"


def _money(value: Any) -> str:
    if value is None:
        return "?"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-9 and abs(number) >= 100:
        return f"${number / 100:.2f} ({int(number)}c)"
    return f"${number:.2f}"


def format_kalshi_balance(payload: Any) -> str:
    body = payload if isinstance(payload, dict) else {}
    inner = body.get("balance")
    if isinstance(inner, dict):
        body = inner
    cash = body.get("balance", body.get("cash_balance", body.get("portfolio_value")))
    parts = [f"cash={_money(cash)}"]
    for key in ("payout", "portfolio_value"):
        if key in body and body.get(key) != cash:
            parts.append(f"{key}={_money(body.get(key))}")
    return " ".join(parts)


def format_polymarket_balance(payload: Any) -> str:
    body = payload if isinstance(payload, dict) else {}
    rows = body.get("balances")
    if isinstance(rows, list) and rows:
        bits = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            ccy = str(row.get("currency") or "USD")
            bits.append(
                f"{ccy} current={_money(row.get('currentBalance'))} "
                f"buying_power={_money(row.get('buyingPower'))}"
            )
        if bits:
            return " | ".join(bits)
    if "currentBalance" in body or "buyingPower" in body:
        return (
            f"current={_money(body.get('currentBalance'))} "
            f"buying_power={_money(body.get('buyingPower'))}"
        )
    return json.dumps(body, sort_keys=True)[:240]


def kalshi_get_balance(kalshi_env: str) -> Any:
    kx = _kx_auth()
    auth = kx.resolve_kalshi_auth(kalshi_env)
    host = DEMO_REST if kalshi_env == "demo" else PROD_REST
    url = host.rstrip("/") + "/portfolio/balance"
    headers = kx.create_ws_headers(
        api_key_id=auth.api_key_id,
        private_key=auth.load_private_key(),
        method="GET",
        path=KALSHI_BALANCE_PATH,
    )
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc


def check_kalshi(kalshi_env: str) -> int:
    try:
        auth = _kx_auth().resolve_kalshi_auth(kalshi_env)
    except Exception as extra:  # noqa: BLE001
        print(f"KALSHI {kalshi_env}  FAIL  {extra}")
        return 1
    print(
        f"KALSHI {kalshi_env}  key={auth.api_key_hint}  "
        f"source={auth.api_key_source}"
    )
    try:
        payload = kalshi_get_balance(kalshi_env)
        print(f"  GET /portfolio/balance  OK  {format_kalshi_balance(payload)}")
        return 0
    except Exception as extra:  # noqa: BLE001
        print(f"  GET /portfolio/balance  FAIL  {extra}")
        return 1


def check_polymarket() -> int:
    try:
        auth = resolve_polymarket_auth()
    except Exception as extra:  # noqa: BLE001
        print(f"POLYMARKET  FAIL  {extra}")
        return 1
    print(
        f"POLYMARKET  key={auth.key_id_hint}  source={auth.key_id_source}"
    )
    try:
        payload = get_account_balances(auth)
        print(f"  GET /v1/account/balances  OK  {format_polymarket_balance(payload)}")
        return 0
    except Exception as extra:  # noqa: BLE001
        print(f"  GET /v1/account/balances  FAIL  {extra}")
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    env = parser.add_mutually_exclusive_group(required=True)
    env.add_argument("--prod", action="store_true", help="Kalshi production keys")
    env.add_argument("--demo", action="store_true", help="Kalshi demo keys")
    parser.add_argument(
        "--venue",
        choices=("all", "kalshi", "polymarket"),
        default="all",
        help="Which venue(s) to ping (default all)",
    )
    args = parser.parse_args(argv)
    kalshi_env = "demo" if args.demo else "prod"
    rc = 0
    if args.venue in {"all", "kalshi"}:
        rc |= check_kalshi(kalshi_env)
    if args.venue in {"all", "polymarket"}:
        rc |= check_polymarket()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

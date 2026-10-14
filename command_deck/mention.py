"""Load mention words and submit BUY YES through the existing trader."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch

from command_deck.sports import SportsError, validate_game_id

REPO = Path(__file__).resolve().parent.parent
_lock = threading.Lock()
_cache: dict[str, list[dict[str, str]]] = {}


def _ensure_repo_path() -> None:
    root = str(REPO)
    if root not in sys.path:
        sys.path.insert(0, root)


def next_letters(words: list[str], prefix: str) -> list[str]:
    needle = str(prefix or "").lower()
    seen: set[str] = set()
    out: list[str] = []
    for word in words:
        text = str(word or "")
        if not text.lower().startswith(needle):
            continue
        if len(text) <= len(needle):
            continue
        ch = text[len(needle)].upper()
        if not ch.isalnum() or ch in seen:
            continue
        seen.add(ch)
        out.append(ch)
    return sorted(out)


def filter_words(words: list[str], prefix: str) -> list[str]:
    needle = str(prefix or "").lower()
    if not needle:
        return list(words)
    return [w for w in words if str(w).lower().startswith(needle)]


def _parse_trader_argv(argv: list[str]):
    _ensure_repo_path()
    from kalshi_broadcast_word_trader import parse_args

    with patch.object(sys, "argv", argv):
        return parse_args()


def load_event_words(event_id: str) -> list[dict[str, str]]:
    name = validate_game_id(event_id)
    with _lock:
        hit = _cache.get(name)
        if hit is not None:
            return list(hit)
    _ensure_repo_path()
    from kalshi_broadcast_word_trader import load_current_markets, market_word

    args = _parse_trader_argv(
        ["kalshi_broadcast_word_trader.py", name, "--dump-words"]
    )
    try:
        markets = load_current_markets(None, args)
    except Exception as exc:  # noqa: BLE001
        raise SportsError(f"word dump failed: {exc}") from exc
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for market in markets:
        word = str(market_word(market) or "").strip()
        ticker = str(market.get("ticker") or "").strip()
        if not word or not ticker or ticker.upper() in seen:
            continue
        seen.add(ticker.upper())
        rows.append({"word": word, "ticker": ticker})
    rows.sort(key=lambda row: row["word"].lower())
    with _lock:
        _cache[name] = rows
    return list(rows)


def reset_word_cache() -> None:
    with _lock:
        _cache.clear()


def buy_yes(
    event_id: str,
    ticker: str,
    *,
    live: bool = False,
    brute_force: bool = False,
    count_yes: int = 1,
    slippage_yes: int = 60,
) -> dict[str, Any]:
    name = validate_game_id(event_id)
    want = str(ticker or "").strip().upper()
    if not want:
        raise SportsError("missing ticker")
    rows = load_event_words(name)
    row = next((item for item in rows if item["ticker"].upper() == want), None)
    if row is None:
        raise SportsError("unknown word ticker")
    count = max(1, min(1000, int(count_yes)))
    slip = max(0, min(99, int(slippage_yes)))
    argv = [
        "kalshi_broadcast_word_trader.py",
        name,
        "--prod",
        "--count",
        str(count),
        "--count-yes",
        str(count),
    ]
    if live:
        argv.append("--live")
    if brute_force:
        argv.append("--brute-force")
    else:
        argv.extend(["--slippage-yes", str(slip)])
    args = _parse_trader_argv(argv)
    _ensure_repo_path()
    from kalshi_broadcast_word_trader import (
        make_client,
        place_order_for_market,
        resolve_auth_settings,
    )

    client = None
    if live:
        resolve_auth_settings(args)
        client = make_client(
            args._auth_api_key_id,
            args._auth_private_key_file,
            rest_host=args.api_host,
        )
    market = {"ticker": row["ticker"], "yes_sub_title": row["word"], "custom_strike": {"Word": row["word"]}}
    ok, status, details = place_order_for_market(
        client=client,
        args=args,
        market=market,
        side="yes",
        action="command-deck-yes",
        trigger="command-deck",
        trade_action="buy",
        count_override=count,
    )
    filled = details.get("filled_count") if isinstance(details, dict) else None
    return {
        "ok": bool(ok),
        "live": bool(live),
        "word": row["word"],
        "ticker": row["ticker"],
        "count": count,
        "brute_force": bool(brute_force),
        "status": str(status or ""),
        "filled_count": filled,
        "details": details if isinstance(details, dict) else {},
    }

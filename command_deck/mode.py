from __future__ import annotations

import os

SPORTS = "sports"
WORD = "word"


def current_mode() -> str:
    raw = os.environ.get("COMMAND_DECK_MODE", SPORTS).strip().lower()
    if raw in {WORD, "word-trader", "mentions"}:
        return WORD
    return SPORTS


def event_default() -> str:
    raw = os.environ.get("COMMAND_DECK_EVENT", "").strip().lower()
    return raw


def include_letters_default() -> bool:
    raw = os.environ.get("COMMAND_DECK_INCLUDE_LETTERS", "").strip().lower()
    return raw in {"1", "true", "yes", "letters"}


def kalshi_env_default() -> str:
    raw = os.environ.get("COMMAND_DECK_KALSHI_ENV", "").strip().lower()
    if raw in {"demo", "prod"}:
        return raw
    return ""


def kalshi_env_flag() -> str:
    return "--demo" if kalshi_env_default() == "demo" else "--prod"


def live_only_default() -> bool:
    return live_enabled()


def live_enabled() -> bool:
    raw = os.environ.get("COMMAND_DECK_LIVE", "").strip().lower()
    return raw in {"1", "true", "yes", "live"}


def brute_default() -> bool:
    raw = os.environ.get("COMMAND_DECK_BRUTE", "").strip().lower()
    return raw in {"1", "true", "yes", "brute"} or brute_price_default() is not None


def brute_price_default() -> int | None:
    raw = os.environ.get("COMMAND_DECK_BRUTE_PRICE", "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if not 1 <= value <= 97:
        return None
    return value


def _clamp_slip(raw: str, fallback: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return fallback
    return max(0, min(99, value))


def _clamp_count(raw: str, fallback: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return fallback
    return max(1, min(1000, value))


def count_yes_default() -> int:
    return _clamp_count(os.environ.get("COMMAND_DECK_COUNT_YES", "1"), 1)


def count_no_default() -> int:
    return _clamp_count(os.environ.get("COMMAND_DECK_COUNT_NO", "1"), 1)


def slippage_yes_default() -> int:
    return _clamp_slip(os.environ.get("COMMAND_DECK_SLIPPAGE_YES", "60"), 60)


def slippage_no_default() -> int:
    return _clamp_slip(os.environ.get("COMMAND_DECK_SLIPPAGE_NO", "60"), 60)


def bid_refresh_default() -> int:
    """Seconds between chip YES-ask paints. 0 = every prune."""
    raw = os.environ.get("COMMAND_DECK_BID_REFRESH", "5").strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 5
    return max(0, min(60, value))

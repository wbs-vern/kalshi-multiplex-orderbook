from __future__ import annotations

import os

SPORTS = "sports"
WORD = "word"


def current_mode() -> str:
    raw = os.environ.get("COMMAND_DECK_MODE", SPORTS).strip().lower()
    if raw in {WORD, "word-trader", "mentions"}:
        return WORD
    return SPORTS


def live_enabled() -> bool:
    raw = os.environ.get("COMMAND_DECK_PROD", "").strip().lower()
    return raw in {"1", "true", "yes", "prod"}


def brute_default() -> bool:
    raw = os.environ.get("COMMAND_DECK_BRUTE", "").strip().lower()
    return raw in {"1", "true", "yes", "brute"}


def _clamp_slip(raw: str, fallback: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return fallback
    return max(0, min(99, value))


def slippage_yes_default() -> int:
    return _clamp_slip(os.environ.get("COMMAND_DECK_SLIPPAGE_YES", "60"), 60)


def slippage_no_default() -> int:
    return _clamp_slip(os.environ.get("COMMAND_DECK_SLIPPAGE_NO", "60"), 60)

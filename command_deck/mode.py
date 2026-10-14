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

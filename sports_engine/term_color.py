"""ANSI palettes for the NCAAF prompt. Off unless the caller enables color."""

from __future__ import annotations

import re
from typing import Any

RESET = "\033[0m"
BOLD = "\033[1m"
FILL_RE = re.compile(r"filled=(\d+|\?)/(\d+)")


def _c(n: int) -> str:
    return f"\033[38;5;{n}m"


def _s(code: str) -> str:
    return f"\033[{code}m"


PALETTES: dict[str, dict[str, str]] = {
    "cool": {
        "quarter": BOLD + _c(87),
        "away": BOLD + _c(117),
        "home": BOLD + _c(213),
        "score_away": _c(153),
        "score_home": _c(219),
        "tds": BOLD + _c(147),
        "extra": _c(180),
        "live": BOLD + _c(85),
        "dry": _c(245),
        "muted": _c(245),
        "paid": BOLD + _c(221),
        "profit": BOLD + _c(84),
        "loss": BOLD + _c(203),
        "ready": BOLD + _c(159),
        "bet": BOLD + _c(15),
        "venue_kalshi": BOLD + _c(80),
        "venue_polymarket": BOLD + _c(177),
        "hint": _c(244),
        "header": BOLD + _c(81),
        "prompt": BOLD + _c(87),
        "fill_zero": BOLD + _c(203),
        "fill_low": _c(157),
        "fill_mid": _c(28),
        "fill_full": BOLD + _c(46),
    },
    "neon": {
        "quarter": BOLD + _c(51),
        "away": BOLD + _c(45),
        "home": BOLD + _c(201),
        "score_away": _c(87),
        "score_home": _c(213),
        "tds": BOLD + _c(99),
        "extra": _c(214),
        "live": BOLD + _c(46),
        "dry": _c(240),
        "muted": _c(238),
        "paid": BOLD + _c(226),
        "profit": BOLD + _c(82),
        "loss": BOLD + _c(196),
        "ready": BOLD + _c(51),
        "bet": BOLD + _c(15),
        "venue_kalshi": BOLD + _c(50),
        "venue_polymarket": BOLD + _c(201),
        "hint": _c(240),
        "header": BOLD + _c(45),
        "prompt": BOLD + _c(51),
        "fill_zero": BOLD + _c(196),
        "fill_low": _c(120),
        "fill_mid": _c(34),
        "fill_full": BOLD + _c(46),
    },
    "dim": {
        "quarter": _s("1;36"),
        "away": _s("1;34"),
        "home": _s("1;35"),
        "score_away": _s("36"),
        "score_home": _s("35"),
        "tds": _s("1;34"),
        "extra": _s("33"),
        "live": _s("1;32"),
        "dry": _s("90"),
        "muted": _s("90"),
        "paid": _s("1;33"),
        "profit": _s("1;32"),
        "loss": _s("1;31"),
        "ready": _s("1;36"),
        "bet": _s("1;37"),
        "venue_kalshi": _s("1;36"),
        "venue_polymarket": _s("1;35"),
        "hint": _s("90"),
        "header": _s("1;36"),
        "prompt": _s("1;36"),
        "fill_zero": _s("1;31"),
        "fill_low": _s("92"),
        "fill_mid": _s("32"),
        "fill_full": _s("1;32"),
    },
}

ALIASES = {"mono": "off", "none": "off", "default": "cool", "aurora": "cool"}


def normalize_palette(name: str | None) -> str:
    raw = str(name or "cool").strip().lower()
    return ALIASES.get(raw, raw)


def color_enabled(args: Any | None) -> bool:
    if args is None:
        return False
    pal = normalize_palette(getattr(args, "palette", "cool"))
    if pal in {"off", "false"}:
        return False
    mode = str(getattr(args, "color", "auto") or "auto").lower()
    if mode in {"never", "off", "no"}:
        return False
    if mode in {"always", "on", "yes"}:
        return True
    return bool(getattr(args, "_color", False))


def fill_role(filled: int, requested: int) -> str:
    if requested <= 0 or filled <= 0:
        return "fill_zero"
    if filled >= requested:
        return "fill_full"
    if filled / requested < 0.5:
        return "fill_low"
    return "fill_mid"


def color_order_echo(args: Any | None, line: str) -> str:
    """Gray order log; color filled=N/M by fill ratio."""
    text = str(line or "")
    if not text.startswith("ORDER STATUS:"):
        return paint(args, "muted", text)
    match = FILL_RE.search(text)
    if not match or match.group(1) == "?":
        return paint(args, "muted", text)
    role = fill_role(int(match.group(1)), int(match.group(2)))
    start, end = match.span()
    return (
        paint(args, "muted", text[:start])
        + paint(args, role, match.group(0))
        + paint(args, "muted", text[end:])
    )


def paint(args: Any | None, role: str, text: Any) -> str:
    body = "" if text is None else str(text)
    if not body or not color_enabled(args):
        return body
    pal = PALETTES.get(normalize_palette(getattr(args, "palette", "cool")), PALETTES["cool"])
    code = pal.get(role) or pal.get("muted") or ""
    if not code:
        return body
    return f"{code}{body}{RESET}"

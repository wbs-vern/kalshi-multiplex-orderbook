from __future__ import annotations

import os
from pathlib import Path

from command_deck.sports import validate_game_id

REPO = Path(__file__).resolve().parent.parent
DEFAULT_WORD_REL = Path("code/dev/kalshi-multiplex-orderbook/cmd_adv")


def cmd_adv_path() -> Path:
    raw = os.environ.get("COMMAND_DECK_WORD_TRADER")
    if raw:
        return Path(raw).expanduser()
    for name in ("cmd_adv", "kalshi_broadcast_word_trader.py"):
        candidate = REPO / name
        if candidate.is_file():
            return candidate
    return Path.home() / DEFAULT_WORD_REL


def clamp_count(value: int) -> int:
    return max(1, min(1000, int(value)))


def clamp_slippage(value: int) -> int:
    return max(0, min(99, int(value)))


def parse_deck_brute_price(value: str) -> int:
    from kalshi_broadcast_word_trader import parse_brute_price

    return parse_brute_price(value)


def word_argv(
    market: str,
    *,
    live: bool = False,
    brute_force: bool = False,
    brute_price: int | None = None,
    count_yes: int = 1,
    count_no: int = 1,
    slippage_yes: int = 60,
    slippage_no: int = 60,
    kalshi_env: str | None = None,
) -> list[str]:
    from command_deck.mode import kalshi_env_default

    name = validate_game_id(market)
    env = str(kalshi_env or kalshi_env_default() or "prod").strip().lower()
    args = [name, "--demo" if env == "demo" else "--prod"]
    if live:
        args.append("--live")
    args.extend(
        [
            "--trade-controls",
            "--count-yes",
            str(clamp_count(count_yes)),
            "--count-no",
            str(clamp_count(count_no)),
        ]
    )
    if brute_price is not None:
        brute_force = True
    if brute_force:
        args.append("--brute-force")
        if brute_price is not None:
            args.extend(["--brute-price", str(int(brute_price))])
    else:
        args.extend(["--slippage-yes", str(clamp_slippage(slippage_yes))])
    args.extend(["--slippage-no", str(clamp_slippage(slippage_no))])
    return args

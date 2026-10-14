from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from command_deck.jobs import submit_job
from command_deck.slugs import parse_kalshi_game

SPORTS_PROJECT = "sports"
REPO = Path(__file__).resolve().parent.parent
DEFAULT_TRADER_DIR = Path("code/dev/kalshi-multiplex-orderbook")
DEFAULT_SCRIPT_REL = DEFAULT_TRADER_DIR / "sports_trader.py"
LEGACY_SCRIPT_REL = DEFAULT_TRADER_DIR / "kalshi_sports_trader.py"
BACKENDS = "kalshi,polymarket"
GAME_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,80}$")
OUTPUT_LIMIT = 12_000
LIST_TIMEOUT_S = 45
LISTALL_TIMEOUT_S = 180
HELP_TIMEOUT_S = 15
LIST_MAX_SERIES = 8
CACHE_TIMEOUT_S = 300
PLAY_RE = re.compile(r"^[a-z0-9](?:[a-z0-9 ]{0,39})$")


class SportsError(Exception):
    """Allowlisted sports command failed or was rejected."""


@dataclass
class CommandResult:
    output: str
    job_id: str | None = None


def script_path() -> Path:
    raw = os.environ.get("COMMAND_DECK_SPORTS_TRADER")
    if raw:
        return Path(raw).expanduser()
    local = REPO / "sports_trader.py"
    if local.is_file():
        return local
    root = Path.home()
    for rel in (DEFAULT_SCRIPT_REL, LEGACY_SCRIPT_REL):
        candidate = root / rel
        if candidate.is_file():
            return candidate
    return REPO / "sports_trader.py"


def python_bin(script: Path) -> str:
    override = os.environ.get("COMMAND_DECK_SPORTS_PYTHON")
    if override:
        return override
    for name in (".venv/bin/python", "venv/bin/python"):
        candidate = script.parent / name
        if candidate.is_file():
            return str(candidate)
    return sys.executable or "python3"


def host_flag() -> str:
    mode = os.environ.get("COMMAND_DECK_SPORTS_HOST", "demo").strip().lower()
    if mode == "prod":
        return "--prod"
    return "--demo"


def validate_game_id(game: str) -> str:
    game_id = game.strip().lower()
    if not GAME_ID_RE.fullmatch(game_id):
        raise SportsError("invalid game id")
    return game_id


def run_script(args: list[str], timeout: int) -> str:
    script = script_path()
    if not script.is_file():
        raise SportsError(f"sports trader not found: {script}")
    argv = [python_bin(script), str(script), *args]
    try:
        proc = subprocess.run(
            argv,
            cwd=str(script.parent),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        partial = f"{(exc.stdout or '')}{(exc.stderr or '')}".strip()
        message = f"sports trader timed out after {timeout}s"
        if partial:
            message += "\n" + partial[-OUTPUT_LIMIT:]
        raise SportsError(message) from exc
    output = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if len(output) > OUTPUT_LIMIT:
        output = output[:OUTPUT_LIMIT] + "\n… truncated"
    if proc.returncode != 0:
        raise SportsError(output or f"exit {proc.returncode}")
    return output or "(no output)"


def sports_help() -> str:
    return run_script(["--help"], HELP_TIMEOUT_S)


def sports_status() -> str:
    script = script_path()
    exists = "yes" if script.is_file() else "NO"
    return (
        f"script={script}\n"
        f"exists={exists}\n"
        f"host={host_flag()}\n"
        f"backends={BACKENDS}\n"
        "live=never (not allowlisted)"
    )


def parse_backends(value: str | None = None) -> tuple[str, ...]:
    raw = str(value or BACKENDS).strip().lower()
    if raw in {"", "all", "both"}:
        return ("kalshi", "polymarket")
    names: list[str] = []
    for tok in raw.replace(";", ",").split(","):
        tok = tok.strip()
        if tok in {"kalshi", "polymarket"} and tok not in names:
            names.append(tok)
    if not names:
        raise SportsError("need kalshi, polymarket, or both")
    return tuple(names)


def slug_csv(game_id: str, backends: tuple[str, ...] | None = None) -> str:
    parsed = parse_kalshi_game(game_id)
    if not parsed:
        raise SportsError(f"could not map polymarket slug for {game_id}")
    names = backends or ("kalshi", "polymarket")
    slugs: list[str] = []
    for name in names:
        if name == "kalshi":
            slugs.append(parsed["kalshi"])
        elif name == "polymarket":
            slugs.append(parsed["polymarket"])
    if not slugs:
        raise SportsError("need kalshi, polymarket, or both")
    return ",".join(slugs)


def dual_prefix(game_id: str, backends: tuple[str, ...] | None = None) -> list[str]:
    game = validate_game_id(game_id)
    names = backends or ("kalshi", "polymarket")
    return ["--prod", "--backends", ",".join(names), "--slugs", slug_csv(game, names)]


def list_argv(game_id: str, backends: tuple[str, ...] | None = None) -> list[str]:
    return [*dual_prefix(game_id, backends), "--use-cache", "--list-only"]


def sports_list(
    game: str,
    *,
    max_series: int | None,
    backends: tuple[str, ...] | None = None,
) -> str:
    args = list_argv(game, backends) if max_series is not None else [
        *dual_prefix(game, backends),
        "--list-only",
    ]
    timeout = LIST_TIMEOUT_S if max_series is not None else LISTALL_TIMEOUT_S
    return run_script(args, timeout)


def cache_argv(game_id: str, backends: tuple[str, ...] | None = None) -> list[str]:
    return [*dual_prefix(game_id, backends), "--cache-market"]


def clamp_count(value: int) -> int:
    return max(1, min(1000, int(value)))


def clamp_slippage(value: int) -> int:
    return max(0, min(99, int(value)))


def browse_argv(
    game_id: str,
    *,
    count: int = 10,
    brute_force: bool = False,
    slippage: int = 10,
    backends: tuple[str, ...] | None = None,
) -> list[str]:
    args = [*dual_prefix(game_id, backends), "--use-cache", "--browse"]
    if brute_force:
        args.append("--brute-force")
    else:
        args.extend(["--slippage", str(clamp_slippage(slippage))])
    args.extend(["--count", str(clamp_count(count))])
    if "--live" in args:
        raise SportsError("live is not allowlisted")
    return args


def sports_play(game: str, shorthand: str) -> str:
    game_id = validate_game_id(game)
    play = " ".join(shorthand.lower().split())
    if not PLAY_RE.fullmatch(play):
        raise SportsError("invalid play")
    return (
        f"confirm {play!r} on {game_id}\n"
        "(echo only — live bets are not wired yet)"
    )


def sports_cache(game: str, backends: tuple[str, ...] | None = None) -> CommandResult:
    game_id = validate_game_id(game)
    if not script_path().is_file():
        raise SportsError(f"sports trader not found: {script_path()}")
    args = cache_argv(game_id, backends)
    job = submit_job(
        f"sports cache {game_id}",
        lambda: run_script(args, CACHE_TIMEOUT_S),
    )
    return CommandResult(
        output=f"command submitted\njob={job.id}",
        job_id=job.id,
    )


def dispatch_sports(command: str) -> CommandResult:
    parts = command.split()
    if parts in ([], ["help"]):
        return CommandResult(sports_help())
    if parts == ["status"]:
        return CommandResult(sports_status())
    if parts and parts[0] == "list" and 2 <= len(parts) <= 3:
        return CommandResult(
            sports_list(
                parts[1],
                max_series=LIST_MAX_SERIES,
                backends=parse_backends(parts[2] if len(parts) == 3 else None),
            )
        )
    if parts and parts[0] == "listall" and 2 <= len(parts) <= 3:
        return CommandResult(
            sports_list(
                parts[1],
                max_series=None,
                backends=parse_backends(parts[2] if len(parts) == 3 else None),
            )
        )
    if parts and parts[0] == "cache" and 2 <= len(parts) <= 3:
        return sports_cache(
            parts[1],
            parse_backends(parts[2] if len(parts) == 3 else None),
        )
    if len(parts) >= 3 and parts[0] == "play":
        return CommandResult(sports_play(parts[1], " ".join(parts[2:])))
    raise SportsError("unknown command")

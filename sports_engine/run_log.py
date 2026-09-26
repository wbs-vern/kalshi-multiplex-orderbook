"""Save NCAAF prompt lines so a session can be replayed after a restart."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_RUN_ROOT = (
    Path.home() / ".local" / "share" / "kalshi-multiplex-orderbook" / "prompt-runs"
)
_LAST_NAME = "LAST"
_RESERVED = {"last", "last.json", _LAST_NAME.lower()}


def default_run_root() -> Path:
    return DEFAULT_RUN_ROOT


def game_run_dir(env: str, game_code: str, *, root: Path | None = None) -> Path:
    env_s = str(env or "prod").lower()
    code = str(game_code or "game").upper()
    return (root or default_run_root()) / f"{env_s}-{code}"


def sanitize_run_name(name: str) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", str(name or "").strip()).strip(".-_")
    if not text:
        raise ValueError("run name is empty")
    if text.lower() in _RESERVED:
        raise ValueError("run name 'last' is reserved")
    return text[:80]


def timestamp_run_name() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


class PromptRunLog:
    def __init__(
        self,
        *,
        env: str,
        game_code: str,
        name: str,
        path: Path,
        lines: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.env = str(env or "prod").lower()
        self.game_code = str(game_code or "").upper()
        self.name = name
        self.path = path
        self.lines: list[str] = list(lines or [])
        self.meta: dict[str, Any] = dict(meta or {})

    def append(self, line: str) -> Path:
        self.lines.append(str(line))
        return self.save()

    def payload(self) -> dict[str, Any]:
        body = {
            "version": 1,
            "name": self.name,
            "kalshi_env": self.env,
            "game_code": self.game_code,
            "saved_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "lines": list(self.lines),
        }
        body.update(self.meta)
        return body

    def save(self) -> Path:
        _atomic_write(self.path, json.dumps(self.payload(), indent=2) + "\n")
        _atomic_write(self.path.parent / _LAST_NAME, self.name + "\n")
        return self.path


def start_run(
    *,
    env: str,
    game_code: str,
    name: str | None = None,
    meta: dict[str, Any] | None = None,
    root: Path | None = None,
) -> PromptRunLog:
    folder = game_run_dir(env, game_code, root=root)
    folder.mkdir(parents=True, exist_ok=True)
    raw = str(name or "").strip() or timestamp_run_name()
    stem = sanitize_run_name(raw)
    dest = folder / f"{stem}.json"
    n = 2
    while dest.exists():
        dest = folder / f"{stem}-{n}.json"
        n += 1
    log = PromptRunLog(
        env=env,
        game_code=game_code,
        name=dest.stem,
        path=dest,
        meta=meta,
    )
    log.save()
    return log


def resolve_run_name(folder: Path, name: str | None) -> str:
    wanted = str(name or "last").strip() or "last"
    if wanted.lower() in _RESERVED:
        last = folder / _LAST_NAME
        if not last.is_file():
            raise FileNotFoundError(f"no last prompt run in {folder}")
        wanted = last.read_text(encoding="utf-8").strip()
    return sanitize_run_name(wanted)


def load_run(
    *,
    env: str,
    game_code: str,
    name: str | None = "last",
    root: Path | None = None,
) -> PromptRunLog:
    folder = game_run_dir(env, game_code, root=root)
    stem = resolve_run_name(folder, name)
    path = folder / f"{stem}.json"
    if not path.is_file():
        raise FileNotFoundError(f"prompt run not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"invalid prompt run file: {path}")
    lines = data.get("lines")
    if not isinstance(lines, list):
        lines = []
    return PromptRunLog(
        env=str(data.get("kalshi_env") or env),
        game_code=str(data.get("game_code") or game_code),
        name=str(data.get("name") or stem),
        path=path,
        lines=[str(x) if x is not None else "" for x in lines],
        meta={k: v for k, v in data.items() if k not in {"version", "name", "kalshi_env", "game_code", "saved_at", "lines"}},
    )


def list_runs(
    *,
    env: str,
    game_code: str,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    folder = game_run_dir(env, game_code, root=root)
    if not folder.is_dir():
        return []
    last = ""
    last_path = folder / _LAST_NAME
    if last_path.is_file():
        last = last_path.read_text(encoding="utf-8").strip()
    out: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        name = str(data.get("name") or path.stem)
        lines = data.get("lines") if isinstance(data.get("lines"), list) else []
        out.append(
            {
                "name": name,
                "path": str(path),
                "saved_at": str(data.get("saved_at") or ""),
                "n_lines": len(lines),
                "last": name == last,
            }
        )
    return out

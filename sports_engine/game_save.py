"""Named game-state saves. Restore score/plays/sent markets, never orders."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import EventType, GameEvent
from .session import PlayRecord, SportsSession

DEFAULT_SAVE_ROOT = (
    Path.home() / ".local" / "share" / "kalshi-multiplex-orderbook" / "game-saves"
)
_LAST_NAME = "LAST"
_HISTORY_NAME = "history"
_RESERVED = {"last", "last.json", _LAST_NAME.lower()}


def default_save_root() -> Path:
    return DEFAULT_SAVE_ROOT


def game_save_dir(env: str, game_code: str, *, root: Path | None = None) -> Path:
    env_s = str(env or "prod").lower()
    code = str(game_code or "game").upper()
    return (root or default_save_root()) / f"{env_s}-{code}"


def prompt_history_path(env: str, game_code: str, *, root: Path | None = None) -> Path:
    """Readline history for this env+slug. Same folder as named saves."""
    return game_save_dir(env, game_code, root=root) / _HISTORY_NAME


def sanitize_save_name(name: str) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", str(name or "").strip()).strip(".-_")
    if not text:
        raise ValueError("save name is empty")
    if text.lower() in _RESERVED:
        raise ValueError("save name 'last' is reserved; use --load-save last")
    return text[:80]


def timestamp_save_name() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def event_to_dict(event: GameEvent) -> dict[str, Any]:
    return {
        "type": event.type.value if isinstance(event.type, EventType) else str(event.type),
        "team": event.team,
        "player": event.player,
        "quarter": event.quarter,
        "clock": event.clock,
        "ts": event.ts,
        "payload": dict(event.payload or {}),
        "source": event.source,
        "raw": event.raw,
        "event_id": event.event_id,
        "seq": event.seq,
    }


def event_from_dict(raw: dict[str, Any]) -> GameEvent:
    try:
        typ = EventType(str(raw.get("type") or "other"))
    except ValueError:
        typ = EventType.OTHER
    return GameEvent(
        type=typ,
        team=raw.get("team"),
        player=raw.get("player"),
        quarter=raw.get("quarter"),
        clock=raw.get("clock"),
        ts=float(raw.get("ts") or 0.0),
        payload=dict(raw.get("payload") or {}),
        source=raw.get("source"),
        raw=raw.get("raw"),
        event_id=str(raw.get("event_id") or ""),
        seq=raw.get("seq"),
    )


def play_to_dict(play: PlayRecord) -> dict[str, Any]:
    return {
        "kind": play.kind,
        "label": play.label,
        "n_events": int(play.n_events),
        "sent": [dict(x) for x in play.sent],
        "pending_extra_before": play.pending_extra_before,
    }


def play_from_dict(raw: dict[str, Any]) -> PlayRecord:
    return PlayRecord(
        kind=str(raw.get("kind") or ""),
        label=str(raw.get("label") or ""),
        n_events=int(raw.get("n_events") or 0),
        sent=[dict(x) for x in (raw.get("sent") or []) if isinstance(x, dict)],
        pending_extra_before=raw.get("pending_extra_before"),
    )


def export_session(session: SportsSession, *, last_play_raw: str = "") -> dict[str, Any]:
    st = session.state()
    return {
        "version": 1,
        "game_code": st.game_code,
        "away": st.away,
        "home": st.home,
        "pending_extra_team": session.pending_extra_team,
        "sent_markets": sorted(session.sent_markets),
        "last_play_raw": last_play_raw,
        "events": [event_to_dict(e) for e in session.store.events()],
        "plays": [play_to_dict(p) for p in session.plays],
    }


def import_session(session: SportsSession, data: dict[str, Any]) -> None:
    """Restore score/clock/plays/sent markets. Does not place orders."""
    session.store.clear()
    session.plays.clear()
    session.sent_markets.clear()
    session.pending_extra_team = None
    for raw in data.get("events") or []:
        if isinstance(raw, dict):
            session.store.append(event_from_dict(raw))
    session.replay()
    pending = data.get("pending_extra_team")
    session.pending_extra_team = str(pending).upper() if pending else None
    for raw in data.get("plays") or []:
        if isinstance(raw, dict):
            session.plays.append(play_from_dict(raw))
    sent = data.get("sent_markets")
    if isinstance(sent, list) and sent:
        session.sent_markets = {str(t).upper() for t in sent if t}
    else:
        session.rebuild_sent_markets()


def write_save(
    data: dict[str, Any],
    *,
    env: str,
    game_code: str,
    name: str | None = None,
    root: Path | None = None,
) -> Path:
    folder = game_save_dir(env, game_code, root=root)
    stem = sanitize_save_name(str(name or "").strip() or timestamp_save_name())
    path = folder / f"{stem}.json"
    payload = dict(data)
    payload["name"] = stem
    payload["kalshi_env"] = str(env or "prod").lower()
    payload["saved_at"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    _atomic_write(path, json.dumps(payload, indent=2) + "\n")
    _atomic_write(folder / _LAST_NAME, stem + "\n")
    return path


def resolve_save_name(folder: Path, name: str | None) -> str:
    wanted = str(name or "last").strip() or "last"
    if wanted.lower() in _RESERVED:
        last = folder / _LAST_NAME
        if not last.is_file():
            raise FileNotFoundError(f"no last save in {folder}")
        wanted = last.read_text(encoding="utf-8").strip()
    return sanitize_save_name(wanted)


def load_save(
    *,
    env: str,
    game_code: str,
    name: str | None = "last",
    root: Path | None = None,
) -> dict[str, Any]:
    folder = game_save_dir(env, game_code, root=root)
    stem = resolve_save_name(folder, name)
    path = folder / f"{stem}.json"
    if not path.is_file():
        raise FileNotFoundError(f"save not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"invalid save file: {path}")
    data["_path"] = str(path)
    data["_name"] = stem
    return data


def list_saves(
    *,
    env: str,
    game_code: str,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    folder = game_save_dir(env, game_code, root=root)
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
        out.append(
            {
                "name": name,
                "path": str(path),
                "saved_at": str(data.get("saved_at") or ""),
                "n_events": len(data.get("events") or []),
                "n_plays": len(data.get("plays") or []),
                "last": name == last,
            }
        )
    return out

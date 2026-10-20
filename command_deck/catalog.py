from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from command_deck.slugs import parse_kalshi_game
from command_deck.sports import SportsError

EVENTS_HOST = "https://api.elections.kalshi.com/trade-api/v2"
DEMO_EVENTS_HOST = "https://external-api.demo.kalshi.co/trade-api/v2"
USER_AGENT = "command-deck/0.1"
CACHE_TTL_S = 300
MENTIONS_KEY = "mentions-v3"


def mention_events_host() -> str:
    from command_deck.mode import kalshi_env_default

    if kalshi_env_default() == "demo":
        return DEMO_EVENTS_HOST
    return EVENTS_HOST


def mentions_key() -> str:
    from command_deck.mode import kalshi_env_default

    env = kalshi_env_default() or "prod"
    return f"{MENTIONS_KEY}-{env}"
MENTION_SERIES_TTL_S = 24 * 3600
MENTION_EVENT_TTL_S = 12 * 3600
MENTION_WINDOW_DAYS = 7
MENTION_EVENT_CAP = 2000

LEAGUES: dict[str, list[str]] = {
    "nhl": ["KXNHLGAME"],
    "nba": ["KXNBAGAME"],
    "nfl": ["KXNFLGAME"],
    "ncaaf": ["KXNCAAFGAME", "KXNCAAF"],
    "ncaab": ["KXNCAABGAME", "KXNCAAB"],
}

LEAGUE_LABELS = {
    "nhl": "NHL",
    "nba": "NBA",
    "nfl": "NFL",
    "ncaaf": "College Football",
    "ncaab": "College Basketball",
}

_MONTHS = {
    name: index
    for index, name in enumerate(
        ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"),
        start=1,
    )
}
_START_RE = re.compile(r"^[A-Z0-9]+-(\d{2})([A-Z]{3})(\d{2})")
_lock = threading.Lock()
_mem: dict[str, tuple[float, list[dict[str, str]]]] = {}


def cache_dir() -> Path:
    raw = os.environ.get("COMMAND_DECK_CACHE_DIR")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".cache" / "command-deck"


def reset_catalog_cache() -> None:
    with _lock:
        _mem.clear()


def _disk_path(league: str) -> Path:
    return cache_dir() / f"catalog-{league}.json"


def _get_json(
    path: str,
    params: dict[str, str],
    *,
    retries: int = 3,
    host: str | None = None,
) -> dict:
    query = urllib.parse.urlencode(params)
    url = (host or EVENTS_HOST) + path + "?" + query
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 429 and retries > 0:
            raw_wait = exc.headers.get("Retry-After") if exc.headers else None
            try:
                wait = int(raw_wait) if raw_wait else 2
            except ValueError:
                wait = 2
            time.sleep(max(1, min(15, wait)))
            return _get_json(path, params, retries=retries - 1, host=host)
        if exc.code == 429:
            raise SportsError("kalshi catalog rate limited") from exc
        raise SportsError(f"kalshi catalog failed: {exc}") from exc
    except urllib.error.URLError as exc:
        raise SportsError(f"kalshi catalog failed: {exc}") from exc
    if not raw:
        return {}
    return json.loads(raw)


def list_leagues() -> list[dict[str, str]]:
    return [{"id": key, "label": label} for key, label in LEAGUE_LABELS.items()]


def start_key(ticker: str) -> tuple[int, int, int, str]:
    match = _START_RE.match(ticker.upper())
    if not match:
        return (9999, 99, 99, ticker.lower())
    year = 2000 + int(match.group(1))
    month = _MONTHS.get(match.group(2))
    if month is None:
        return (9999, 99, 99, ticker.lower())
    return (year, month, int(match.group(3)), ticker.lower())


def start_iso(ticker: str) -> str:
    year, month, day, _ = start_key(ticker)
    if year >= 9999:
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def _read_mem(
    league: str, *, allow_stale: bool, ttl: int = CACHE_TTL_S
) -> list[dict[str, str]] | None:
    with _lock:
        hit = _mem.get(league)
    if not hit:
        return None
    ts, games = hit
    if not allow_stale and time.time() - ts > ttl:
        return None
    return games


def _read_disk(
    league: str, *, allow_stale: bool, ttl: int = CACHE_TTL_S
) -> list[dict[str, str]] | None:
    path = _disk_path(league)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    ts = float(data.get("ts") or 0)
    games = data.get("games")
    if not isinstance(games, list):
        return None
    if not allow_stale and time.time() - ts > ttl:
        return None
    return games


def _write_cache(league: str, games: list[dict[str, str]], **extra: object) -> None:
    now = time.time()
    with _lock:
        _mem[league] = (now, games)
    path = _disk_path(league)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, object] = {"ts": now, "games": games}
    payload.update(extra)
    path.write_text(json.dumps(payload))


def reset_mention_event_cache() -> None:
    root = cache_dir()
    with _lock:
        key_name = mentions_key()
        drop = [key for key in _mem if key == key_name or key.startswith("mev-")]
        for key in drop:
            _mem.pop(key, None)
    if not root.is_dir():
        return
    for path in root.glob("catalog-*.json"):
        name = path.name
        if name == f"catalog-{mentions_key()}.json" or name.startswith("catalog-mev-"):
            try:
                path.unlink()
            except OSError:
                pass


def _fetch_league(league: str) -> list[dict[str, str]]:
    series_list = LEAGUES[league]
    games: list[dict[str, str]] = []
    seen: set[str] = set()
    for series in series_list:
        cursor = ""
        for _ in range(20):
            params = {
                "limit": "200",
                "series_ticker": series,
                "status": "open",
            }
            if cursor:
                params["cursor"] = cursor
            data = _get_json("/events", params)
            for ev in data.get("events") or []:
                if not isinstance(ev, dict):
                    continue
                ticker = str(ev.get("event_ticker") or "")
                if not ticker or ticker in seen:
                    continue
                title = str(ev.get("title") or "")
                subtitle = str(ev.get("sub_title") or "")
                seen.add(ticker)
                parsed = parse_kalshi_game(ticker) or {}
                games.append(
                    {
                        "id": ticker.lower(),
                        "title": title or ticker,
                        "subtitle": subtitle,
                        "series": str(ev.get("series_ticker") or series),
                        "start": start_iso(ticker),
                        "kalshi": parsed.get("kalshi", ticker.lower()),
                        "polymarket": parsed.get("polymarket", ""),
                        "slugs": parsed.get("slugs", ticker.lower()),
                        "backends": "kalshi,polymarket" if parsed.get("polymarket") else "kalshi",
                    }
                )
            cursor = str(data.get("cursor") or "")
            if not cursor:
                break
        if games:
            break
    games.sort(key=lambda game: start_key(game["id"]))
    return games[:80]


def list_games(league: str, query: str = "") -> list[dict[str, str]]:
    key = league.strip().lower()
    if key not in LEAGUES:
        raise SportsError("unknown league")
    needle = query.strip().lower()
    if needle and (len(needle) > 32 or not all(ch.isalnum() or ch in " -" for ch in needle)):
        raise SportsError("invalid filter")
    games = _read_mem(key, allow_stale=False) or _read_disk(key, allow_stale=False)
    if games is None:
        try:
            games = _fetch_league(key)
            _write_cache(key, games)
        except SportsError:
            games = _read_mem(key, allow_stale=True) or _read_disk(key, allow_stale=True)
            if games is None:
                raise
    if needle:
        games = [
            game
            for game in games
            if needle in f"{game.get('id', '')} {game.get('title', '')} {game.get('subtitle', '')} {game.get('polymarket', '')}".lower()
        ]
    return games


def _mention_hay(item: dict[str, str]) -> str:
    return f"{item.get('id', '')} {item.get('title', '')} {item.get('subtitle', '')} {item.get('series', '')}".lower()


def _event_in_window(ticker: str) -> bool:
    year, month, day, _ = start_key(ticker)
    if year >= 9999:
        return False
    try:
        when = date(year, month, day)
    except ValueError:
        return False
    today = date.today()
    latest = today + timedelta(days=MENTION_WINDOW_DAYS)
    # Active catalog: today through +7 days, then later open events if the week is thin.
    return when >= today


def _mention_event(
    ticker: str, title: str, subtitle: str, series: str
) -> dict[str, str]:
    return {
        "id": ticker.lower(),
        "title": title or ticker,
        "subtitle": subtitle,
        "series": series,
        "start": start_iso(ticker),
        "kalshi": ticker.lower(),
        "polymarket": "",
        "slugs": ticker.lower(),
        "backends": "kalshi",
    }


def _mention_series() -> list[dict[str, str]]:
    from command_deck.mode import kalshi_env_default

    key = f"mention-series-{kalshi_env_default() or 'prod'}"
    cached = _read_mem(
        key, allow_stale=False, ttl=MENTION_SERIES_TTL_S
    ) or _read_disk(key, allow_stale=False, ttl=MENTION_SERIES_TTL_S)
    if cached is not None:
        return cached
    data = _get_json(
        "/series", {"category": "Mentions"}, host=mention_events_host()
    )
    out: list[dict[str, str]] = []
    for row in data.get("series") or []:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("ticker") or "")
        if not ticker:
            continue
        out.append(
            {
                "id": ticker.lower(),
                "title": str(row.get("title") or ticker),
                "subtitle": "",
                "series": ticker,
                "start": "",
                "kalshi": ticker.lower(),
                "polymarket": "",
                "slugs": ticker.lower(),
                "backends": "kalshi",
            }
        )
    _write_cache(key, out)
    return out


def _events_for_series(series: str) -> tuple[list[dict[str, str]], bool]:
    from command_deck.mode import kalshi_env_default

    key = f"mev-{kalshi_env_default() or 'prod'}-{series.lower()}"
    cached = _read_mem(key, allow_stale=False, ttl=MENTION_EVENT_TTL_S) or _read_disk(
        key, allow_stale=False, ttl=MENTION_EVENT_TTL_S
    )
    if cached is not None:
        return cached, True
    data = _get_json(
        "/events",
        {"series_ticker": series, "status": "open", "limit": "20"},
        host=mention_events_host(),
    )
    games: list[dict[str, str]] = []
    for ev in data.get("events") or []:
        if not isinstance(ev, dict):
            continue
        ticker = str(ev.get("event_ticker") or "")
        if not ticker or not _event_in_window(ticker):
            continue
        games.append(
            _mention_event(
                ticker,
                str(ev.get("title") or ticker),
                str(ev.get("sub_title") or ""),
                str(ev.get("series_ticker") or series),
            )
        )
    _write_cache(key, games)
    return games, False


def _series_limit(default: int) -> int:
    raw = os.environ.get("COMMAND_DECK_MENTION_SERIES")
    try:
        limit = int(raw) if raw else default
    except ValueError:
        limit = default
    return max(1, min(500, limit))


def _mention_sort_key(game: dict[str, str]) -> tuple[int, int, int, int, str]:
    year, month, day, rest = start_key(game["id"])
    try:
        when = date(year, month, day) if year < 9999 else date.max
    except ValueError:
        when = date.max
    week = 0 if when <= date.today() + timedelta(days=MENTION_WINDOW_DAYS) else 1
    return (week, year, month, day, rest)


def _fetch_mentions(
    series_rows: list[dict[str, str]],
    *,
    cap: int | None = None,
    progress=None,
) -> tuple[list[dict[str, str]], bool, int]:
    games: list[dict[str, str]] = []
    seen: set[str] = set()
    aborted = False
    scanned = 0
    limit = cap if cap is not None else _series_limit(len(series_rows) or 1)
    total = min(len(series_rows), limit)
    for row in series_rows[:limit]:
        series = str(row.get("series") or row.get("id") or "")
        if not series:
            continue
        scanned += 1
        try:
            batch, from_cache = _events_for_series(series.upper())
        except SportsError:
            aborted = True
            if progress:
                progress(f"[{scanned}/{total}] {series} rate-limited, stopping")
            break
        for game in batch:
            if game["id"] in seen:
                continue
            seen.add(game["id"])
            games.append(game)
        if progress:
            src = "cache" if from_cache else "api"
            progress(
                f"[{scanned}/{total}] {series} {src} keep={len(batch)} total={len(games)}"
            )
        if len(games) >= MENTION_EVENT_CAP:
            games.sort(key=_mention_sort_key)
            return games[:MENTION_EVENT_CAP], aborted, scanned
    games.sort(key=_mention_sort_key)
    return games[:MENTION_EVENT_CAP], aborted, scanned


def pinned_mention(event_id: str) -> dict[str, str]:
    from command_deck.sports import validate_game_id

    name = validate_game_id(event_id)
    cached = _read_mem(
        mentions_key(), allow_stale=True, ttl=MENTION_EVENT_TTL_S
    ) or _read_disk(mentions_key(), allow_stale=True, ttl=MENTION_EVENT_TTL_S)
    for game in cached or []:
        if str(game.get("id") or "").lower() == name:
            return dict(game)
    series = name.split("-", 1)[0]
    return _mention_event(name, name, "pinned", series)


def list_mentions(
    query: str = "",
    *,
    progress=None,
    refresh: bool = False,
) -> dict[str, object]:
    from command_deck.mode import event_default

    needle = query.strip().lower()
    if needle and (len(needle) > 32 or not all(ch.isalnum() or ch in " -" for ch in needle)):
        raise SportsError("invalid filter")
    pinned = event_default()
    if pinned:
        game = pinned_mention(pinned)
        return {
            "games": [game],
            "scanned": 0,
            "series": 1,
            "aborted": False,
            "cached": True,
            "pinned": pinned,
            "today": date.today().isoformat(),
        }
    if refresh:
        reset_mention_event_cache()
    series_rows = _mention_series()
    cached = True
    games = _read_mem(
        mentions_key(), allow_stale=False, ttl=MENTION_EVENT_TTL_S
    ) or _read_disk(mentions_key(), allow_stale=False, ttl=MENTION_EVENT_TTL_S)
    scanned = 0
    aborted = False
    if games is None:
        cached = False
        try:
            games, aborted, scanned = _fetch_mentions(series_rows, progress=progress)
            if games or not aborted:
                _write_cache(
                    mentions_key(),
                    games,
                    complete=not aborted,
                    scanned=scanned,
                    series=len(series_rows),
                )
        except SportsError:
            games = _read_mem(
                mentions_key(), allow_stale=True, ttl=MENTION_EVENT_TTL_S
            ) or _read_disk(mentions_key(), allow_stale=True, ttl=MENTION_EVENT_TTL_S)
            aborted = True
            if games is None:
                raise
    if needle:
        games = [game for game in games if needle in _mention_hay(game)]
        games.sort(key=_mention_sort_key)
    return {
        "games": games,
        "scanned": scanned,
        "series": len(series_rows),
        "aborted": aborted,
        "cached": cached,
        "today": date.today().isoformat(),
    }


def dump_mentions(query: str = "", *, refresh: bool = False, file=None) -> int:
    import sys

    out = file or sys.stdout

    def progress(line: str) -> None:
        print(line, file=out, flush=True)

    progress(
        f"today={date.today().isoformat()} ttl={MENTION_EVENT_TTL_S}s refresh={refresh}"
    )
    result = list_mentions(query, progress=progress, refresh=refresh)
    games = list(result.get("games") or [])
    progress(
        f"kept={len(games)} scanned={result.get('scanned')} series={result.get('series')} "
        f"aborted={result.get('aborted')} cached={result.get('cached')}"
    )
    for game in games:
        progress(
            f"{(game.get('start') or 'undated'):10s}  {game.get('id', '')}  {game.get('title', '')}"
        )
    return 0 if games else 1

from __future__ import annotations

import re

_MONTHS = {
    name: index
    for index, name in enumerate(
        ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"),
        start=1,
    )
}
_DATE_TEAMS_RE = re.compile(r"^(\d{2})([A-Z]{3})(\d{2})([A-Z]+)$")
_SERIES_RE = re.compile(r"^(KX(?:NHL|NBA|NFL|NCAAF|NCAAB))")

TEAM_ABBREVS = frozenset(
    {
        "ANA", "ARI", "ATL", "BAL", "BOS", "BUF", "CAR", "CBJ", "CGY", "CHI",
        "CIN", "CLE", "COL", "DAL", "DEN", "DET", "EDM", "FLA", "GB", "HOU",
        "IND", "KC", "LA", "LAC", "LAK", "LV", "MEM", "MIA", "MIL", "MIN",
        "MTL", "NE", "NJ", "NJD", "NO", "NSH", "NYG", "NYI", "NYJ", "NYR",
        "OKC", "ORL", "OTT", "PHI", "PHX", "PIT", "SEA", "SF", "SJ", "SJS",
        "STL", "TB", "TBL", "TEN", "TOR", "UTA", "VAN", "VGK", "WAS", "WPG",
        "WSH", "BKN", "BRK", "CHA", "GS", "GSW", "LAL", "NOP", "NYK", "POR",
        "SA", "SAC", "SAS",
    }
)
POLY_TEAM = {
    "LAK": "la",
    "NJD": "nj",
    "SJS": "sj",
    "TBL": "tb",
    "GSW": "gs",
    "NYK": "ny",
    "NOP": "no",
    "SAS": "sa",
    "BRK": "bkn",
}
LEAGUE_FROM_SERIES = {
    "KXNHL": "nhl",
    "KXNBA": "nba",
    "KXNFL": "nfl",
    "KXNCAAF": "ncaaf",
    "KXNCAAB": "ncaab",
}


def _poly_team(code: str) -> str:
    return POLY_TEAM.get(code.upper(), code.lower())


def split_teams(blob: str) -> tuple[str, str] | None:
    text = str(blob or "").upper()
    found: list[tuple[str, str]] = []
    for a_len in (4, 3, 2):
        b_len = len(text) - a_len
        if b_len not in (2, 3, 4):
            continue
        away, home = text[:a_len], text[a_len:]
        if away in TEAM_ABBREVS and home in TEAM_ABBREVS:
            found.append((away, home))
    if not found:
        return None
    found.sort(key=lambda pair: -(len(pair[0]) + len(pair[1])))
    return found[0]


def parse_kalshi_game(ticker: str) -> dict[str, str] | None:
    raw = str(ticker or "").strip().upper()
    if "-" not in raw:
        return None
    series, rest = raw.split("-", 1)
    match = _SERIES_RE.match(series)
    dated = _DATE_TEAMS_RE.match(rest)
    if not match or not dated:
        return None
    league = LEAGUE_FROM_SERIES.get(match.group(1))
    month = _MONTHS.get(dated.group(2))
    teams = split_teams(dated.group(4))
    if not league or month is None or teams is None:
        return None
    year = 2000 + int(dated.group(1))
    day = int(dated.group(3))
    away, home = teams
    iso = f"{year:04d}-{month:02d}-{day:02d}"
    poly = f"{league}-{_poly_team(away)}-{_poly_team(home)}-{iso}"
    return {
        "kalshi": raw.lower(),
        "polymarket": poly,
        "league": league,
        "away": away.lower(),
        "home": home.lower(),
        "start": iso,
        "slugs": f"{raw.lower()},{poly}",
    }


def polymarket_slug(ticker: str) -> str:
    parsed = parse_kalshi_game(ticker)
    return parsed["polymarket"] if parsed else ""

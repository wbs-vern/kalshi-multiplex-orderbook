"""Map GameState / play tokens onto discovered Kalshi rows. No orders."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Sequence

_GAME_DATE_RE = re.compile(r"^(\d{2}[A-Z]{3}\d{2})([A-Z]+)$")
_MONTHS = (
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
)
_MONTH_NUM = {name: idx + 1 for idx, name in enumerate(_MONTHS)}
NFL_TEAM_ABBREVS = frozenset(
    {
        "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN",
        "DET", "GB", "HOU", "IND", "JAC", "JAX", "KC", "LA", "LAC", "LAR", "LV",
        "MIA", "MIN", "NE", "NO", "NYG", "NYJ", "PHI", "PIT", "SEA", "SF", "TB",
        "TEN", "WAS", "WSH",
    }
)
# Kalshi NCAAF suffixes are 2–4 letters (MISS/FLA, ALA/UGA, …).
NCAA_TEAM_ABBREVS = frozenset(
    {
        "ALA", "APP", "ARK", "ARMY", "AUB", "BAY", "BC", "BSU", "BYU", "CAL",
        "CCU", "CHAR", "CIN", "CLEM", "COLO", "CONN", "DUKE", "ECU", "FAU",
        "FIU", "FLA", "FRES", "FSU", "GASO", "GAST", "GT", "HOU", "ILL", "IND",
        "IOWA", "ISU", "JMU", "KSU", "LIB", "LOU", "LSU", "LT", "MD", "MEM",
        "MIA", "MICH", "MINN", "MISS", "MIZZ", "MRSH", "MSU", "MTSU", "NAVY",
        "NCST", "ND", "NEB", "NMSU", "NW", "ODU", "OKLA", "OKST", "ORE", "ORST",
        "OSU", "OU", "PITT", "PSU", "PUR", "RICE", "RUT", "SC", "SDSU", "SMU",
        "STAN", "SYR", "TAM", "TCU", "TEMP", "TENN", "TEX", "TLSA", "TROY",
        "TXAM",
        "TTU", "TULN", "UAB", "UCF", "UCLA", "UGA", "UK", "UNC", "UNLV", "UNT",
        "USA", "USC", "USF", "USM", "UTAH", "UTEP", "VT", "WAKE", "WASH",
        "WISC", "WKU", "WSU", "WYO",
    }
)
# Kalshi NHL suffixes are 2–3 letters (FLA/SJ, TOR/BOS, …).
NHL_TEAM_ABBREVS = frozenset(
    {
        "ANA", "ARI", "BOS", "BUF", "CAR", "CBJ", "CGY", "CHI", "COL",
        "DAL", "DET", "EDM", "FLA", "LA", "LAK", "MIN", "MTL", "NJ",
        "NJD", "NSH", "NYI", "NYR", "OTT", "PHI", "PIT", "SEA", "SJ",
        "SJS", "STL", "TB", "TBL", "TOR", "UTA", "VAN", "VGK", "WPG",
        "WSH",
    }
)
TEAM_ABBREVS = NFL_TEAM_ABBREVS | NCAA_TEAM_ABBREVS | NHL_TEAM_ABBREVS
POLY_LEAGUE_HEAD = frozenset({"NHL", "NFL", "NBA", "MLB", "NCAAF", "NCAAB", "CFB"})
POLY_NCAA_ABBREV = {
    "missr": "MIZZ",
    "tamu": "TXAM",
}
Q_TOTAL_SERIES = {
    1: "KXNFL1QTOTAL",
    2: "KXNFL2QTOTAL",
    3: "KXNFL3QTOTAL",
    4: "KXNFL4QTOTAL",
}
NCAAF_Q_TOTAL_SERIES = {
    1: "KXNCAAF1QTOTAL",
    2: "KXNCAAF2QTOTAL",
    3: "KXNCAAF3QTOTAL",
    4: "KXNCAAF4QTOTAL",
}
NCAAF_H_TOTAL_SERIES = {
    1: "KXNCAAF1HTOTAL",
    2: "KXNCAAF2HTOTAL",
}
NCAAF_H_TEAM_TOTAL_SERIES = {
    1: "KXNCAAF1HTEAMTOTAL",
    2: "KXNCAAF2HTEAMTOTAL",
}
NCAAF_OT_SERIES = "KXNCAAFOT"
NCAAF_GAME_WINNER_SERIES = "KXNCAAFGAME"
NCAAF_GAME_SPREAD_SERIES = "KXNCAAFSPREAD"
NCAAF_GAME_TOTAL_SERIES = "KXNCAAFTOTAL"
NCAAF_TEAM_TOTAL_SERIES = "KXNCAAFTEAMTOTAL"
NFL_GAME_WINNER_SERIES = "KXNFLGAME"
NFL_GAME_SPREAD_SERIES = "KXNFLSPREAD"
NFL_H_TOTAL_SERIES = {
    1: "KXNFL1HTOTAL",
    2: "KXNFL2HTOTAL",
}
NFL_H_TEAM_TOTAL_SERIES = {
    1: "KXNFL1HTEAMTOTAL",
    2: "KXNFL2HTEAMTOTAL",
}
NFL_GAME_TOTAL_SERIES = "KXNFLTOTAL"
NFL_TEAM_TOTAL_SERIES = "KXNFLTEAMTOTAL"
NHL_GAME_WINNER_SERIES = "KXNHLGAME"
NHL_GAME_SPREAD_SERIES = "KXNHLSPREAD"
NHL_GAME_TOTAL_SERIES = "KXNHLTOTAL"
NHL_TEAM_TOTAL_SERIES = "KXNHLTEAMTOTAL"
NHL_OT_SERIES = "KXNHLOT"
NHL_F10G_SERIES = "KXNHLF10G"
NHL_P_WINNER_SERIES = {1: "KXNHL1P", 2: "KXNHL2P", 3: "KXNHL3P"}
NHL_P_SPREAD_SERIES = {
    1: "KXNHL1PSPREAD",
    2: "KXNHL2PSPREAD",
    3: "KXNHL3PSPREAD",
}
NHL_P_TOTAL_SERIES = {
    1: "KXNHL1PTOTAL",
    2: "KXNHL2PTOTAL",
    3: "KXNHL3PTOTAL",
}
NCAAF_Q_WINNER_SERIES = {
    1: "KXNCAAF1Q",
    2: "KXNCAAF2Q",
    3: "KXNCAAF3Q",
    4: "KXNCAAF4Q",
}
NCAAF_Q_SPREAD_SERIES = {
    1: "KXNCAAF1QSPREAD",
    2: "KXNCAAF2QSPREAD",
    3: "KXNCAAF3QSPREAD",
    4: "KXNCAAF4QSPREAD",
}
NFL_Q_WINNER_SERIES = {
    1: "KXNFL1Q",
    2: "KXNFL2Q",
    3: "KXNFL3Q",
    4: "KXNFL4Q",
}
NFL_Q_SPREAD_SERIES = {
    1: "KXNFL1QSPREAD",
    2: "KXNFL2QSPREAD",
    3: "KXNFL3QSPREAD",
    4: "KXNFL4QSPREAD",
}
NCAAF_H_WINNER_SERIES = {
    1: "KXNCAAF1H",
    2: "KXNCAAF2H",
}
NCAAF_H_SPREAD_SERIES = {
    1: "KXNCAAF1HSPREAD",
    2: "KXNCAAF2HSPREAD",
}
NFL_H_WINNER_SERIES = {
    1: "KXNFL1H",
    2: "KXNFL2H",
}
NFL_H_SPREAD_SERIES = {
    1: "KXNFL1HSPREAD",
    2: "KXNFL2HSPREAD",
}
SKIP_TITLE = ("D/ST", "No Touchdown")


def ticker_parts(ticker: str) -> tuple[str, str, str]:
    parts = [p for p in str(ticker or "").upper().split("-") if p]
    if len(parts) < 2:
        return str(ticker or "").upper(), "", ""
    return parts[0], parts[1], "-".join(parts[2:])


def _canon_poly_team(token: str) -> str:
    raw = str(token or "").strip()
    if not raw:
        return raw.upper()
    mapped = POLY_NCAA_ABBREV.get(raw.lower())
    if mapped:
        return mapped
    up = raw.upper()
    if up in TEAM_ABBREVS:
        return up
    hits = [code for code in NCAA_TEAM_ABBREVS if code.endswith(up) and len(code) <= len(up) + 1]
    if len(hits) == 1:
        return hits[0]
    return up


def teams_from_poly_slug(slug: str) -> tuple[str, str] | None:
    parts = [p for p in re.split(r"[^a-z0-9]+", str(slug or "").lower()) if p]
    if not parts or parts[0].upper() not in POLY_LEAGUE_HEAD:
        return None
    body = parts[1:]
    if (
        len(body) >= 5
        and re.fullmatch(r"\d{4}", body[-3])
        and re.fullmatch(r"\d{2}", body[-2])
        and re.fullmatch(r"\d{2}", body[-1])
    ):
        body = body[:-3]
    if len(body) != 2:
        return None
    return _canon_poly_team(body[0]), _canon_poly_team(body[1])


def teams_from_game_code(game_code: str) -> tuple[str, str]:
    poly = teams_from_poly_slug(game_code)
    if poly is not None:
        return poly
    text = str(game_code or "").upper().strip()
    tokens = [t for t in re.split(r"[^A-Z0-9]+", text) if t]
    codes = [t for t in tokens if t in TEAM_ABBREVS]
    if len(codes) >= 2:
        return codes[0], codes[1]
    matched = _GAME_DATE_RE.match(text)
    blob = matched.group(2) if matched else text
    found: list[tuple[str, str]] = []
    for a_len in (4, 3, 2):
        b_len = len(blob) - a_len
        if b_len not in (2, 3, 4):
            continue
        a, b = blob[:a_len], blob[a_len:]
        if a in TEAM_ABBREVS and b in TEAM_ABBREVS:
            found.append((a, b))
    if found:
        found.sort(key=lambda pair: -(len(pair[0]) + len(pair[1])))
        return found[0]
    return "AWAY", "HOME"


def ncaaf_matchup_parts(game_code: str) -> tuple[str, str] | None:
    """Split 26OCT16FLATEX into date 26OCT16 and teams FLATEX."""
    matched = _GAME_DATE_RE.match(str(game_code or "").upper().strip())
    if not matched:
        return None
    return matched.group(1), matched.group(2)


def ncaaf_sibling_codes(game_code: str, *, days: int = 1) -> list[str]:
    """Seed first, then ±1 calendar day — kickoff UTC can roll the ticker date."""
    seed = str(game_code or "").upper().strip()
    parts = ncaaf_matchup_parts(seed)
    if not parts:
        return [seed] if seed else []
    date_s, teams = parts
    month = _MONTH_NUM.get(date_s[2:5])
    if month is None:
        return [seed]
    try:
        dt = date(2000 + int(date_s[:2]), month, int(date_s[5:7]))
    except ValueError:
        return [seed]
    out: list[str] = []
    seen: set[str] = set()
    for delta in (0, 1, -1):
        if abs(delta) > max(0, int(days)):
            continue
        d = dt + timedelta(days=delta)
        code = f"{d.year % 100:02d}{_MONTHS[d.month - 1]}{d.day:02d}{teams}"
        if code not in seen:
            seen.add(code)
            out.append(code)
    return out


def is_college_rows(rows: Sequence[Any]) -> bool:
    return any(str(row_series(row)).startswith("KXNCAAF") for row in rows)


def is_nhl_rows(rows: Sequence[Any]) -> bool:
    return any(str(row_series(row)).startswith("KXNHL") for row in rows)


def sport_from_seed(seed: str, rows: Sequence[Any] | None = None) -> str:
    text = str(seed or "").upper()
    if text.startswith("KXNHL"):
        return "nhl"
    if text.startswith("KXNCAAF"):
        return "ncaaf"
    if text.startswith("KXNFL"):
        return "nfl"
    if rows:
        if is_college_rows(rows):
            return "ncaaf"
        if is_nhl_rows(rows):
            return "nhl"
    return "nfl"


def nhl_from_seed(seed: str, rows: Sequence[Any] | None = None) -> bool:
    return sport_from_seed(seed, rows) == "nhl"


def is_nfl_rows(rows: Sequence[Any]) -> bool:
    return any(str(row_series(row)).startswith("KXNFL") for row in rows)


def teams_from_rows(rows: Sequence[Any], game_code: str) -> tuple[str, str]:
    away, home = teams_from_game_code(game_code)
    if away != "AWAY" and home != "HOME":
        return away, home
    skip = {"NONE", "TIE", "Y", "N"}
    codes: list[str] = []
    for row in rows:
        if row_series(row) not in {
            "KXNCAAFGAME",
            "KXNFLGAME",
            "KXNHLGAME",
            "KXNCAAFFIRSTTDTEAM",
        }:
            continue
        suffix = ticker_parts(str(getattr(row, "ticker", "") or ""))[2]
        if not suffix or suffix in skip or suffix in codes:
            continue
        codes.append(suffix)
        if len(codes) == 2:
            return codes[0], codes[1]
    return away, home


def row_series(row: Any) -> str:
    series = str(getattr(row, "series_ticker", "") or "").upper()
    if series:
        return series
    return ticker_parts(str(getattr(row, "ticker", "") or ""))[0]


def row_title(row: Any) -> str:
    return str(getattr(row, "title", "") or getattr(row, "yes_sub_title", "") or "")


def player_title_name(row: Any) -> str:
    head = row_title(row).split(":")[0].strip()
    if not head or any(s in head for s in SKIP_TITLE):
        return ""
    return head


# Ja'Marr Chase Jr. / Tee Higgins II — not last names.
_NAME_SUFFIXES = frozenset({"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"})


def _bare_name_token(tok: str) -> str:
    return str(tok or "").lower().rstrip(".")


def _name_tokens_no_suffix(name: str) -> list[str]:
    return [
        p
        for p in str(name or "").split()
        if _bare_name_token(p) not in _NAME_SUFFIXES
    ]


def player_last_name(name: str) -> str:
    parts = _name_tokens_no_suffix(name)
    if parts:
        return parts[-1]
    bits = str(name or "").split()
    return bits[-1] if bits else ""


def player_sort_name(name: str) -> str:
    """Ja'Marr Chase Jr. → Chase,Ja'Marr. Always last,first."""
    parts = _name_tokens_no_suffix(name)
    if not parts:
        return ""
    last = parts[-1]
    if len(parts) == 1:
        return last
    return f"{last},{parts[0]}"


def player_last_names(rows: Sequence[Any]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for row in rows:
        series = row_series(row)
        if series not in {"KXNFLFIRSTTD", "KXNFLTD", "KXNFLPASSTDS"}:
            continue
        name = player_title_name(row)
        if not name:
            continue
        last = player_last_name(name)
        if not last:
            continue
        key = last.lower()
        if _bare_name_token(last) in _NAME_SUFFIXES:
            continue
        if key not in seen:
            seen.add(key)
            out.append(last)
    return sorted(out, key=str.lower)


def player_sort_names(rows: Sequence[Any]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for row in rows:
        series = row_series(row)
        if series not in {"KXNFLFIRSTTD", "KXNFLTD", "KXNFLPASSTDS"}:
            continue
        label = player_sort_name(player_title_name(row))
        if not label:
            continue
        key = label.lower()
        if key not in seen:
            seen.add(key)
            out.append(label)
    return sorted(out, key=str.lower)


def football_team(row: Any) -> str | None:
    raw = getattr(row, "raw", None)
    if not isinstance(raw, dict):
        return None
    for blob in (raw, raw.get("custom"), raw.get("custom_strike")):
        if not isinstance(blob, dict):
            continue
        for key in ("football_team", "team", "nfl_team"):
            val = blob.get(key)
            if val:
                return str(val).strip().lower()
    return None


def same_team(a: Any, b: Any, game_code: str = "") -> bool:
    ta, tb = football_team(a), football_team(b)
    if ta and tb:
        return ta == tb
    if game_code:
        ca = team_abbrev_from_row(a, game_code)
        cb = team_abbrev_from_row(b, game_code)
        if ca and cb:
            return ca == cb
    return False


def row_floor(row: Any) -> float | None:
    raw = getattr(row, "raw", None)
    if isinstance(raw, dict):
        val = raw.get("floor_strike")
        if val is not None and val != "":
            try:
                return float(val)
            except (TypeError, ValueError):
                pass
    title = row_title(row)
    plus = re.search(r"(\d+)\+", title)
    if plus:
        return int(plus.group(1)) - 0.5
    return None


def floor_equals(row: Any, expected: float) -> bool:
    got = row_floor(row)
    return got is not None and abs(got - float(expected)) < 1e-9


def _name_match(row: Any, name_tokens: Sequence[str]) -> bool:
    name = [p.lower() for p in _name_tokens_no_suffix(player_title_name(row))]
    if not name or not name_tokens:
        return False
    blob = " ".join(str(t) for t in name_tokens)
    if "," in blob:
        last, _, first = blob.partition(",")
        last_q = last.strip().lower().rstrip(".")
        first_q = first.strip().lower().rstrip(".")
        if not last_q:
            return False
        last_n = name[-1]
        if not (last_n == last_q or (len(last_q) >= 2 and last_n.startswith(last_q))):
            return False
        if not first_q:
            return True
        first_n = name[0]
        return first_n == first_q or first_n.startswith(first_q)
    queries = [q for q in name_tokens if _bare_name_token(q) not in _NAME_SUFFIXES]
    if not queries:
        return False

    def ok(q: str) -> bool:
        ql = q.lower()
        return any(n == ql or (len(ql) >= 2 and n.startswith(ql)) for n in name)

    return all(ok(q) for q in queries)


def unique_player_rows(rows: Sequence[Any], name_tokens: Sequence[str]) -> tuple[list[Any], str]:
    hits = [
        row
        for row in rows
        if row_series(row) in {"KXNFLFIRSTTD", "KXNFLTD", "KXNFLPASSTDS"}
        and _name_match(row, name_tokens)
    ]
    names = sorted({player_title_name(r) for r in hits if player_title_name(r)})
    if len(names) != 1:
        return [], ""
    return hits, names[0]


def find_player_first_td(rows: Sequence[Any], name_tokens: Sequence[str]) -> Any | None:
    hits = [
        row
        for row in rows
        if row_series(row) == "KXNFLFIRSTTD" and _name_match(row, name_tokens)
        and not any(s in row_title(row) for s in SKIP_TITLE)
    ]
    return hits[0] if len(hits) == 1 else None


def find_player_td_ladder(rows: Sequence[Any], name_tokens: Sequence[str], floor: float) -> Any | None:
    hits = [
        row
        for row in rows
        if row_series(row) == "KXNFLTD"
        and _name_match(row, name_tokens)
        and floor_equals(row, floor)
    ]
    return hits[0] if len(hits) == 1 else None


def find_qb_pass_td(
    rows: Sequence[Any],
    trigger_row: Any,
    floor: float,
    game_code: str = "",
) -> Any | None:
    hits = [
        row
        for row in rows
        if row_series(row) == "KXNFLPASSTDS"
        and floor_equals(row, floor)
        and same_team(trigger_row, row, game_code)
    ]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        named = [row for row in hits if "pass" in row_title(row).lower()]
        if len(named) == 1:
            return named[0]
    return None


def resolve_game_team(token: str, away: str, home: str) -> str | None:
    """Map `m` / `mia` onto this game's abbreviations. Unique prefix only."""
    tok = str(token or "").strip().upper()
    if not tok:
        return None
    teams = [str(away or "").upper(), str(home or "").upper()]
    teams = [t for t in teams if t]
    canon = _canon_poly_team(tok)
    if canon in teams:
        return canon
    exact = [t for t in teams if t == tok]
    if len(exact) == 1:
        return exact[0]
    prefixes = [t for t in teams if t.startswith(tok)]
    if len(prefixes) == 1:
        return prefixes[0]
    return None


def tab_complete_team(text: str, teams: Sequence[str]) -> tuple[str, list[str]]:
    from .play_protocol import last_token, RESERVED

    prefix, tok = last_token(text)
    if tok.lower() in {r.lower() for r in RESERVED}:
        return text, []
    needle = tok.lower()
    labels = []
    seen: set[str] = set()
    for team in teams:
        label = str(team or "").lower()
        if not label or label in seen:
            continue
        if not needle or label.startswith(needle):
            seen.add(label)
            labels.append(label)
    if not tok:
        return text, labels
    if len(labels) == 1:
        return prefix + labels[0], labels
    return text, labels


def ncaaf_first_td_rows(rows: Sequence[Any]) -> list[Any]:
    return [row for row in rows if row_series(row) == "KXNCAAFFIRSTTDTEAM"]


def nfl_first_td_rows(rows: Sequence[Any]) -> list[Any]:
    return [row for row in rows if row_series(row) == "KXNFLFIRSTTDTEAM"]


def ncaaf_dst_td_row(rows: Sequence[Any]) -> Any | None:
    hits = [row for row in rows if row_series(row) == "KXNCAAFDSTTD"]
    return hits[0] if len(hits) == 1 else None


def find_ncaaf_team_rec_td(
    rows: Sequence[Any],
    team: str,
    floor: float,
    game_code: str,
) -> Any | None:
    want = str(team or "").upper()
    hits = [
        row
        for row in rows
        if row_series(row) == "KXNCAAFTEAMRECTD"
        and floor_equals(row, floor)
        and team_abbrev_from_row(row, game_code) == want
    ]
    return hits[0] if len(hits) == 1 else None


def game_team_codes(game_code: str, teams: Sequence[str] | None = None) -> list[str]:
    away, home = teams_from_game_code(game_code)
    extra = [str(t).upper() for t in (teams or []) if t]
    out: list[str] = []
    for code in (*extra, away, home):
        if code and code not in {"AWAY", "HOME"} and code not in out:
            out.append(code)
    return out


def overs_cleared_by(
    rows: Sequence[Any],
    series: str,
    *,
    before: float,
    after: float,
    game_code: str = "",
    team: str | None = None,
    teams: Sequence[str] | None = None,
    sent: set[str] | None = None,
) -> list[Any]:
    """YES overs with floor in (before, after]."""
    skip = {s.upper() for s in (sent or set())}
    want_team = str(team or "").upper() or None
    out: list[Any] = []
    for row in rows:
        if row_series(row) != str(series).upper():
            continue
        mid = market_id(row)
        if mid in skip:
            continue
        fl = row_floor(row)
        if fl is None or not (float(before) < fl <= float(after)):
            continue
        if want_team and team_abbrev_from_row(row, game_code, teams=teams) != want_team:
            continue
        out.append(row)
    return out


def find_team_fg(
    rows: Sequence[Any],
    team: str,
    floor: float,
    game_code: str,
) -> Any | None:
    want = str(team or "").upper()
    hits = [
        row
        for row in rows
        if row_series(row) == "KXNFLFG"
        and floor_equals(row, floor)
        and team_abbrev_from_row(row, game_code) == want
    ]
    return hits[0] if len(hits) == 1 else None


def find_q_total(rows: Sequence[Any], quarter: int, floor: float = 6.5) -> Any | None:
    series = Q_TOTAL_SERIES.get(int(quarter))
    if not series:
        return None
    hits = [row for row in rows if row_series(row) == series and floor_equals(row, floor)]
    return hits[0] if len(hits) == 1 else None


def q_totals(rows: Sequence[Any], quarter: int) -> list[Any]:
    series = Q_TOTAL_SERIES.get(int(quarter))
    if not series:
        return []
    return [row for row in rows if row_series(row) == series]


def market_id(row: Any) -> str:
    return str(getattr(row, "ticker", "") or "").upper()


def poly_slug_team_total_period(ticker: str) -> tuple[bool, int | None]:
    """True if slug names a team-total book. tt1h/tt2h vs full-game tt."""
    text = str(ticker or "").lower()
    if "-tt1h-" in text:
        return True, 1
    if "-tt2h-" in text:
        return True, 2
    if re.search(r"(?:^|-)tt-[a-z0-9]", text) and "-tt1h-" not in text and "-tt2h-" not in text:
        return True, None
    return False, None


def poly_spread_sides(row: Any) -> tuple[str | None, str | None]:
    """(long_team, short_team) from marketSides; empty if not a two-sided Poly book."""
    raw = getattr(row, "raw", None)
    if not isinstance(raw, dict):
        return None, None
    long_abbr = short_abbr = None
    for side in raw.get("marketSides") or []:
        if not isinstance(side, dict):
            continue
        team = side.get("team") if isinstance(side.get("team"), dict) else {}
        abbr = str(team.get("displayAbbreviation") or team.get("abbreviation") or "").upper()
        if not abbr:
            continue
        canon = _canon_poly_team(abbr)
        if side.get("long") is True:
            long_abbr = canon
        elif side.get("long") is False:
            short_abbr = canon
    return long_abbr, short_abbr


_TITLE_SHORT_SPREAD = re.compile(r"^([A-Za-z]{2,4})\s+([+-]\d+(?:\.\d+)?)")
_WINS_BY_OVER = re.compile(
    r"^(.+?)\s+wins by over\s+(\d+(?:\.\d+)?)", re.I
)
_WINNER_SLUG_TEAM = re.compile(
    r"-winner-(?:[1-4]q|[12]h)-([a-z0-9]+)$", re.I
)
_TT_SLUG_TEAM = re.compile(r"-tt(?:1h|2h)?-([a-z0-9]+)-", re.I)


def poly_title_spread_team(
    row: Any,
    away: str | None = None,
    home: str | None = None,
) -> tuple[str | None, float | None]:
    """Designated team and 'wins by over' threshold from Poly title/titleShort."""
    raw = getattr(row, "raw", None)
    if not isinstance(raw, dict):
        raw = {}
    ticker = str(getattr(row, "ticker", "") or raw.get("slug") or "").lower()
    poly = bool(
        raw.get("sportsMarketType")
        or raw.get("titleShort")
        or ticker.startswith(("asc-", "tsc-", "atc-", "aec-", "astatc-"))
    )
    if not poly:
        return None, None
    ts = str(raw.get("titleShort") or "").strip()
    hit = _TITLE_SHORT_SPREAD.match(ts)
    if hit:
        return _canon_poly_team(hit.group(1)), abs(float(hit.group(2)))
    title = str(raw.get("title") or getattr(row, "title", "") or "").strip()
    hit = _WINS_BY_OVER.match(title)
    if hit:
        blob = hit.group(1).upper()
        mag = abs(float(hit.group(2)))
        for code in (away, home):
            if not code:
                continue
            up = str(code).upper()
            if up in blob.split() or blob.startswith(up + " ") or blob == up:
                return up, mag
        if "BILL" in blob and (away or home) in {"BUF", "BILLS"}:
            return "BUF", mag
        if "RAM" in blob:
            return "LAR", mag
        mapped = _canon_poly_team(hit.group(1).split()[-1] if hit.group(1) else "")
        if mapped:
            return mapped, mag
        return None, mag
    return None, None


def poly_winner_token(row: Any) -> str | None:
    slug = str(getattr(row, "ticker", "") or "").lower()
    hit = _WINNER_SLUG_TEAM.search(slug)
    if not hit:
        return None
    tok = hit.group(1).upper()
    if tok in {"DRAW", "TIE"}:
        return "TIE"
    return _canon_poly_team(tok)


def is_period_tie_row(row: Any, team: str | None = None) -> bool:
    tok = poly_winner_token(row)
    if tok == "TIE":
        return True
    t = str(team or "").upper()
    if t in {"TIE", "DRAW"}:
        return True
    slug = str(getattr(row, "ticker", "") or "").lower()
    if slug.endswith("-draw") or slug.endswith("-tie"):
        return True
    title = str(getattr(row, "title", "") or "").lower()
    return title.startswith("tie")


def team_abbrev_from_row(
    row: Any,
    game_code: str,
    teams: Sequence[str] | None = None,
) -> str | None:
    ticker = str(getattr(row, "ticker", "") or "")
    slug = ticker.lower()
    win = poly_winner_token(row)
    if win:
        return win
    tt = _TT_SLUG_TEAM.search(slug)
    if tt:
        return _canon_poly_team(tt.group(1))
    title_team, _mag = poly_title_spread_team(row)
    if title_team:
        return title_team
    raw = getattr(row, "raw", None)
    first_abbr = None
    if isinstance(raw, dict):
        for side in raw.get("marketSides") or []:
            if not isinstance(side, dict):
                continue
            team = side.get("team")
            if not isinstance(team, dict):
                continue
            abbr = str(team.get("displayAbbreviation") or team.get("abbreviation") or "").upper()
            if abbr:
                first_abbr = abbr
                break
    series = str(getattr(row, "series_ticker", "") or "").upper()
    spreadish = "SPREAD" in series or "-pos-" in slug or "-neg-" in slug
    if first_abbr and not spreadish:
        return _canon_poly_team(first_abbr)
    suffix = ticker_parts(ticker)[2]
    codes = game_team_codes(game_code, teams)
    hits = [code for code in codes if suffix.startswith(code)]
    if hits:
        return max(hits, key=len)
    stripped = re.sub(r"\d+$", "", suffix)
    if stripped and (stripped in TEAM_ABBREVS or stripped in codes):
        return _canon_poly_team(stripped)
    return None

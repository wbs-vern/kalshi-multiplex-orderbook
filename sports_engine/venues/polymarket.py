"""Polymarket US venue. Discovery + mapping; --live POSTs /v1/orders."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..intents import (
    KIND_FIRST_10,
    KIND_GAME_SPREAD,
    KIND_GAME_TOTAL,
    KIND_GAME_WINNER,
    KIND_HALF_SPREAD,
    KIND_HALF_TOTAL,
    KIND_HALF_WINNER,
    KIND_OVERTIME,
    KIND_PERIOD_SPREAD,
    KIND_PERIOD_TOTAL,
    KIND_PERIOD_WINNER,
    KIND_QUARTER_SPREAD,
    KIND_QUARTER_TOTAL,
    KIND_QUARTER_WINNER,
    KIND_TEAM_TOTAL,
    BetIntent,
)
from ..catalog import (
    NCAAF_GAME_SPREAD_SERIES,
    NCAAF_GAME_TOTAL_SERIES,
    NCAAF_GAME_WINNER_SERIES,
    NCAAF_H_SPREAD_SERIES,
    NCAAF_H_TEAM_TOTAL_SERIES,
    NCAAF_H_TOTAL_SERIES,
    NCAAF_H_WINNER_SERIES,
    NCAAF_OT_SERIES,
    NCAAF_Q_SPREAD_SERIES,
    NCAAF_Q_TOTAL_SERIES,
    NCAAF_Q_WINNER_SERIES,
    NCAAF_TEAM_TOTAL_SERIES,
    NFL_GAME_SPREAD_SERIES,
    NFL_GAME_TOTAL_SERIES,
    NFL_GAME_WINNER_SERIES,
    NFL_H_SPREAD_SERIES,
    NFL_H_TEAM_TOTAL_SERIES,
    NFL_H_TOTAL_SERIES,
    poly_slug_team_total_period,
    NFL_H_WINNER_SERIES,
    NFL_Q_SPREAD_SERIES,
    NFL_Q_WINNER_SERIES,
    NFL_TEAM_TOTAL_SERIES,
    NHL_GAME_SPREAD_SERIES,
    NHL_GAME_TOTAL_SERIES,
    NHL_GAME_WINNER_SERIES,
    NHL_OT_SERIES,
    NHL_P_SPREAD_SERIES,
    NHL_P_TOTAL_SERIES,
    NHL_P_WINNER_SERIES,
    NHL_TEAM_TOTAL_SERIES,
    Q_TOTAL_SERIES,
)
from ..models import BetSide
from .base import ResolvedMarket, VenueResult

POLYMARKET_HOST = "https://gateway.polymarket.us"
POLY_LEAGUES = {"nhl", "nfl", "nba", "mlb", "ncaaf", "ncaab", "cfb"}
SEED_FOR_LEAGUE = {
    "nhl": "KXNHLGAME",
    "nfl": "KXNFLGAME",
    "ncaaf": "KXNCAAFGAME",
    "cfb": "KXNCAAFGAME",
}
HOCKEY_TYPE_MAP = {
    "hockey_team_first_period_total": (KIND_PERIOD_TOTAL, 1),
    "hockey_team_second_period_total": (KIND_PERIOD_TOTAL, 2),
    "hockey_team_third_period_total": (KIND_PERIOD_TOTAL, 3),
    "hockey_team_first_period_winner": (KIND_PERIOD_WINNER, 1),
    "hockey_team_second_period_winner": (KIND_PERIOD_WINNER, 2),
    "hockey_team_third_period_winner": (KIND_PERIOD_WINNER, 3),
    "hockey_team_first_period_spread": (KIND_PERIOD_SPREAD, 1),
    "hockey_team_second_period_spread": (KIND_PERIOD_SPREAD, 2),
    "hockey_team_third_period_spread": (KIND_PERIOD_SPREAD, 3),
    "hockey_team_full_game_winner": (KIND_GAME_WINNER, None),
    "hockey_team_regulation_winner": (KIND_GAME_WINNER, None),
    "hockey_team_full_game_spread": (KIND_GAME_SPREAD, None),
    "hockey_team_full_game_total": (KIND_GAME_TOTAL, None),
    "hockey_team_total_goals": (KIND_TEAM_TOTAL, None),
    "hockey_game_overtime": (KIND_OVERTIME, None),
}
FOOTBALL_TYPE_MAP = {
    "football_team_first_quarter_winner": (KIND_QUARTER_WINNER, 1),
    "football_team_second_quarter_winner": (KIND_QUARTER_WINNER, 2),
    "football_team_third_quarter_winner": (KIND_QUARTER_WINNER, 3),
    "football_team_fourth_quarter_winner": (KIND_QUARTER_WINNER, 4),
    "football_team_first_quarter_spread": (KIND_QUARTER_SPREAD, 1),
    "football_team_second_quarter_spread": (KIND_QUARTER_SPREAD, 2),
    "football_team_third_quarter_spread": (KIND_QUARTER_SPREAD, 3),
    "football_team_fourth_quarter_spread": (KIND_QUARTER_SPREAD, 4),
    "football_game_first_quarter_total": (KIND_QUARTER_TOTAL, 1),
    "football_game_second_quarter_total": (KIND_QUARTER_TOTAL, 2),
    "football_game_third_quarter_total": (KIND_QUARTER_TOTAL, 3),
    "football_game_fourth_quarter_total": (KIND_QUARTER_TOTAL, 4),
    "football_game_first_half_total": (KIND_HALF_TOTAL, 1),
    "football_game_second_half_total": (KIND_HALF_TOTAL, 2),
    "football_team_first_half_spread": (KIND_HALF_SPREAD, 1),
    "football_team_second_half_spread": (KIND_HALF_SPREAD, 2),
    "football_team_first_half_winner": (KIND_HALF_WINNER, 1),
    "football_team_second_half_winner": (KIND_HALF_WINNER, 2),
    "football_team_first_half_total": (KIND_TEAM_TOTAL, 1),
    "football_team_second_half_total": (KIND_TEAM_TOTAL, 2),
    "football_team_full_game_winner": (KIND_GAME_WINNER, None),
    "football_team_full_game_spread": (KIND_GAME_SPREAD, None),
    # slug -total-N is combined points; -tt-TEAM- is team points.
    "football_team_full_game_total": (KIND_GAME_TOTAL, None),
    "football_team_points_full_game_total": (KIND_TEAM_TOTAL, None),
    "football_game_overtime": (KIND_OVERTIME, None),
}
_PERIOD_RE = re.compile(
    r"\b(?:(?:1st|first|p\s*1|period\s*1)|(?:2nd|second|p\s*2|period\s*2)|"
    r"(?:3rd|third|p\s*3|period\s*3)|(?:4th|fourth|q\s*4|quarter\s*4))\b",
    re.I,
)
_OVER_RE = re.compile(r"\bover\s+(\d+(?:\.\d+)?)\b", re.I)
_SPREAD_RE = re.compile(r"\b(?:by\s+)?(\d+(?:\.\d+)?)\+?\b")


@dataclass
class PolymarketMarket:
    slug: str
    question: str
    sport: str = ""
    kind: str = ""
    period: int | None = None
    team: str | None = None
    floor: float | None = None
    title: str = ""
    sports_type: str = ""
    line: float | None = None
    raw: dict[str, Any] | None = None
    long_team: str | None = None
    short_team: str | None = None
    long_label: str = ""
    short_label: str = ""
    long_id: str = ""
    short_id: str = ""


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _period_from_slug(slug: str) -> int | None:
    hit = re.search(r"(?:^|-)([1-4])q(?:-|$)", str(slug or "").lower())
    if hit:
        return int(hit.group(1))
    return None


def _looks_spread(sports_type: str, blob: str, slug: str) -> bool:
    st = str(sports_type or "").lower()
    slug_l = str(slug or "").lower()
    spaced = f" {blob} "
    if st.endswith("_spread") or st in {"spreads", "spread"}:
        return True
    if "spread" in blob or " cover " in spaced or " wins by " in spaced or " by over " in spaced:
        return True
    if re.search(r"(?:^|-)(?:pos|neg)-\d", slug_l):
        return True
    return False


def _period_from_text(text: str) -> int | None:
    blob = _norm(text)
    if any(tok in blob for tok in ("1st", "first", "p 1", "period 1", "q 1", "quarter 1")):
        return 1
    if any(tok in blob for tok in ("2nd", "second", "p 2", "period 2", "q 2", "quarter 2")):
        return 2
    if any(tok in blob for tok in ("3rd", "third", "p 3", "period 3", "q 3", "quarter 3")):
        return 3
    if any(tok in blob for tok in ("4th", "fourth", "p 4", "period 4", "q 4", "quarter 4")):
        return 4
    return None


def looks_polymarket_game(raw: str) -> bool:
    text = str(raw or "").strip().lower()
    if not text:
        return False
    if "polymarket" in text:
        return True
    if text.startswith("kx"):
        return False
    slug = text.rstrip("/").rsplit("/", 1)[-1]
    head = slug.split("-")[0]
    if head not in POLY_LEAGUES:
        return False
    return bool(re.search(r"\d{4}-\d{2}-\d{2}", slug) or len(slug.split("-")) >= 3)


def parse_polymarket_game(raw: str) -> tuple[str, str]:
    text = str(raw or "").strip().strip('"').strip("'")
    if "://" in text:
        text = urllib.parse.urlparse(text).path
    slug = text.strip("/").rsplit("/", 1)[-1].lower()
    league = slug.split("-")[0]
    seed = SEED_FOR_LEAGUE.get(league, league.upper())
    return seed, slug


def _team_from_sides(raw: dict[str, Any]) -> str | None:
    for side in raw.get("marketSides") or []:
        if not isinstance(side, dict):
            continue
        team = side.get("team")
        if not isinstance(team, dict):
            continue
        abbr = team.get("abbreviation") or team.get("displayAbbreviation")
        if abbr:
            return str(abbr).upper()
    return None


def _canon_team(token: str, aliases: dict[str, tuple[str, ...]]) -> str | None:
    raw = str(token or "").strip()
    if not raw:
        return None
    up, low = raw.upper(), raw.lower()
    for code, names in (aliases or {}).items():
        bucket = {str(code).upper(), *(str(n).upper() for n in names)}
        if up in bucket or low in {str(n).lower() for n in names}:
            return str(code).upper()
    return up


def _teams_match(
    left: str | None,
    right: str | None,
    aliases: dict[str, tuple[str, ...]] | None = None,
) -> bool:
    if not left or not right:
        return False
    a, b = str(left).upper(), str(right).upper()
    if a == b:
        return True
    for code, names in (aliases or {}).items():
        bucket = {str(code).upper(), *(str(n).upper() for n in names)}
        if a in bucket and b in bucket:
            return True
        if a == str(code).upper() and b in bucket:
            return True
        if b == str(code).upper() and a in bucket:
            return True
    return False


def _side_meta(
    raw: dict[str, Any],
    aliases: dict[str, tuple[str, ...]],
) -> tuple[str | None, str | None, str, str]:
    long_team = short_team = None
    long_label = short_label = ""
    for side in raw.get("marketSides") or []:
        if not isinstance(side, dict):
            continue
        team = side.get("team") if isinstance(side.get("team"), dict) else {}
        abbr = str(team.get("abbreviation") or team.get("displayAbbreviation") or "")
        name = str(team.get("name") or team.get("safeName") or "")
        canon = _canon_team(abbr, aliases) if abbr else None
        if canon is None and name:
            canon = _team_from_text(name, aliases)
        desc = str(side.get("description") or "")
        if side.get("long") is True:
            long_team = canon
            long_label = desc or (canon or "YES")
        elif side.get("long") is False:
            short_team = canon
            short_label = desc or (canon or "NO")
    return long_team, short_team, long_label, short_label


def _side_ids(raw: dict[str, Any]) -> tuple[str, str]:
    long_id = short_id = ""
    for side in raw.get("marketSides") or []:
        if not isinstance(side, dict):
            continue
        sid = str(side.get("id") or "")
        if side.get("long") is True:
            long_id = sid
        elif side.get("long") is False:
            short_id = sid
    return long_id, short_id


_TEAM_SIDE_KINDS = {
    KIND_PERIOD_WINNER,
    KIND_QUARTER_WINNER,
    KIND_GAME_WINNER,
    KIND_PERIOD_SPREAD,
    KIND_QUARTER_SPREAD,
    KIND_GAME_SPREAD,
    KIND_HALF_WINNER,
    KIND_HALF_SPREAD,
    KIND_TEAM_TOTAL,
}


def _extend_aliases_from_markets(
    aliases: dict[str, tuple[str, ...]],
    markets: list[PolymarketMarket],
) -> dict[str, tuple[str, ...]]:
    """Join leftover Polymarket abbrevs (missr) onto the unmatched Kalshi code (MIZZ)."""
    out = {str(k).upper(): tuple(v) for k, v in (aliases or {}).items()}
    if len(out) != 2:
        return aliases or {}
    codes = list(out)
    poly: set[str] = set()
    for market in markets:
        for token in (market.long_team, market.short_team):
            if token:
                poly.add(str(token).upper())
    matched = {c for c in codes if c in poly}
    leftover_k = [c for c in codes if c not in matched]
    leftover_p = [p for p in poly if p not in codes]
    if len(leftover_k) == 1 and len(leftover_p) == 1:
        k = leftover_k[0]
        out[k] = tuple({*out[k], leftover_p[0].lower()})
        return out
    return aliases or {}


def _strip_side_prefix(label: str, side: str) -> str:
    text = str(label or "").strip()
    prefix = f"{str(side or 'yes').upper()} — "
    if text.startswith(prefix):
        return text[len(prefix):]
    return text


def poly_period_label(kind: str, period: int | None) -> str:
    if kind in {KIND_QUARTER_TOTAL, KIND_QUARTER_SPREAD, KIND_QUARTER_WINNER} and period:
        return f"Q{period}"
    if kind in {KIND_HALF_TOTAL, KIND_HALF_SPREAD, KIND_HALF_WINNER, KIND_TEAM_TOTAL} and period in {1, 2}:
        return "1H" if period == 1 else "2H"
    if kind in {KIND_PERIOD_TOTAL, KIND_PERIOD_SPREAD, KIND_PERIOD_WINNER} and period:
        return f"P{period}"
    if kind in {KIND_GAME_TOTAL, KIND_GAME_SPREAD, KIND_GAME_WINNER} or (
        kind == KIND_TEAM_TOTAL and not period
    ):
        return "game"
    return ""


def poly_posted_outcome(
    api_side: str | None,
    extra: dict[str, Any] | None,
) -> dict[str, str]:
    """BUY_LONG = marketSides long, BUY_SHORT = short. Never Kalshi YES/NO."""
    yes = str(api_side or "yes").upper() != "NO"
    extra = extra or {}
    line = extra.get("line")
    line_s = ""
    if line is not None and line != "":
        try:
            line_s = f"{float(line):g}"
        except (TypeError, ValueError):
            line_s = str(line)
    label = str(extra.get("long_label" if yes else "short_label") or ("Over" if yes else "Under"))
    return {
        "post": "BUY_LONG" if yes else "BUY_SHORT",
        "label": label,
        "team": str(extra.get("long_team" if yes else "short_team") or ""),
        "side_id": str(extra.get("long_id" if yes else "short_id") or ""),
        "line": line_s,
        "period": str(extra.get("period_label") or ""),
    }


def poly_bet_words(
    intent: BetIntent,
    market: ResolvedMarket | None = None,
    *,
    api_side: str | None = None,
    outcome: str | None = None,
) -> str:
    """Posted exchange outcome: BUY_LONG/SHORT, side id, threshold, period."""
    extra: dict[str, Any] = {}
    if market is not None:
        raw = getattr(market, "extra", None)
        if isinstance(raw, dict):
            extra = raw
    want = str(getattr(intent.side, "value", intent.side) or "yes").upper()
    posted = poly_posted_outcome(api_side or want, extra)
    bits = [posted["post"]]
    if posted["team"]:
        bits.append(posted["team"])
    bits.append(posted["label"] if posted["label"] else (outcome or ""))
    if posted["label"].lower() in {"over", "under"} and posted["line"]:
        bits.append(posted["line"])
    if posted["period"]:
        bits.append(posted["period"])
    if posted["side_id"]:
        bits.append(f"side={posted['side_id']}")
    return " ".join(b for b in bits if b)


def poly_api_side(
    intent: BetIntent,
    *,
    long_team: str | None,
    short_team: str | None,
    aliases: dict[str, tuple[str, ...]] | None = None,
) -> str:
    """YES = BUY_LONG, NO = BUY_SHORT. Invert when the intent team is the short side."""
    want_yes = str(getattr(intent.side, "value", intent.side) or "yes").lower() != "no"
    team = intent.team
    if intent.kind in _TEAM_SIDE_KINDS and team:
        on_long = _teams_match(team, long_team, aliases)
        on_short = _teams_match(team, short_team, aliases)
        if on_short and not on_long:
            return "NO" if want_yes else "YES"
        if on_long:
            return "YES" if want_yes else "NO"
    return "YES" if want_yes else "NO"


def _team_from_text(text: str, aliases: dict[str, tuple[str, ...]]) -> str | None:
    blob = _norm(text)
    hits = [code for code, names in aliases.items() if any(name in blob for name in names)]
    return hits[0] if len(hits) == 1 else None


def _slug_team_total_period(slug: str) -> tuple[bool, int | None]:
    return poly_slug_team_total_period(slug)


_SPREAD_KINDS = {
    KIND_PERIOD_SPREAD,
    KIND_QUARTER_SPREAD,
    KIND_HALF_SPREAD,
    KIND_GAME_SPREAD,
}
_FULL_GAME_SPORTS_TYPES = {
    "football_team_full_game_total",
    "football_team_points_full_game_total",
    "football_team_full_game_winner",
    "football_team_full_game_spread",
    "hockey_team_full_game_winner",
    "hockey_team_full_game_spread",
    "hockey_team_full_game_total",
    "hockey_team_total_goals",
}


def _apply_poly_overrides(
    *,
    kind: str,
    period: int | None,
    team: str | None,
    floor: float | None,
    slug: str,
    sports_type: str,
    short_team: str | None,
    mapped_period: int | None | str = "",
) -> tuple[str, int | None, str | None, float | None]:
    named, slug_period = _slug_team_total_period(slug)
    if named:
        kind = KIND_TEAM_TOTAL
        period = slug_period
    elif re.search(r"(?:^|-)total-\d", str(slug or "").lower()) and "-tt-" not in str(slug or "").lower():
        kind = KIND_GAME_TOTAL
        period = None
    elif sports_type in _FULL_GAME_SPORTS_TYPES and (
        mapped_period is None or mapped_period == ""
    ):
        period = None
    # Keep signed Poly spread lines (pos vs neg are different contracts).
    return kind, period, team, floor


def classify_polymarket_market(
    raw: dict[str, Any],
    *,
    sport: str = "",
    team_aliases: dict[str, tuple[str, ...]] | None = None,
) -> PolymarketMarket:
    question = str(raw.get("question") or raw.get("title") or raw.get("titleShort") or "")
    title = str(raw.get("title") or raw.get("titleShort") or question)
    slug = str(raw.get("slug") or raw.get("id") or "")
    sports_type = str(raw.get("sportsMarketType") or raw.get("marketType") or "").lower()
    line_raw = raw.get("line")
    try:
        line = float(line_raw) if line_raw is not None and line_raw != "" else None
    except (TypeError, ValueError):
        line = None
    blob = _norm(question + " " + title)
    period = _period_from_text(blob) or _period_from_slug(slug)
    aliases = team_aliases or {}
    long_team, short_team, long_label, short_label = _side_meta(raw, aliases)
    long_id, short_id = _side_ids(raw)
    team = long_team or short_team or _team_from_text(blob, aliases)
    kind = ""
    floor = line
    mapped = HOCKEY_TYPE_MAP.get(sports_type) or FOOTBALL_TYPE_MAP.get(sports_type)
    mapped_period: int | None | str = ""
    if mapped:
        kind, mapped_period = mapped
        if mapped_period is not None:
            period = mapped_period
        kind, period, team, floor = _apply_poly_overrides(
            kind=kind,
            period=period,
            team=team,
            floor=floor,
            slug=slug,
            sports_type=sports_type,
            short_team=short_team,
            mapped_period=mapped_period,
        )
        return PolymarketMarket(
            slug=slug,
            question=question,
            sport=sport or ("nhl" if sports_type in HOCKEY_TYPE_MAP else sport),
            kind=kind,
            period=period,
            team=team,
            floor=floor,
            title=title,
            sports_type=sports_type,
            line=line,
            raw=raw,
            long_team=long_team,
            short_team=short_team,
            long_label=long_label,
            short_label=short_label,
            long_id=long_id,
            short_id=short_id,
        )
    if sports_type.startswith(("football_", "hockey_")):
        kind, period, team, floor = _apply_poly_overrides(
            kind=kind,
            period=period,
            team=team,
            floor=floor,
            slug=slug,
            sports_type=sports_type,
            short_team=short_team,
        )
        return PolymarketMarket(
            slug=slug,
            question=question,
            sport=sport,
            kind=kind,
            period=period,
            team=team,
            floor=floor,
            title=title,
            sports_type=sports_type,
            line=line,
            raw=raw,
            long_team=long_team,
            short_team=short_team,
            long_label=long_label,
            short_label=short_label,
            long_id=long_id,
            short_id=short_id,
        )
    if "first 10" in blob or "first ten" in blob or "f10" in blob:
        kind = KIND_FIRST_10
    elif "overtime" in blob or blob.endswith(" ot") or " ot " in f" {blob} ":
        kind = KIND_OVERTIME
    elif _looks_spread(sports_type, blob, slug):
        if period is not None:
            kind = KIND_PERIOD_SPREAD if sport == "nhl" else KIND_QUARTER_SPREAD
        else:
            kind = KIND_GAME_SPREAD
        if floor is None:
            hit = _SPREAD_RE.search(question) or _SPREAD_RE.search(title)
            if hit:
                floor = float(hit.group(1))
    elif (
        sports_type.endswith("_total")
        or sports_type in {"totals", "total"}
        or " over " in f" {blob} "
        or " more than " in blob
    ):
        over = _OVER_RE.search(question) or _OVER_RE.search(title)
        if over and floor is None:
            floor = float(over.group(1))
        if period is not None and "team" not in blob:
            kind = KIND_PERIOD_TOTAL if sport == "nhl" else KIND_QUARTER_TOTAL
        elif team and "team" in blob:
            kind = KIND_TEAM_TOTAL
        else:
            kind = KIND_GAME_TOTAL
    elif sports_type in {"moneyline", "winner"} or "win" in blob:
        if "tie" in blob:
            team = team or "TIE"
        if period is not None:
            kind = KIND_PERIOD_WINNER if sport == "nhl" else KIND_QUARTER_WINNER
        else:
            kind = KIND_GAME_WINNER
    kind, period, team, floor = _apply_poly_overrides(
        kind=kind,
        period=period,
        team=team,
        floor=floor,
        slug=slug,
        sports_type=sports_type,
        short_team=short_team,
    )
    return PolymarketMarket(
        slug=slug,
        question=question,
        sport=sport,
        kind=kind,
        period=period,
        team=team,
        floor=floor,
        title=title,
        sports_type=sports_type,
        line=line,
        raw=raw,
        long_team=long_team,
        short_team=short_team,
        long_label=long_label,
        short_label=short_label,
        long_id=long_id,
        short_id=short_id,
    )


def _floor_close(a: float | None, b: float | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) < 1e-6


def markets_from_payload(
    data: Any,
    *,
    sport: str = "",
    team_aliases: dict[str, tuple[str, ...]] | None = None,
) -> list[PolymarketMarket]:
    events: list[Any] = []
    if isinstance(data, dict):
        events = list(data.get("events") or data.get("markets") or [])
        if not events and isinstance(data.get("market"), dict):
            events = [data]
    elif isinstance(data, list):
        events = data
    out: list[PolymarketMarket] = []
    for item in events:
        if not isinstance(item, dict):
            continue
        nested = item.get("markets")
        if isinstance(nested, list):
            for market in nested:
                if isinstance(market, dict):
                    out.append(
                        classify_polymarket_market(
                            market, sport=sport, team_aliases=team_aliases
                        )
                    )
        elif item.get("question") or item.get("slug") or item.get("sportsMarketType"):
            out.append(
                classify_polymarket_market(item, sport=sport, team_aliases=team_aliases)
            )
    return out


def series_for_market(market: PolymarketMarket) -> str:
    sport = (market.sport or "").lower()
    kind = market.kind
    period = int(market.period) if market.period else None
    football = sport in {"ncaaf", "cfb", "nfl"} or kind.startswith("quarter_") or kind.startswith("half_")
    if football and sport != "nhl":
        college = sport != "nfl"
        if kind == KIND_QUARTER_TOTAL and period:
            return (NCAAF_Q_TOTAL_SERIES if college else Q_TOTAL_SERIES).get(period, "POLYMARKET")
        if kind == KIND_QUARTER_WINNER and period:
            return (NCAAF_Q_WINNER_SERIES if college else NFL_Q_WINNER_SERIES).get(period, "POLYMARKET")
        if kind == KIND_QUARTER_SPREAD and period:
            return (NCAAF_Q_SPREAD_SERIES if college else NFL_Q_SPREAD_SERIES).get(period, "POLYMARKET")
        if kind == KIND_HALF_TOTAL and period:
            return (NCAAF_H_TOTAL_SERIES if college else NFL_H_TOTAL_SERIES).get(period, "POLYMARKET")
        if kind == KIND_HALF_WINNER and period:
            return (NCAAF_H_WINNER_SERIES if college else NFL_H_WINNER_SERIES).get(period, "POLYMARKET")
        if kind == KIND_HALF_SPREAD and period:
            return (NCAAF_H_SPREAD_SERIES if college else NFL_H_SPREAD_SERIES).get(period, "POLYMARKET")
        if kind == KIND_GAME_WINNER:
            return NCAAF_GAME_WINNER_SERIES if college else NFL_GAME_WINNER_SERIES
        if kind == KIND_GAME_SPREAD:
            return NCAAF_GAME_SPREAD_SERIES if college else NFL_GAME_SPREAD_SERIES
        if kind == KIND_GAME_TOTAL:
            return NCAAF_GAME_TOTAL_SERIES if college else NFL_GAME_TOTAL_SERIES
        if kind == KIND_TEAM_TOTAL:
            named, slug_period = _slug_team_total_period(market.slug)
            if named:
                period = slug_period
            half = (NCAAF_H_TEAM_TOTAL_SERIES if college else NFL_H_TEAM_TOTAL_SERIES).get(
                period or 0, ""
            )
            if half and period in {1, 2}:
                return half
            return NCAAF_TEAM_TOTAL_SERIES if college else NFL_TEAM_TOTAL_SERIES
        if kind == KIND_OVERTIME:
            return NCAAF_OT_SERIES if college else "POLYMARKET"
        return "POLYMARKET"
    if kind == KIND_PERIOD_TOTAL and period:
        return NHL_P_TOTAL_SERIES.get(period, "")
    if kind == KIND_PERIOD_WINNER and period:
        return NHL_P_WINNER_SERIES.get(period, "")
    if kind == KIND_PERIOD_SPREAD and period:
        return NHL_P_SPREAD_SERIES.get(period, "")
    if kind == KIND_GAME_WINNER:
        return NHL_GAME_WINNER_SERIES
    if kind == KIND_GAME_SPREAD:
        return NHL_GAME_SPREAD_SERIES
    if kind == KIND_GAME_TOTAL:
        return NHL_GAME_TOTAL_SERIES
    if kind == KIND_TEAM_TOTAL:
        return NHL_TEAM_TOTAL_SERIES
    if kind == KIND_OVERTIME:
        return NHL_OT_SERIES
    return "POLYMARKET"


class PolymarketVenue:
    name = "polymarket"
    dry_run_only = False
    host = POLYMARKET_HOST

    def __init__(
        self,
        markets: list[PolymarketMarket] | None = None,
        *,
        sport: str = "",
        team_aliases: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self.markets = list(markets or [])
        self.sport = sport
        self.team_aliases = team_aliases or {}

    def load_event(self, event: dict[str, Any]) -> None:
        self.markets = markets_from_payload(
            {"markets": list(event.get("markets") or [])},
            sport=self.sport,
            team_aliases=self.team_aliases,
        )
        self.team_aliases = _extend_aliases_from_markets(self.team_aliases, self.markets)

    def load_json(self, path: str | Path) -> None:
        blob = json.loads(Path(path).read_text(encoding="utf-8"))
        self.markets = markets_from_payload(
            blob, sport=self.sport, team_aliases=self.team_aliases
        )

    def fetch_league_events(self, league_slug: str, *, timeout_s: float = 8.0) -> None:
        url = f"{self.host}/v2/leagues/{league_slug}/events?limit=200"
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            return
        self.markets.extend(
            markets_from_payload(data, sport=self.sport, team_aliases=self.team_aliases)
        )

    def _resolved(self, market: PolymarketMarket) -> ResolvedMarket:
        line = market.line if market.line is not None else market.floor
        return ResolvedMarket(
            venue=self.name,
            market_id=market.slug or market.question,
            title=market.title or market.question,
            extra={
                "question": market.question,
                "line": line,
                "long_team": market.long_team,
                "short_team": market.short_team,
                "long_label": market.long_label,
                "short_label": market.short_label,
                "long_id": market.long_id,
                "short_id": market.short_id,
                "period_label": poly_period_label(market.kind, market.period),
                "kind": market.kind,
            },
        )

    def resolve(self, intent: BetIntent) -> ResolvedMarket | None:
        sport = intent.sport or self.sport
        src = str(intent.source_id or "").strip().lower()
        if src:
            for market in self.markets:
                slug = str(market.slug or "").strip().lower()
                if slug and slug == src:
                    return self._resolved(market)
        for market in self.markets:
            if sport and market.sport and market.sport != sport:
                continue
            if not market.kind or market.kind != intent.kind:
                continue
            if intent.kind == KIND_TEAM_TOTAL:
                if (intent.period or None) != (market.period or None):
                    continue
            elif intent.period is not None and market.period is not None and market.period != intent.period:
                continue
            if intent.kind in _TEAM_SIDE_KINDS:
                if intent.team:
                    if not (
                        _teams_match(intent.team, market.long_team, self.team_aliases)
                        or _teams_match(intent.team, market.short_team, self.team_aliases)
                        or _teams_match(intent.team, market.team, self.team_aliases)
                    ):
                        continue
            if intent.kind in {
                KIND_PERIOD_TOTAL,
                KIND_QUARTER_TOTAL,
                KIND_HALF_TOTAL,
                KIND_GAME_TOTAL,
                KIND_TEAM_TOTAL,
                KIND_PERIOD_SPREAD,
                KIND_QUARTER_SPREAD,
                KIND_HALF_SPREAD,
                KIND_GAME_SPREAD,
            }:
                if not _floor_close(intent.floor, market.floor):
                    continue
            return self._resolved(market)
        return None

    def submit(
        self,
        intent: BetIntent,
        market: ResolvedMarket,
        *,
        quantity: int,
        live: bool,
        context: Any | None = None,
    ) -> VenueResult:
        want_side = str(getattr(intent.side, "value", intent.side) or "yes").upper()
        extra = market.extra if isinstance(getattr(market, "extra", None), dict) else {}
        api_side = poly_api_side(
            intent,
            long_team=extra.get("long_team"),
            short_team=extra.get("short_team"),
            aliases=self.team_aliases,
        )
        outcome = extra.get("long_label") if api_side == "YES" else extra.get("short_label")
        human = poly_bet_words(
            intent, market, api_side=api_side, outcome=str(outcome or "") or None
        )
        if not live:
            note = (
                f"POLYMARKET DRY-RUN {human} ({market.market_id}) "
                f"qty={quantity}"
            )
            return VenueResult(
                venue=self.name,
                status="submitted",
                intent=intent,
                market_id=market.market_id,
                note=note,
                dry_run=True,
            )
        from .polymarket_auth import (
            BRUTE_FORCE_USD,
            create_order,
            format_poly_fill,
            get_order,
            resolve_polymarket_auth,
        )
        from .polymarket_client import best_contract_ask

        auth = getattr(context, "_polymarket_auth", None) if context is not None else None
        if auth is None:
            try:
                auth = resolve_polymarket_auth(required=True)
            except Exception as extra:  # noqa: BLE001
                return VenueResult(
                    venue=self.name,
                    status="failed",
                    intent=intent,
                    market_id=market.market_id,
                    note=f"POLYMARKET FAIL auth: {extra}",
                    dry_run=True,
                )
        brute = bool(getattr(context, "brute_force", False)) if context is not None else False
        if context is not None and getattr(context, "brute_price", None) is not None:
            brute = True
        slip = int(getattr(context, "slippage_cents", 1) or 0) if context is not None else 1
        ceil_raw = getattr(context, "limit_ceiling", None) if context is not None else None
        if ceil_raw is None:
            ceiling = BRUTE_FORCE_USD
        else:
            ceiling = min(0.99, max(0.01, int(ceil_raw) / 100.0))
        ask = None if brute else best_contract_ask(market.market_id, api_side)
        if brute:
            cents = getattr(context, "brute_price", None) if context is not None else None
            if cents is None:
                contract_price = ceiling
            else:
                contract_price = min(0.99, max(0.01, int(cents) / 100.0))
            used_brute = True
        elif ask is None:
            used_brute = False
            contract_price = ceiling
        else:
            used_brute = False
            contract_price = min(ceiling, max(0.01, round(ask + slip / 100.0, 2)))
        try:
            resp = create_order(
                auth,
                market_slug=market.market_id,
                side=api_side,
                quantity=quantity,
                contract_price=contract_price,
            )
        except Exception as extra:  # noqa: BLE001
            return VenueResult(
                venue=self.name,
                status="failed",
                intent=intent,
                market_id=market.market_id,
                note=f"POLYMARKET FAIL {human} ({market.market_id}): {extra}",
                dry_run=True,
            )
        order_id = ""
        if isinstance(resp, dict):
            order_id = str(resp.get("id") or "")
            if not order_id:
                nested = resp.get("order")
                if isinstance(nested, dict):
                    order_id = str(nested.get("id") or "")
        note = f"POLYMARKET LIVE {human} ({market.market_id}) qty={quantity} "
        if used_brute:
            note += f"brute-force limit={contract_price:.2f} tif=immediate_or_cancel"
        elif ask is not None:
            note += f"ask={ask:.2f} limit={contract_price:.2f}"
        else:
            note += f"limit={contract_price:.2f}"
        if order_id:
            note += f" id={order_id}"
        fill_bit = format_poly_fill(resp, quantity) if isinstance(resp, dict) else " filled=?"
        if "filled=?" in fill_bit and order_id:
            try:
                fill_bit = format_poly_fill(get_order(auth, order_id), quantity)
            except Exception as extra:  # noqa: BLE001
                err = str(extra).replace("\n", " ")[:80]
                fill_bit = f" filled=? {err}"
        note += fill_bit
        return VenueResult(
            venue=self.name,
            status="submitted",
            intent=intent,
            market_id=market.market_id,
            note=note,
            dry_run=False,
        )

    def skip_missing(self, intent: BetIntent) -> VenueResult:
        return VenueResult(
            venue=self.name,
            status="skipped",
            intent=intent,
            note=f"POLYMARKET SKIPPED: no market for {poly_bet_words(intent)}",
            dry_run=True,
        )

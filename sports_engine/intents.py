"""Canonical bet intents. Strategies speak this; venues map it to tickers/slugs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .catalog import (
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
    NFL_H_WINNER_SERIES,
    NFL_Q_SPREAD_SERIES,
    NFL_Q_WINNER_SERIES,
    NFL_TEAM_TOTAL_SERIES,
    NHL_F10G_SERIES,
    NHL_GAME_SPREAD_SERIES,
    NHL_GAME_TOTAL_SERIES,
    NHL_GAME_WINNER_SERIES,
    NHL_OT_SERIES,
    NHL_P_SPREAD_SERIES,
    NHL_P_TOTAL_SERIES,
    NHL_P_WINNER_SERIES,
    NHL_TEAM_TOTAL_SERIES,
    Q_TOTAL_SERIES,
    row_floor,
    row_series,
    row_title,
    team_abbrev_from_row,
    ticker_parts,
)
from .models import BetSide

KIND_PERIOD_WINNER = "period_winner"
KIND_PERIOD_SPREAD = "period_spread"
KIND_PERIOD_TOTAL = "period_total"
KIND_QUARTER_WINNER = "quarter_winner"
KIND_QUARTER_SPREAD = "quarter_spread"
KIND_QUARTER_TOTAL = "quarter_total"
KIND_HALF_WINNER = "half_winner"
KIND_HALF_SPREAD = "half_spread"
KIND_HALF_TOTAL = "half_total"
KIND_GAME_WINNER = "game_winner"
KIND_GAME_SPREAD = "game_spread"
KIND_GAME_TOTAL = "game_total"
KIND_TEAM_TOTAL = "team_total"
KIND_OVERTIME = "overtime"
KIND_FIRST_10 = "first_10"
KIND_FIRST_TD_TEAM = "first_td_team"
KIND_DST_TD = "dst_td"
KIND_TEAM_REC_TD = "team_rec_td"
KIND_UNKNOWN = "unknown"


@dataclass(frozen=True)
class BetIntent:
    """Exchange-independent action: 'P1 total over 0.5 YES'."""

    kind: str
    side: BetSide
    sport: str = ""
    period: int | None = None
    team: str | None = None
    floor: float | None = None
    label: str = ""
    source_id: str = ""

    def key(self) -> tuple[Any, ...]:
        floor = None if self.floor is None else round(float(self.floor), 3)
        return (
            self.sport,
            self.kind,
            self.period,
            str(self.team or "").upper(),
            floor,
            self.side.value,
        )


def _rev(mapping: dict[int, str]) -> dict[str, int]:
    return {str(series).upper(): int(num) for num, series in mapping.items()}


_NHL_P_WIN = _rev(NHL_P_WINNER_SERIES)
_NHL_P_SPREAD = _rev(NHL_P_SPREAD_SERIES)
_NHL_P_TOTAL = _rev(NHL_P_TOTAL_SERIES)
_NCAAF_Q_WIN = _rev(NCAAF_Q_WINNER_SERIES)
_NCAAF_Q_SPREAD = _rev(NCAAF_Q_SPREAD_SERIES)
_NCAAF_Q_TOTAL = _rev(NCAAF_Q_TOTAL_SERIES)
_NCAAF_H_WIN = _rev(NCAAF_H_WINNER_SERIES)
_NCAAF_H_SPREAD = _rev(NCAAF_H_SPREAD_SERIES)
_NCAAF_H_TOTAL = _rev(NCAAF_H_TOTAL_SERIES)
_NCAAF_H_TEAM = _rev(NCAAF_H_TEAM_TOTAL_SERIES)
_NFL_Q_WIN = _rev(NFL_Q_WINNER_SERIES)
_NFL_Q_SPREAD = _rev(NFL_Q_SPREAD_SERIES)
_NFL_Q_TOTAL = _rev(Q_TOTAL_SERIES)
_NFL_H_WIN = _rev(NFL_H_WINNER_SERIES)
_NFL_H_SPREAD = _rev(NFL_H_SPREAD_SERIES)
_NFL_H_TOTAL = _rev(NFL_H_TOTAL_SERIES)
_NFL_H_TEAM = _rev(NFL_H_TEAM_TOTAL_SERIES)

_ORD = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}


def _nth(n: int | None) -> str:
    if n is None:
        return "?"
    return _ORD.get(int(n), str(n))


def intent_label(intent: BetIntent, *, fallback: str = "") -> str:
    side = intent.side.value.upper()
    team = intent.team or ""
    floor = intent.floor
    if intent.kind == KIND_PERIOD_TOTAL:
        return f"{side} — P{intent.period} over {floor}"
    if intent.kind == KIND_PERIOD_WINNER:
        src = str(intent.source_id or "").upper()
        if str(team).upper() == "TIE" or src.endswith("-TIE") or src.endswith("TIE"):
            return f"{side} — P{intent.period} tie"
        return f"{side} — {team} wins P{intent.period}"
    if intent.kind == KIND_PERIOD_SPREAD:
        return f"{side} — {team} P{intent.period} by {floor}+"
    if intent.kind == KIND_QUARTER_TOTAL:
        return f"{side} — {_nth(intent.period)} quarter combined total over {floor}"
    if intent.kind == KIND_QUARTER_WINNER:
        return f"{side} — {team} wins {_nth(intent.period)} quarter"
    if intent.kind == KIND_QUARTER_SPREAD:
        return f"{side} — {team} wins {_nth(intent.period)} quarter by {floor}+"
    if intent.kind == KIND_HALF_TOTAL:
        return f"{side} — {_nth(intent.period)} half combined total over {floor}"
    if intent.kind == KIND_HALF_WINNER:
        return f"{side} — {team} wins {_nth(intent.period)} half"
    if intent.kind == KIND_HALF_SPREAD:
        return f"{side} — {team} wins {_nth(intent.period)} half by {floor}+"
    if intent.kind == KIND_GAME_WINNER:
        return f"{side} — {team} wins the game"
    if intent.kind == KIND_GAME_SPREAD:
        return f"{side} — {team} wins the game by {floor}+"
    if intent.kind == KIND_GAME_TOTAL:
        return f"{side} — game combined total over {floor}"
    if intent.kind == KIND_TEAM_TOTAL:
        span = f" {_nth(intent.period)} half" if intent.period in {1, 2} and intent.sport != "nhl" else ""
        return f"{side} — {team}{span} team total over {floor}"
    if intent.kind == KIND_OVERTIME:
        return f"{side} — overtime"
    if intent.kind == KIND_FIRST_10:
        return f"{side} — goal in first 10 min"
    if intent.kind == KIND_FIRST_TD_TEAM:
        if str(team).upper() in {"NONE", "NO", ""}:
            return f"{side} — no team scores a TD"
        return f"{side} — {team} scores first TD"
    if intent.kind == KIND_DST_TD:
        return f"{side} — 1+ defensive or special teams TDs"
    if intent.kind == KIND_TEAM_REC_TD:
        n = 1
        if floor is not None:
            n = max(1, int(float(floor)) + 1)
        return f"{side} — {team} {n}+ receiving TDs"
    if fallback.strip():
        return f"{side} — {fallback.strip()}"
    return f"{side} — {intent.kind}"


def infer_intent(
    row: Any,
    side: BetSide | str,
    *,
    game_code: str = "",
    reason: str = "",
) -> BetIntent:
    """Map a Kalshi catalog row onto a canonical intent. Core stays ticker-free after this."""
    series = row_series(row)
    ticker = str(getattr(row, "ticker", "") or "")
    raw_side = side.value if isinstance(side, BetSide) else str(side or "yes")
    bet_side = BetSide.NO if str(raw_side).lower() == "no" else BetSide.YES
    team = team_abbrev_from_row(row, game_code)
    floor = row_floor(row)
    sport = ""
    kind = KIND_UNKNOWN
    period: int | None = None
    if series.startswith("KXNHL"):
        sport = "nhl"
        if series in _NHL_P_TOTAL:
            kind, period = KIND_PERIOD_TOTAL, _NHL_P_TOTAL[series]
        elif series in _NHL_P_WIN:
            kind, period = KIND_PERIOD_WINNER, _NHL_P_WIN[series]
        elif series in _NHL_P_SPREAD:
            kind, period = KIND_PERIOD_SPREAD, _NHL_P_SPREAD[series]
        elif series == NHL_GAME_WINNER_SERIES:
            kind = KIND_GAME_WINNER
        elif series == NHL_GAME_SPREAD_SERIES:
            kind = KIND_GAME_SPREAD
        elif series == NHL_GAME_TOTAL_SERIES:
            kind = KIND_GAME_TOTAL
        elif series == NHL_TEAM_TOTAL_SERIES:
            kind = KIND_TEAM_TOTAL
        elif series == NHL_OT_SERIES:
            kind = KIND_OVERTIME
        elif series == NHL_F10G_SERIES:
            kind = KIND_FIRST_10
    elif series.startswith("KXNCAAF"):
        sport = "ncaaf"
        if series in _NCAAF_Q_TOTAL:
            kind, period = KIND_QUARTER_TOTAL, _NCAAF_Q_TOTAL[series]
        elif series in _NCAAF_Q_WIN:
            kind, period = KIND_QUARTER_WINNER, _NCAAF_Q_WIN[series]
        elif series in _NCAAF_Q_SPREAD:
            kind, period = KIND_QUARTER_SPREAD, _NCAAF_Q_SPREAD[series]
        elif series in _NCAAF_H_TOTAL:
            kind, period = KIND_HALF_TOTAL, _NCAAF_H_TOTAL[series]
        elif series in _NCAAF_H_WIN:
            kind, period = KIND_HALF_WINNER, _NCAAF_H_WIN[series]
        elif series in _NCAAF_H_SPREAD:
            kind, period = KIND_HALF_SPREAD, _NCAAF_H_SPREAD[series]
        elif series in _NCAAF_H_TEAM:
            kind, period = KIND_TEAM_TOTAL, _NCAAF_H_TEAM[series]
        elif series == NCAAF_GAME_WINNER_SERIES:
            kind = KIND_GAME_WINNER
        elif series == NCAAF_GAME_SPREAD_SERIES:
            kind = KIND_GAME_SPREAD
        elif series == NCAAF_GAME_TOTAL_SERIES:
            kind = KIND_GAME_TOTAL
        elif series == NCAAF_TEAM_TOTAL_SERIES:
            kind = KIND_TEAM_TOTAL
        elif series == NCAAF_OT_SERIES:
            kind = KIND_OVERTIME
        elif series == "KXNCAAFFIRSTTDTEAM":
            kind = KIND_FIRST_TD_TEAM
            if str(ticker_parts(ticker)[2]).upper() in {"NONE", "NO"}:
                team = "NONE"
        elif series == "KXNCAAFDSTTD":
            kind = KIND_DST_TD
        elif series == "KXNCAAFTEAMRECTD":
            kind = KIND_TEAM_REC_TD
    elif series.startswith("KXNFL"):
        sport = "nfl"
        if series in _NFL_Q_TOTAL:
            kind, period = KIND_QUARTER_TOTAL, _NFL_Q_TOTAL[series]
        elif series in _NFL_Q_WIN:
            kind, period = KIND_QUARTER_WINNER, _NFL_Q_WIN[series]
        elif series in _NFL_Q_SPREAD:
            kind, period = KIND_QUARTER_SPREAD, _NFL_Q_SPREAD[series]
        elif series in _NFL_H_TOTAL:
            kind, period = KIND_HALF_TOTAL, _NFL_H_TOTAL[series]
        elif series in _NFL_H_WIN:
            kind, period = KIND_HALF_WINNER, _NFL_H_WIN[series]
        elif series in _NFL_H_SPREAD:
            kind, period = KIND_HALF_SPREAD, _NFL_H_SPREAD[series]
        elif series in _NFL_H_TEAM:
            kind, period = KIND_TEAM_TOTAL, _NFL_H_TEAM[series]
        elif series == NFL_GAME_WINNER_SERIES:
            kind = KIND_GAME_WINNER
        elif series == NFL_GAME_SPREAD_SERIES:
            kind = KIND_GAME_SPREAD
        elif series == NFL_GAME_TOTAL_SERIES:
            kind = KIND_GAME_TOTAL
        elif series == NFL_TEAM_TOTAL_SERIES:
            kind = KIND_TEAM_TOTAL
        elif series == "KXNFLFIRSTTDTEAM":
            kind = KIND_FIRST_TD_TEAM
            if str(ticker_parts(ticker)[2]).upper() in {"NONE", "NO"}:
                team = "NONE"
    intent = BetIntent(
        kind=kind,
        side=bet_side,
        sport=sport,
        period=period,
        team=team,
        floor=floor,
        label="",
        source_id=ticker,
    )
    return BetIntent(
        kind=intent.kind,
        side=intent.side,
        sport=intent.sport,
        period=intent.period,
        team=intent.team,
        floor=intent.floor,
        label=intent_label(intent, fallback=row_title(row)),
        source_id=intent.source_id,
    )

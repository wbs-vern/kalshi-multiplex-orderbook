"""NHL period end and OT start. P3 not-tied settles the game; tied waits for `ot`."""

from __future__ import annotations

from typing import Any, Sequence

from ..catalog import (
    NHL_F10G_SERIES,
    NHL_GAME_SPREAD_SERIES,
    NHL_GAME_TOTAL_SERIES,
    NHL_GAME_WINNER_SERIES,
    NHL_OT_SERIES,
    NHL_P_SPREAD_SERIES,
    NHL_P_TOTAL_SERIES,
    NHL_P_WINNER_SERIES,
    NHL_TEAM_TOTAL_SERIES,
    market_id,
    row_floor,
    row_series,
    team_abbrev_from_row,
)
from ..models import BetSide, CandidateBet, CandidateStatus, EventType, GameState
from .quarter_end import _settle_period


def preview_nhl_pend(
    rows: Sequence[Any],
    game_state: GameState,
    *,
    sent: set[str] | None = None,
    ended_period: int | None = None,
    away_this_p: int | None = None,
    home_this_p: int | None = None,
) -> list[CandidateBet]:
    ended = int(ended_period if ended_period is not None else game_state.quarter)
    away_p = (
        int(away_this_p)
        if away_this_p is not None
        else int(game_state.away_score - game_state.away_score_at_q_start)
    )
    home_p = (
        int(home_this_p)
        if home_this_p is not None
        else int(game_state.home_score - game_state.home_score_at_q_start)
    )
    sent_ids = {s.upper() for s in (sent or set())}
    out: list[CandidateBet] = []
    if 1 <= ended <= 3:
        _settle_period(
            rows,
            game_state,
            away_pts=away_p,
            home_pts=home_p,
            winner_series=NHL_P_WINNER_SERIES.get(ended),
            spread_series=NHL_P_SPREAD_SERIES.get(ended),
            total_series=NHL_P_TOTAL_SERIES.get(ended),
            team_total_series=None,
            label=f"P{ended}",
            sent_ids=sent_ids,
            out=out,
        )
        for cand in out:
            cand.strategy_id = "nhl_period"
            cand.trigger = "pend"
    if ended == 1 and (away_p + home_p) == 0:
        for row in rows:
            if row_series(row) != NHL_F10G_SERIES:
                continue
            mid = market_id(row)
            if not mid or mid in sent_ids:
                continue
            out.append(
                CandidateBet(
                    strategy_id="nhl_period",
                    market_id=mid,
                    side=BetSide.NO,
                    reason="NO — goal in first 10 min",
                    trigger="pend",
                    suggested_quantity=1,
                    status=CandidateStatus.ELIGIBLE,
                )
            )
    tied = int(game_state.away_score) == int(game_state.home_score)
    if ended == 3 and tied:
        for row in rows:
            if row_series(row) != NHL_OT_SERIES:
                continue
            mid = market_id(row)
            if not mid or mid in sent_ids:
                continue
            floor = row_floor(row)
            if floor is not None and floor > 1:
                continue
            out.append(
                CandidateBet(
                    strategy_id="nhl_period",
                    market_id=mid,
                    side=BetSide.YES,
                    reason="YES — overtime",
                    trigger="pend",
                    suggested_quantity=1,
                    status=CandidateStatus.ELIGIBLE,
                )
            )
    if ended == 3 and not tied:
        _settle_period(
            rows,
            game_state,
            away_pts=int(game_state.away_score),
            home_pts=int(game_state.home_score),
            winner_series=NHL_GAME_WINNER_SERIES,
            spread_series=NHL_GAME_SPREAD_SERIES,
            total_series=NHL_GAME_TOTAL_SERIES,
            team_total_series=NHL_TEAM_TOTAL_SERIES,
            label="game",
            sent_ids=sent_ids,
            out=out,
        )
        for cand in out:
            if cand.trigger == "qend":
                cand.strategy_id = "nhl_period"
                cand.trigger = "pend"
        for row in rows:
            if row_series(row) != NHL_OT_SERIES:
                continue
            mid = market_id(row)
            if not mid or mid in sent_ids:
                continue
            out.append(
                CandidateBet(
                    strategy_id="nhl_period",
                    market_id=mid,
                    side=BetSide.NO,
                    reason="NO — overtime",
                    trigger="pend",
                    suggested_quantity=1,
                    status=CandidateStatus.ELIGIBLE,
                )
            )
    return out


def regulation_ended_tied(game_state: GameState) -> bool:
    return bool(getattr(game_state, "regulation_ended", False)) and (
        int(game_state.away_score) == int(game_state.home_score)
    )


def preview_nhl_ot(
    rows: Sequence[Any],
    game_state: GameState,
    *,
    sent: set[str] | None = None,
) -> list[CandidateBet]:
    if not regulation_ended_tied(game_state):
        return []
    sent_ids = {s.upper() for s in (sent or set())}
    out: list[CandidateBet] = []
    for row in rows:
        if row_series(row) != NHL_OT_SERIES:
            continue
        mid = market_id(row)
        if not mid or mid in sent_ids:
            continue
        floor = row_floor(row)
        if floor is not None and floor > 1:
            continue
        out.append(
            CandidateBet(
                strategy_id="nhl_period",
                market_id=mid,
                side=BetSide.YES,
                reason="YES — overtime",
                trigger="ot",
                suggested_quantity=1,
                status=CandidateStatus.ELIGIBLE,
            )
        )
    return out


class NhlPeriodStrategy:
    id = "nhl_period"

    def __init__(self, rows: Sequence[Any]) -> None:
        self.rows = list(rows)

    def evaluate(self, game_state: GameState) -> list[CandidateBet]:
        event = game_state.last_event
        if event is None:
            return []
        if event.type is EventType.QUARTER and event.payload.get("end"):
            return preview_nhl_pend(
                self.rows,
                game_state,
                ended_period=int(event.payload.get("ended_quarter") or game_state.quarter),
                away_this_p=int(event.payload.get("away_this_q") or 0),
                home_this_p=int(event.payload.get("home_this_q") or 0),
            )
        if event.payload.get("ot"):
            return preview_nhl_ot(self.rows, game_state)
        return []

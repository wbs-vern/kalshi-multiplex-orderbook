"""NHL goal: +1 newly cleared period/game/team overs. No player props."""

from __future__ import annotations

from typing import Any, Sequence

from ..catalog import (
    NHL_F10G_SERIES,
    NHL_GAME_SPREAD_SERIES,
    NHL_GAME_TOTAL_SERIES,
    NHL_GAME_WINNER_SERIES,
    NHL_P_TOTAL_SERIES,
    NHL_TEAM_TOTAL_SERIES,
    market_id,
    overs_cleared_by,
    resolve_game_team,
    row_floor,
    row_series,
    team_abbrev_from_row,
)
from ..models import BetSide, CandidateBet, CandidateStatus, GameState
from ..play_protocol import parse_elapsed_clock


def _add(
    out: list[CandidateBet],
    sent_ids: set[str],
    row: Any,
    side: BetSide,
    reason: str,
    *,
    trigger: str = "goal",
) -> None:
    if row is None:
        return
    mid = market_id(row)
    if not mid or mid in sent_ids:
        return
    if any(c.market_id == mid and c.side == side for c in out):
        return
    out.append(
        CandidateBet(
            strategy_id="nhl_goal",
            market_id=mid,
            side=side,
            reason=reason,
            trigger=trigger,
            suggested_quantity=1,
            status=CandidateStatus.ELIGIBLE,
        )
    )


def _floor_label(row: Any) -> str:
    fl = row_floor(row)
    return str(fl) if fl is not None else "?"


def preview_nhl_goal(
    rows: Sequence[Any],
    game_state: GameState,
    team_token: str,
    *,
    sent: set[str] | None = None,
    elapsed_s: int | None = None,
) -> list[CandidateBet]:
    team = resolve_game_team(team_token, game_state.away, game_state.home)
    if not team:
        return []
    sent_ids = {s.upper() for s in (sent or set())}
    out: list[CandidateBet] = []
    period = int(game_state.quarter)
    pts_p = float(game_state.points_this_quarter)
    after_p = pts_p + 1.0
    p_series = NHL_P_TOTAL_SERIES.get(period)
    if p_series:
        for row in overs_cleared_by(
            rows, p_series, before=pts_p, after=after_p, sent=sent_ids
        ):
            _add(out, sent_ids, row, BetSide.YES, f"YES — P{period} over {_floor_label(row)}")

    game_pts = float(game_state.away_score + game_state.home_score)
    for row in overs_cleared_by(
        rows, NHL_GAME_TOTAL_SERIES, before=game_pts, after=game_pts + 1.0, sent=sent_ids
    ):
        _add(out, sent_ids, row, BetSide.YES, f"YES — game over {_floor_label(row)}")

    stats = game_state.team_stats(team)
    team_pts = float(stats.score) if stats is not None else 0.0
    for row in overs_cleared_by(
        rows,
        NHL_TEAM_TOTAL_SERIES,
        before=team_pts,
        after=team_pts + 1.0,
        game_code=game_state.game_code,
        team=team,
        sent=sent_ids,
    ):
        _add(out, sent_ids, row, BetSide.YES, f"YES — {team} over {_floor_label(row)}")

    clock_s = elapsed_s
    if clock_s is None:
        clock_s = parse_elapsed_clock(str(game_state.clock or ""))
    if period == 1 and clock_s is not None:
        for row in rows:
            if row_series(row) != NHL_F10G_SERIES:
                continue
            if clock_s < 600:
                _add(out, sent_ids, row, BetSide.YES, "YES — goal in first 10 min")
            else:
                _add(out, sent_ids, row, BetSide.NO, "NO — goal in first 10 min")

    if period >= 4:
        away_after = int(game_state.away_score)
        home_after = int(game_state.home_score)
        if team == game_state.away:
            away_after += 1
        else:
            home_after += 1
        winner = game_state.away if away_after > home_after else game_state.home
        margin = abs(away_after - home_after)
        total = away_after + home_after
        team_after = {game_state.away: away_after, game_state.home: home_after}
        for row in rows:
            series = row_series(row)
            mid = market_id(row)
            if series == NHL_GAME_WINNER_SERIES:
                suffix = team_abbrev_from_row(row, game_state.game_code)
                if suffix == winner:
                    _add(out, sent_ids, row, BetSide.YES, f"YES — {suffix} wins", trigger="ot-goal")
                elif suffix in {game_state.away, game_state.home}:
                    _add(out, sent_ids, row, BetSide.NO, f"NO — {suffix} wins", trigger="ot-goal")
            elif series == NHL_GAME_SPREAD_SERIES:
                suffix = team_abbrev_from_row(row, game_state.game_code)
                floor = row_floor(row)
                if suffix is None or floor is None:
                    continue
                if suffix == winner and margin > floor:
                    _add(
                        out,
                        sent_ids,
                        row,
                        BetSide.YES,
                        f"YES — {suffix} wins by {floor}+",
                        trigger="ot-goal",
                    )
                else:
                    _add(
                        out,
                        sent_ids,
                        row,
                        BetSide.NO,
                        f"NO — {suffix} wins by {floor}+",
                        trigger="ot-goal",
                    )
            elif series == NHL_GAME_TOTAL_SERIES:
                floor = row_floor(row)
                if floor is None or mid in sent_ids:
                    continue
                if total > floor:
                    if not any(c.market_id == mid for c in out):
                        _add(
                            out,
                            sent_ids,
                            row,
                            BetSide.YES,
                            f"YES — game over {floor}",
                            trigger="ot-goal",
                        )
                else:
                    _add(
                        out,
                        sent_ids,
                        row,
                        BetSide.NO,
                        f"NO — game over {floor}",
                        trigger="ot-goal",
                    )
            elif series == NHL_TEAM_TOTAL_SERIES:
                suffix = team_abbrev_from_row(row, game_state.game_code)
                floor = row_floor(row)
                if suffix is None or floor is None:
                    continue
                pts = team_after.get(suffix, 0)
                if pts > floor:
                    if not any(c.market_id == mid for c in out):
                        _add(
                            out,
                            sent_ids,
                            row,
                            BetSide.YES,
                            f"YES — {suffix} over {floor}",
                            trigger="ot-goal",
                        )
                else:
                    _add(
                        out,
                        sent_ids,
                        row,
                        BetSide.NO,
                        f"NO — {suffix} over {floor}",
                        trigger="ot-goal",
                    )
    return out


class NhlGoalStrategy:
    id = "nhl_goal"

    def __init__(self, rows: Sequence[Any]) -> None:
        self.rows = list(rows)

    def evaluate(self, game_state: GameState) -> list[CandidateBet]:
        event = game_state.last_event
        if event is None or event.team is None:
            return []
        if str(event.payload.get("sport") or "") != "nhl":
            return []
        return preview_nhl_goal(
            self.rows,
            game_state,
            event.team,
            elapsed_s=parse_elapsed_clock(str(event.clock or game_state.clock or "")),
        )

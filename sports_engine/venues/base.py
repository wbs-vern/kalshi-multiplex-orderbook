"""Venue contract. No sports stats, no Kalshi tickers in the core."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from ..intents import BetIntent
from ..models import BetSide


@dataclass(frozen=True)
class ResolvedMarket:
    venue: str
    market_id: str
    title: str = ""
    extra: dict[str, Any] | None = None


@dataclass(frozen=True)
class VenueResult:
    venue: str
    status: str  # submitted | skipped | failed
    intent: BetIntent
    market_id: str = ""
    note: str = ""
    dry_run: bool = True


class Venue(Protocol):
    name: str
    dry_run_only: bool

    def resolve(self, intent: BetIntent) -> ResolvedMarket | None:
        ...

    def submit(
        self,
        intent: BetIntent,
        market: ResolvedMarket,
        *,
        quantity: int,
        live: bool,
        context: Any | None = None,
    ) -> VenueResult:
        ...

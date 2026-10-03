"""Kalshi venue: identity-map intents that still carry a Kalshi ticker."""

from __future__ import annotations

from typing import Any

from ..intents import BetIntent
from .base import ResolvedMarket, VenueResult


class KalshiVenue:
    name = "kalshi"
    dry_run_only = False

    def resolve(self, intent: BetIntent) -> ResolvedMarket | None:
        ticker = str(intent.source_id or "").strip()
        if not ticker:
            return None
        return ResolvedMarket(venue=self.name, market_id=ticker, title=intent.label)

    def submit(
        self,
        intent: BetIntent,
        market: ResolvedMarket,
        *,
        quantity: int,
        live: bool,
        context: Any | None = None,
    ) -> VenueResult:
        """Trader confirm still runs the existing Kalshi buy helpers."""
        raise RuntimeError("KalshiVenue.submit is wired in sports_trader.confirm, not here")

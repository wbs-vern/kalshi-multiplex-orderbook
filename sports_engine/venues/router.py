"""Fan a single BetIntent out to enabled venues. One miss does not abort the rest."""

from __future__ import annotations

from typing import Any, Sequence

from ..intents import BetIntent
from .base import Venue, VenueResult
from .kalshi_venue import KalshiVenue
from .polymarket import PolymarketVenue


def parse_backend_names(value: str | None) -> tuple[str, ...]:
    raw = str(value or "kalshi").strip().lower()
    if raw in {"all", "both"}:
        return ("kalshi", "polymarket")
    if raw in {"kalshi", "polymarket"}:
        return (raw,)
    return ("kalshi",)


def enabled_venues(
    names: Sequence[str],
    *,
    polymarket: PolymarketVenue | None = None,
) -> list[Venue]:
    out: list[Venue] = []
    for name in names:
        if name == "kalshi":
            out.append(KalshiVenue())
        elif name == "polymarket":
            out.append(polymarket or PolymarketVenue())
    return out


def execute_intent(
    intent: BetIntent,
    venues: Sequence[Venue],
    *,
    quantity: int,
    live: bool,
    context: Any | None = None,
    kalshi_submit=None,
) -> list[VenueResult]:
    results: list[VenueResult] = []
    for venue in venues:
        resolved = venue.resolve(intent)
        if resolved is None:
            results.append(
                VenueResult(
                    venue=venue.name,
                    status="skipped",
                    intent=intent,
                    note=f"{venue.name.upper()} SKIPPED: no market for {intent.label or intent.kind}",
                    dry_run=True,
                )
            )
            continue
        if venue.name == "kalshi" and kalshi_submit is not None:
            results.append(kalshi_submit(intent, resolved, quantity=quantity, live=live))
            continue
        live_here = bool(live) and not bool(getattr(venue, "dry_run_only", False))
        results.append(
            venue.submit(
                intent,
                resolved,
                quantity=quantity,
                live=live_here,
                context=context,
            )
        )
    return results

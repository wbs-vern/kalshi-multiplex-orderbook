"""Fan a single BetIntent out to enabled venues. One miss does not abort the rest."""

from __future__ import annotations

from typing import Any, Sequence

from ..intents import BetIntent
from .base import Venue, VenueResult
from .kalshi_venue import KalshiVenue
from .polymarket import PolymarketVenue, looks_polymarket_game


def split_csv(value: str | None) -> list[str]:
    return [p.strip() for p in str(value or "").replace(";", ",").split(",") if p.strip()]


def parse_backend_names(value: str | None) -> tuple[str, ...]:
    raw = str(value or "kalshi").strip().lower()
    if not raw:
        return ("kalshi",)
    parts: list[str] = []
    for tok in split_csv(raw):
        tok = tok.lower()
        if tok in {"all", "both"}:
            parts.extend(["kalshi", "polymarket"])
        elif tok in {"kalshi", "polymarket"}:
            parts.append(tok)
        else:
            raise ValueError(
                f"unknown backend {tok!r} (kalshi, polymarket, all)"
            )
    out: list[str] = []
    for name in parts:
        if name not in out:
            out.append(name)
    return tuple(out) or ("kalshi",)


def pair_venue_slugs(
    backends: Sequence[str],
    slugs: Sequence[str],
    positional_game: str | None = None,
) -> dict[str, str]:
    """One slug per venue, same order as --backends."""
    names = [str(n).strip().lower() for n in backends if str(n).strip()]
    if not names:
        names = ["kalshi"]
    slug_list = [str(s).strip() for s in slugs if str(s).strip()]
    if slug_list:
        if len(slug_list) != len(names):
            raise ValueError(
                f"--slugs ({len(slug_list)}) must match --backends ({len(names)}), "
                "same order. Example: --backends kalshi,polymarket "
                "--slugs kxnhlgame-26oct04flaana,nhl-fla-ana-2026-10-04"
            )
        return dict(zip(names, slug_list))
    game = str(positional_game or "").strip()
    if not game:
        raise ValueError(
            "need a game id or --slugs. Multi-venue: "
            "--backends kalshi,polymarket "
            "--slugs kxnhlgame-26oct04flaana,nhl-fla-ana-2026-10-04"
        )
    if len(names) == 1:
        return {names[0]: game}
    out: dict[str, str] = {}
    poly = looks_polymarket_game(game)
    for name in names:
        if name == "polymarket" and poly:
            out[name] = game
        elif name == "kalshi" and not poly:
            out[name] = game
    if len(out) == len(names):
        return out
    raise ValueError(
        "multi-backend needs a slug per venue: "
        "--backends kalshi,polymarket "
        "--slugs kxnhlgame-26oct04flaana,nhl-fla-ana-2026-10-04"
    )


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

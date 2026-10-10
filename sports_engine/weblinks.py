"""Clickable exchange URLs for --verbose-weblinks."""

from __future__ import annotations

import re

from .venues.polymarket import POLY_LEAGUES

_DATE = re.compile(r"(?:^|-)(\d{4}-\d{2}-\d{2})(?:-|$)")


def kalshi_market_url(ticker: str, series: str = "") -> str:
    tok = str(ticker or "").strip().lower()
    if not tok.startswith("kx"):
        return ""
    ser = str(series or tok.split("-")[0]).strip().lower()
    if not ser.startswith("kx"):
        ser = tok.split("-")[0]
    return f"https://kalshi.com/markets/{ser}/{tok}"


def polymarket_event_slug(market_slug: str, event_slug: str = "") -> str:
    pinned = str(event_slug or "").strip().strip("/")
    if pinned:
        return pinned.rsplit("/", 1)[-1]
    slug = str(market_slug or "").strip().strip("/").lower()
    parts = slug.split("-")
    for i, token in enumerate(parts):
        if token not in POLY_LEAGUES:
            continue
        rest = "-".join(parts[i:])
        hit = _DATE.search(rest)
        if not hit:
            return "-".join(parts[i:])
        return rest[: hit.end(1)]
    return slug


def polymarket_market_url(market_slug: str, event_slug: str = "") -> str:
    slug = str(market_slug or "").strip().strip("/")
    if not slug:
        return ""
    event = polymarket_event_slug(slug, event_slug)
    league = event.split("-")[0] if event else ""
    if league in POLY_LEAGUES and event:
        return f"https://polymarket.us/sports/{league}/{event}/{slug}"
    return f"https://polymarket.us/event/{slug}"


def market_weblink(
    *,
    venue: str,
    ticker: str,
    series: str = "",
    event_slug: str = "",
) -> str:
    name = str(venue or "").lower()
    if name == "kalshi":
        return kalshi_market_url(ticker, series)
    if name == "polymarket":
        return polymarket_market_url(ticker, event_slug)
    return ""

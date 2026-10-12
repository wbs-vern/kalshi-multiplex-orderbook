"""Polymarket US client. Prefer official SDK; public HTTP if it is not installed."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

POLYMARKET_HOST = "https://gateway.polymarket.us"


def unwrap_event(data: Any) -> dict[str, Any] | None:
    if not isinstance(data, dict):
        return None
    event = data.get("event")
    if isinstance(event, dict):
        return event
    if data.get("slug") or data.get("markets"):
        return data
    return None


def _http_get_json(url: str, *, timeout_s: float = 20.0) -> Any:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _px(value: Any) -> float | None:
    if isinstance(value, dict):
        inner = value.get("px")
        if isinstance(inner, dict):
            value = inner
        elif inner is not None:
            value = inner
        if isinstance(value, dict):
            value = value.get("price") or value.get("value") or value.get("px")
            if isinstance(value, dict):
                value = value.get("value")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number > 1.0:
        number = number / 100.0
    if 0.01 <= number <= 0.99:
        return number
    return None


def _first(seq: Any) -> Any:
    if isinstance(seq, (list, tuple)) and seq:
        return seq[0]
    return None


def market_bbo(slug: str, *, host: str = POLYMARKET_HOST) -> tuple[float | None, float | None]:
    """YES/long (best_bid, best_ask) as 0.01..0.99."""
    slug = str(slug or "").strip().strip("/")
    if not slug:
        return None, None
    quoted = urllib.parse.quote(slug, safe="")
    payload = None
    for path in (
        f"/v1/markets/{quoted}/bbo",
        f"/v1/markets/{quoted}/book",
        f"/v1/markets/slug/{quoted}/book",
    ):
        try:
            payload = _http_get_json(f"{host.rstrip('/')}{path}", timeout_s=8.0)
            break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, urllib.error.HTTPError):
            continue
    if not isinstance(payload, dict):
        return None, None
    data = payload.get("marketData") if isinstance(payload.get("marketData"), dict) else payload
    if not isinstance(data, dict):
        data = payload
    book = data.get("book") if isinstance(data.get("book"), dict) else data
    bid = _px(book.get("bestBid")) or _px(_first(book.get("bids")))
    ask = (
        _px(book.get("bestAsk"))
        or _px(book.get("longQuote"))
        or _px(_first(book.get("offers")))
        or _px(_first(book.get("asks")))
    )
    return bid, ask


def best_contract_ask(slug: str, side: str, *, host: str = POLYMARKET_HOST) -> float | None:
    """Public BBO. YES uses bestAsk/offers; NO uses shortQuote or 1 - best bid."""
    bid, ask = market_bbo(slug, host=host)
    side_u = str(side or "yes").upper()
    if side_u == "NO":
        if bid is not None:
            return round(1.0 - bid, 2)
        return None
    return ask


def best_contract_bid(slug: str, side: str, *, host: str = POLYMARKET_HOST) -> float | None:
    """Exit price for a long. YES uses bestBid; NO uses 1 - bestAsk."""
    bid, ask = market_bbo(slug, host=host)
    side_u = str(side or "yes").upper()
    if side_u == "NO":
        if ask is not None:
            return round(1.0 - ask, 2)
        return None
    return bid


def retrieve_event_by_slug(slug: str, *, host: str = POLYMARKET_HOST) -> dict[str, Any] | None:
    """`PolymarketUS().events.retrieve_by_slug(slug)` when polymarket-us is installed."""
    slug = str(slug or "").strip().strip("/")
    if not slug:
        return None
    try:
        from polymarket_us import PolymarketUS
    except ImportError:
        PolymarketUS = None  # type: ignore[misc, assignment]
    if PolymarketUS is not None:
        client = PolymarketUS()
        try:
            event = unwrap_event(client.events.retrieve_by_slug(slug))
            if event:
                return event
        except Exception:
            pass
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()
    url = f"{host}/v1/events/slug/{urllib.parse.quote(slug, safe='')}"
    try:
        payload = _http_get_json(url)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, urllib.error.HTTPError):
        return None
    return unwrap_event(payload)

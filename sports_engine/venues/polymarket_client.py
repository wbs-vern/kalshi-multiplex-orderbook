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
        value = value.get("price") or value.get("px") or value.get("value")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number > 1.0:
        number = number / 100.0
    if 0.01 <= number <= 0.99:
        return number
    return None


def best_contract_ask(slug: str, side: str, *, host: str = POLYMARKET_HOST) -> float | None:
    """Public BBO. YES uses best ask; NO uses 1 - best YES bid when no NO book."""
    slug = str(slug or "").strip().strip("/")
    if not slug:
        return None
    quoted = urllib.parse.quote(slug, safe="")
    payload = None
    for path in (f"/v1/markets/{quoted}/book", f"/v1/markets/slug/{quoted}/book"):
        try:
            payload = _http_get_json(f"{host.rstrip('/')}{path}", timeout_s=8.0)
            break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, urllib.error.HTTPError):
            continue
    if not isinstance(payload, dict):
        return None
    book = payload.get("book") if isinstance(payload.get("book"), dict) else payload
    yes = book.get("yes") if isinstance(book.get("yes"), dict) else book
    asks = yes.get("asks") or book.get("asks") or []
    bids = yes.get("bids") or book.get("bids") or []
    side_u = str(side or "yes").upper()
    if side_u == "NO":
        no_book = book.get("no") if isinstance(book.get("no"), dict) else {}
        no_asks = no_book.get("asks") if isinstance(no_book, dict) else None
        if no_asks:
            return _px(no_asks[0])
        bid = _px(bids[0]) if bids else None
        return round(1.0 - bid, 2) if bid is not None else None
    if asks:
        return _px(asks[0])
    return None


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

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

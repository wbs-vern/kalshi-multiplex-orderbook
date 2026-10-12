"""Polymarket US API keys. Catalog stays public; this is for account/trading hosts.

Resolution order (first hit wins per field):
  1. Explicit caller overrides
  2. Process env: POLYMARKET_KEY_ID / POLYMARKET_SECRET_KEY
     (or POLYMARKET_KEY_ID_FILE / POLYMARKET_SECRET_KEY_FILE)
  3. ~/.config/kalshi-multiplex-orderbook/polymarket-key-id.txt
     ~/.config/kalshi-multiplex-orderbook/polymarket-secret-key.txt

Never print or log the secret. Signing follows docs.polymarket.us:
timestamp + METHOD + path, Ed25519, first 32 bytes of base64-decoded secret.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

DEFAULT_CONFIG_DIRNAME = "kalshi-multiplex-orderbook"


def default_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg).expanduser() / DEFAULT_CONFIG_DIRNAME
    return Path.home() / ".config" / DEFAULT_CONFIG_DIRNAME


def key_id_hint(api_key_id: str) -> str:
    text = str(api_key_id or "")
    if len(text) <= 12:
        return "set"
    return f"{text[:8]}...{text[-4:]}"

KEY_ID_ENV = "POLYMARKET_KEY_ID"
SECRET_ENV = "POLYMARKET_SECRET_KEY"
KEY_ID_FILE_ENV = "POLYMARKET_KEY_ID_FILE"
SECRET_FILE_ENV = "POLYMARKET_SECRET_KEY_FILE"
KEY_ID_FILENAME = "polymarket-key-id.txt"
SECRET_FILENAME = "polymarket-secret-key.txt"
POLYMARKET_API_HOST = "https://api.polymarket.us"
BALANCES_PATH = "/v1/account/balances"
ORDERS_PATH = "/v1/orders"
BRUTE_FORCE_USD = 0.97


@dataclass
class ResolvedPolymarketAuth:
    key_id: str
    secret_key: str
    key_id_source: str
    secret_source: str
    config_dir: str

    @property
    def key_id_hint(self) -> str:
        return key_id_hint(self.key_id)


def config_key_id_file(*, config_dir: Path | None = None) -> Path:
    return (config_dir or default_config_dir()) / KEY_ID_FILENAME


def config_secret_file(*, config_dir: Path | None = None) -> Path:
    return (config_dir or default_config_dir()) / SECRET_FILENAME


def _read_first_line(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped
    return text.strip()


def _lookup_env(name: str, environ: Mapping[str, str]) -> str:
    return str(environ.get(name) or "").strip()


def resolve_polymarket_auth(
    *,
    key_id: str | None = None,
    secret_key: str | None = None,
    key_id_file: str | os.PathLike[str] | None = None,
    secret_file: str | os.PathLike[str] | None = None,
    config_dir: str | os.PathLike[str] | None = None,
    environ: Mapping[str, str] | None = None,
    required: bool = True,
) -> ResolvedPolymarketAuth | None:
    """Resolve Polymarket US key id + secret. Never prints the secret."""
    env_map: Mapping[str, str] = environ if environ is not None else os.environ
    root = Path(config_dir).expanduser() if config_dir else default_config_dir()

    resolved_id = str(key_id or "").strip()
    id_source = "cli:key-id" if resolved_id else ""
    if not resolved_id:
        resolved_id = _lookup_env(KEY_ID_ENV, env_map)
        if resolved_id:
            id_source = f"env:{KEY_ID_ENV}"
    if not resolved_id:
        path = Path(str(key_id_file)).expanduser() if key_id_file else None
        src = "cli:key-id-file"
        if path is None:
            file_env = _lookup_env(KEY_ID_FILE_ENV, env_map)
            if file_env:
                path = Path(file_env).expanduser()
                src = f"env:{KEY_ID_FILE_ENV}"
        if path is None:
            path = config_key_id_file(config_dir=root)
            src = f"config-file:{KEY_ID_FILENAME}"
        if path.is_file():
            resolved_id = _read_first_line(path)
            if resolved_id:
                id_source = src

    resolved_secret = str(secret_key or "").strip()
    secret_source = "cli:secret" if resolved_secret else ""
    if not resolved_secret:
        resolved_secret = _lookup_env(SECRET_ENV, env_map)
        if resolved_secret:
            secret_source = f"env:{SECRET_ENV}"
    if not resolved_secret:
        path = Path(str(secret_file)).expanduser() if secret_file else None
        src = "cli:secret-file"
        if path is None:
            file_env = _lookup_env(SECRET_FILE_ENV, env_map)
            if file_env:
                path = Path(file_env).expanduser()
                src = f"env:{SECRET_FILE_ENV}"
        if path is None:
            path = config_secret_file(config_dir=root)
            src = f"config-file:{SECRET_FILENAME}"
        if path.is_file():
            resolved_secret = _read_first_line(path)
            if resolved_secret:
                secret_source = src

    missing: list[str] = []
    if not resolved_id:
        missing.append(
            f"key id ({KEY_ID_ENV} or {config_key_id_file(config_dir=root)})"
        )
    if not resolved_secret:
        missing.append(
            f"secret ({SECRET_ENV} or {config_secret_file(config_dir=root)})"
        )
    if missing:
        if not required:
            return None
        raise RuntimeError(
            "Missing Polymarket US auth. Looked in process env and "
            f"{root}. " + " | ".join(missing)
        )

    return ResolvedPolymarketAuth(
        key_id=resolved_id,
        secret_key=resolved_secret,
        key_id_source=id_source,
        secret_source=secret_source,
        config_dir=str(root),
    )


def _ed25519_private_key(secret_key: str) -> Ed25519PrivateKey:
    raw = base64.b64decode(secret_key)
    if len(raw) < 32:
        raise RuntimeError("Polymarket secret key is too short (need 32 bytes after base64)")
    return Ed25519PrivateKey.from_private_bytes(raw[:32])


def auth_headers(auth: ResolvedPolymarketAuth, method: str, path: str) -> dict[str, str]:
    timestamp = str(int(time.time() * 1000))
    signed_path = str(path).split("?", 1)[0]
    message = f"{timestamp}{method.upper()}{signed_path}"
    signature = base64.b64encode(
        _ed25519_private_key(auth.secret_key).sign(message.encode("utf-8"))
    ).decode("ascii")
    return {
        "X-PM-Access-Key": auth.key_id,
        "X-PM-Timestamp": timestamp,
        "X-PM-Signature": signature,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def signed_json_request(
    auth: ResolvedPolymarketAuth,
    *,
    method: str,
    path: str,
    host: str = POLYMARKET_API_HOST,
    timeout_s: float = 15.0,
    body: dict[str, Any] | None = None,
) -> Any:
    """Authenticated JSON call to api.polymarket.us. Never logs the secret."""
    url = str(host).rstrip("/") + path
    headers = auth_headers(auth, method, path)
    payload = None if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code} {path}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as extra:
        raise RuntimeError(f"{path}: {extra}") from extra


def clamp_yes_price(value: float) -> float:
    return min(0.99, max(0.01, round(float(value), 2)))


def order_payload(
    *,
    market_slug: str,
    side: str,
    quantity: int,
    contract_price: float,
    tif: str = "TIME_IN_FORCE_IMMEDIATE_OR_CANCEL",
) -> dict[str, Any]:
    """Limit BUY for YES or NO. price.value is always the YES/long price."""
    side_u = str(side or "yes").strip().upper()
    qty = max(1, int(quantity))
    want = clamp_yes_price(contract_price)
    if side_u == "NO":
        intent = "ORDER_INTENT_BUY_SHORT"
        yes_price = clamp_yes_price(1.0 - want)
    else:
        intent = "ORDER_INTENT_BUY_LONG"
        yes_price = want
    return {
        "marketSlug": str(market_slug),
        "type": "ORDER_TYPE_LIMIT",
        "price": {"value": f"{yes_price:.2f}", "currency": "USD"},
        "quantity": qty,
        "tif": tif,
        "intent": intent,
        "manualOrderIndicator": "MANUAL_ORDER_INDICATOR_MANUAL",
        "synchronousExecution": True,
        "maxBlockTime": "5",
    }


def create_order(
    auth: ResolvedPolymarketAuth,
    *,
    market_slug: str,
    side: str,
    quantity: int,
    contract_price: float,
    host: str = POLYMARKET_API_HOST,
) -> Any:
    body = order_payload(
        market_slug=market_slug,
        side=side,
        quantity=quantity,
        contract_price=contract_price,
    )
    return signed_json_request(
        auth, method="POST", path=ORDERS_PATH, host=host, body=body
    )


def _order_blob(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict) and isinstance(raw.get("order"), dict):
        return raw["order"]
    return raw if isinstance(raw, dict) else {}


def _qty(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _amount_usd(value: Any) -> float | None:
    if isinstance(value, dict):
        value = value.get("value")
    return _qty(value)


def format_poly_fill(raw: Any, want_qty: int) -> str:
    order = _order_blob(raw)
    filled = _qty(order.get("cumQuantity") if order else None)
    if filled is None and order:
        filled = _qty(order.get("filledQuantity") or order.get("filled"))
    state = str((order or {}).get("state") or "").replace("ORDER_STATE_", "").lower()
    execs = raw.get("executions") if isinstance(raw, dict) else None
    if isinstance(execs, list):
        total = 0.0
        saw_fill = False
        for ex in execs:
            if not isinstance(ex, dict):
                continue
            typ = str(ex.get("type") or "")
            nested = ex.get("order") if isinstance(ex.get("order"), dict) else {}
            if nested:
                if not state:
                    state = str(nested.get("state") or "").replace("ORDER_STATE_", "").lower()
                if filled is None:
                    filled = _qty(nested.get("cumQuantity"))
            if "FILL" in typ.upper():
                sh = _qty(ex.get("lastShares"))
                if sh is not None:
                    total += sh
                    saw_fill = True
                if "PARTIAL" not in typ.upper():
                    state = state or "filled"
            elif "CANCEL" in typ.upper():
                state = state or "canceled"
        if filled is None and saw_fill:
            filled = total
    qty = _qty((order or {}).get("quantity"))
    if qty is None:
        qty = float(want_qty)

    def fmt(n: float) -> str:
        return str(int(n)) if n == int(n) else str(n)

    if filled is None:
        return f" {state}".rstrip() if state else " filled=?"
    bit = f" filled={fmt(filled)}/{fmt(qty)}"
    if state:
        bit += f" {state}"
    return bit


def get_order(
    auth: ResolvedPolymarketAuth,
    order_id: str,
    *,
    host: str = POLYMARKET_API_HOST,
    retries: int = 1,
) -> Any:
    """GET /v1/order/{id}. One short retry if the match is still pending."""
    oid = str(order_id or "").strip()
    if not oid:
        return {}
    path = f"/v1/order/{urllib.parse.quote(oid, safe='')}"
    last: Any = {}
    pending = {"", "ORDER_STATE_PENDING_NEW", "ORDER_STATE_PENDING_RISK"}
    for i in range(max(0, int(retries)) + 1):
        last = signed_json_request(auth, method="GET", path=path, host=host)
        order = _order_blob(last)
        state = str(order.get("state") or "")
        cum = order.get("cumQuantity")
        filled = False
        try:
            filled = float(cum) > 0
        except (TypeError, ValueError):
            pass
        if state not in pending or filled:
            return last
        if i < retries:
            time.sleep(0.35)
    return last


POSITIONS_PATH = "/v1/portfolio/positions"


def get_portfolio_positions(
    auth: ResolvedPolymarketAuth,
    *,
    market: str | None = None,
    limit: int = 100,
    cursor: str = "",
    host: str = POLYMARKET_API_HOST,
) -> Any:
    """GET /v1/portfolio/positions. Optional market slug filter."""
    qs: list[str] = [f"limit={max(1, int(limit))}"]
    if market:
        qs.append("market=" + urllib.parse.quote(str(market), safe=""))
    if cursor:
        qs.append("cursor=" + urllib.parse.quote(str(cursor), safe=""))
    path = POSITIONS_PATH + "?" + "&".join(qs)
    return signed_json_request(auth, method="GET", path=path, host=host)


def parse_poly_positions(raw: Any) -> dict[str, dict[str, Any]]:
    """Map SLUG -> {net, title} from GET /v1/portfolio/positions."""
    blob = raw if isinstance(raw, dict) else {}
    positions = blob.get("positions")
    pairs: list[tuple[str, dict[str, Any]]] = []
    if isinstance(positions, dict):
        for slug, pos in positions.items():
            if isinstance(pos, dict):
                pairs.append((str(slug), pos))
    elif isinstance(positions, list):
        for pos in positions:
            if not isinstance(pos, dict):
                continue
            meta = pos.get("marketMetadata") if isinstance(pos.get("marketMetadata"), dict) else {}
            slug = str(meta.get("slug") or pos.get("marketSlug") or pos.get("symbol") or "")
            if slug:
                pairs.append((slug, pos))
    out: dict[str, dict[str, Any]] = {}
    for slug, pos in pairs:
        net = _qty(pos.get("netPositionDecimal"))
        if net is None:
            net = _qty(pos.get("netPosition"))
        if net is None or int(round(net)) == 0:
            continue
        qty = abs(int(round(net)))
        meta = pos.get("marketMetadata") if isinstance(pos.get("marketMetadata"), dict) else {}
        title = str(meta.get("title") or pos.get("title") or "")
        paid = _amount_usd(pos.get("cost"))
        avg_cents = None
        if paid is not None and qty > 0:
            avg_cents = int(round(float(paid) / qty * 100.0))
        now_cents = None
        cash = _amount_usd(pos.get("cashValue"))
        if paid is not None and cash is not None and qty > 0:
            now_cents = int(round((float(paid) + float(cash)) / qty * 100.0))
        out[slug.upper()] = {
            "net": int(round(net)),
            "title": title,
            "slug": slug,
            "paid_dollars": paid,
            "avg_cents": avg_cents,
            "now_cents": now_cents,
            "source": "polymarket",
        }
    return out


def list_poly_positions(
    auth: ResolvedPolymarketAuth,
    *,
    host: str = POLYMARKET_API_HOST,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    cursor = ""
    for _ in range(10):
        raw = get_portfolio_positions(auth, limit=100, cursor=cursor, host=host)
        out.update(parse_poly_positions(raw))
        if not isinstance(raw, dict):
            break
        if raw.get("eof") or not raw.get("nextCursor"):
            break
        cursor = str(raw.get("nextCursor") or "")
        if not cursor:
            break
    return out


def get_account_balances(
    auth: ResolvedPolymarketAuth | None = None,
    *,
    host: str = POLYMARKET_API_HOST,
) -> Any:
    """GET /v1/account/balances. Prefer official SDK when installed."""
    creds = auth or resolve_polymarket_auth()
    try:
        from polymarket_us import PolymarketUS
    except ImportError:
        PolymarketUS = None  # type: ignore[misc, assignment]
    if PolymarketUS is not None:
        client = PolymarketUS(key_id=creds.key_id, secret_key=creds.secret_key)
        try:
            account = getattr(client, "account", None)
            balances = getattr(account, "balances", None) if account is not None else None
            if callable(balances):
                return balances()
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()
    return signed_json_request(creds, method="GET", path=BALANCES_PATH, host=host)

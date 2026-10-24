"""Load mention words, keep the CLI WebSocket books, and submit BUY YES."""

from __future__ import annotations

import re
import sys
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch

from command_deck.sports import SportsError, validate_game_id

REPO = Path(__file__).resolve().parent.parent
AUTO_FINISH_YES_AT_CENTS = 99
AUTO_FINISH_NO_AT_CENTS = 1


def _ensure_repo_path() -> None:
    root = str(REPO)
    if root not in sys.path:
        sys.path.insert(0, root)


def next_letters(words: list[str], prefix: str) -> list[str]:
    needle = str(prefix or "").lower()
    seen: set[str] = set()
    out: list[str] = []
    for word in words:
        text = str(word or "")
        if not text.lower().startswith(needle):
            continue
        if len(text) <= len(needle):
            continue
        ch = text[len(needle)].upper()
        if not ch.isalnum() or ch in seen:
            continue
        seen.add(ch)
        out.append(ch)
    return sorted(out)


def filter_words(words: list[str], prefix: str) -> list[str]:
    needle = str(prefix or "").lower()
    if not needle:
        return list(words)
    return [w for w in words if str(w).lower().startswith(needle)]


_TIMES_RE = re.compile(
    r"\(\s*(?P<count>\d+)\s*\+\s*times?\s*\)?\s*$",
    flags=re.IGNORECASE,
)


def repeat_need(word: str) -> int:
    """Required hits for 'Trump (5+ times)'; 1 otherwise."""
    match = _TIMES_RE.search(str(word or "").strip())
    if not match:
        return 1
    need = int(match.group("count"))
    return need if need >= 2 else 1


def _parse_trader_argv(argv: list[str]):
    _ensure_repo_path()
    from kalshi_broadcast_word_trader import parse_args

    with patch.object(sys, "argv", argv):
        return parse_args()


def _plain_book_line(quote: dict, args) -> str:
    _ensure_repo_path()
    from kalshi_broadcast_word_trader import (
        format_book_price,
        quote_prob_summary,
    )

    prob = quote_prob_summary(quote, include_spread=False)
    yes = (
        "YES bid="
        + format_book_price(quote.get("yes_bid_cents"), quote.get("yes_bid_qty"))
        + " ask="
        + format_book_price(quote.get("yes_ask_cents"), quote.get("yes_ask_qty"))
    )
    no = (
        "NO bid="
        + format_book_price(quote.get("no_bid_cents"), quote.get("no_bid_qty"))
        + " ask="
        + format_book_price(quote.get("no_ask_cents"), quote.get("no_ask_qty"))
    )
    src = str(quote.get("price_source") or "?")
    age = quote.get("ws_age_ms")
    extra = src if age is None else f"{src} {age}ms"
    return f"{prob} | {yes} | {no} | {extra}"


class WordSession:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.event_id: str | None = None
        self.rows: list[dict[str, str]] = []
        self.markets: dict[str, dict] = {}
        self.args: Any = None
        self.manager: Any = None
        self.ws_ready = 0
        self.ws_total = 0
        self.ws_error = ""
        self.auth_line = ""
        self.heard_tickers: set[str] = set()
        self.finished_tickers: set[str] = set()
        self.disqualified_tickers: set[str] = set()
        self.last_quotes: dict[str, dict] = {}

    def stop(self) -> None:
        with self.lock:
            manager = self.manager
            args = self.args
            self.manager = None
            self.event_id = None
            self.rows = []
            self.markets = {}
            self.args = None
            self.ws_ready = 0
            self.ws_total = 0
            self.ws_error = ""
            self.auth_line = ""
            self.heard_tickers = set()
            self.finished_tickers = set()
            self.disqualified_tickers = set()
            self.last_quotes = {}
            if args is not None:
                setattr(args, "_orderbook_manager", None)
        if manager is not None:
            try:
                manager.stop()
            except Exception:
                pass

    def open(self, event_id: str, *, force: bool = False) -> list[dict[str, str]]:
        name = validate_game_id(event_id)
        with self.lock:
            if not force and self.event_id == name and self.rows:
                return list(self.rows)
            keep_heard = set(self.heard_tickers) if force and self.event_id == name else set()
            keep_finished = set(self.finished_tickers) if force and self.event_id == name else set()
            keep_disqualified = (
                set(self.disqualified_tickers) if force and self.event_id == name else set()
            )
        self.stop()
        _ensure_repo_path()
        from kalshi_broadcast_word_trader import (
            SeriesOrderbookManager,
            WebSocketFreshnessStats,
            load_current_markets,
            load_ws_private_key,
            market_word,
            repeated_times_trigger_aliases,
            resolve_auth_settings,
            setup_runtime_api_helpers,
            wait_for_ws_snapshots,
        )

        from command_deck.mode import kalshi_env_flag

        args = _parse_trader_argv(
            [
                "kalshi_broadcast_word_trader.py",
                name,
                kalshi_env_flag(),
                "--ws-wait-seconds",
                "8",
                "--no-defer-log-writes",
            ]
        )
        setup_runtime_api_helpers(args)
        for path_name in ("log_file", "api_log_file"):
            raw = getattr(args, path_name, None)
            if raw:
                Path(str(raw)).expanduser().parent.mkdir(parents=True, exist_ok=True)
        try:
            resolve_auth_settings(args)
        except SystemExit as exc:
            raise SportsError(str(exc) or "Kalshi auth failed") from exc
        auth_line = (
            f"{args.kalshi_env} "
            f"{getattr(args, '_auth_config_dir', '')} "
            f"key={getattr(args, '_auth_api_key_hint', '?')} "
            f"src={getattr(args, '_auth_api_key_env', '?')}"
        ).strip()
        try:
            markets = load_current_markets(None, args)
        except SystemExit as exc:
            # CLI exits on an empty ticker filter; the pad must 400, not crash uvicorn.
            raise SportsError(str(exc) or "no active markets") from exc
        except Exception as exc:  # noqa: BLE001
            raise SportsError(f"word dump failed: {exc}") from exc

        rows: list[dict[str, str]] = []
        by_ticker: dict[str, dict] = {}
        seen: set[str] = set()
        for market in markets:
            word = str(market_word(market) or "").strip()
            ticker = str(market.get("ticker") or "").strip()
            key = ticker.upper()
            if not word or not key or key in seen:
                continue
            seen.add(key)
            aliases = repeated_times_trigger_aliases(market)
            need = max((n for _alias, n in aliases), default=repeat_need(word))
            rows.append({"word": word, "ticker": ticker, "need": int(need)})
            by_ticker[key] = market
        rows.sort(key=lambda row: row["word"].lower())
        for row in rows:
            key = str(row.get("ticker") or "").upper()
            if key in keep_disqualified:
                row["gone"] = True
                row["reason"] = "disqualify"
            elif key in keep_heard:
                row["gone"] = True
                row["reason"] = "heard"
            elif key in keep_finished:
                row["gone"] = True
                row["reason"] = "finished"

        ws_error = ""
        ws_ready = 0
        tickers = [
            row["ticker"].upper()
            for row in rows
            if not row.get("gone")
        ]
        manager = None
        args._orderbook_manager = None
        args._ws_market_tickers = tickers
        args._ws_freshness_stats = WebSocketFreshnessStats()
        if tickers and SeriesOrderbookManager is not None and load_ws_private_key is not None:
            try:
                ws_private_key = load_ws_private_key(args._auth_private_key_file)
                manager = SeriesOrderbookManager.from_market_tickers(
                    tickers,
                    ws_url=args.ws_url,
                    api_key_id=args._auth_api_key_id,
                    private_key=ws_private_key,
                    log_raw=False,
                    update_queue_size=int(getattr(args, "ws_update_queue_size", 4096) or 4096),
                )
                args._orderbook_manager = manager
                manager.start()
                ws_ready = wait_for_ws_snapshots(
                    manager, tickers, float(getattr(args, "ws_wait_seconds", 8.0) or 8.0)
                )
            except Exception as exc:  # noqa: BLE001
                ws_error = str(exc)
                manager = None
                args._orderbook_manager = None
        elif SeriesOrderbookManager is None:
            ws_error = "kx_orderbooks not installed"

        with self.lock:
            self.event_id = name
            self.rows = rows
            self.markets = by_ticker
            self.args = args
            self.manager = manager
            self.ws_ready = int(ws_ready)
            self.ws_total = len(tickers)
            self.ws_error = ws_error
            self.auth_line = auth_line
            self.heard_tickers = keep_heard
            self.finished_tickers = keep_finished
            self.disqualified_tickers = keep_disqualified
        return list(rows)

    def _refresh_ws_ready(self, args) -> int:
        manager = getattr(args, "_orderbook_manager", None)
        tickers = getattr(args, "_ws_market_tickers", None) or []
        if manager is None:
            return 0
        ready = 0
        for ticker in tickers:
            view = manager.get_view(ticker)
            if view is not None and getattr(view, "ready", False):
                ready += 1
        self.ws_ready = ready
        return ready

    def drop_ticker(self, ticker: str, reason: str) -> dict[str, str] | None:
        key = str(ticker or "").strip().upper()
        if not key:
            return None
        with self.lock:
            row = next((item for item in self.rows if str(item.get("ticker") or "").upper() == key), None)
            if row is None:
                return None
            if row.get("gone"):
                return None
            row["gone"] = True
            row["reason"] = str(reason or "finished")
            if reason == "heard":
                self.heard_tickers.add(key)
            elif reason == "disqualify":
                self.disqualified_tickers.add(key)
            else:
                self.finished_tickers.add(key)
            return dict(row)

    @staticmethod
    def _cents(raw: object) -> int | None:
        if isinstance(raw, bool) or raw is None:
            return None
        if isinstance(raw, (int, float)):
            return int(round(raw))
        return None

    def remaining_rows(self) -> list[dict[str, str]]:
        with self.lock:
            quotes = dict(self.last_quotes)
            rows = [dict(row) for row in self.rows]
            heard = set(self.heard_tickers)
            finished = set(self.finished_tickers)
            disqualified = set(self.disqualified_tickers)
        for row in rows:
            key = str(row.get("ticker") or "").upper()
            quote = quotes.get(key) or {}
            bid = self._cents(quote.get("yes_bid_cents"))
            ask = self._cents(quote.get("yes_ask_cents"))
            if bid is not None:
                row["yes_bid"] = bid
            if ask is not None:
                row["yes_ask"] = ask
            if key in disqualified:
                row["gone"] = True
                row["reason"] = str(row.get("reason") or "disqualify")
            elif key in heard:
                row["gone"] = True
                row["reason"] = str(row.get("reason") or "heard")
            elif key in finished:
                row["gone"] = True
                row["reason"] = str(row.get("reason") or "finished")
        return rows

    def end_preview(self) -> dict[str, Any]:
        """CLI END: remaining NOs only. Skip heard / disqualified / 99c YES."""
        self.prune_finished()
        _ensure_repo_path()
        from kalshi_broadcast_word_trader import (
            end_no_queue_sort_key,
            market_word,
            should_queue_end_no_order,
        )

        with self.lock:
            args = self.args
            markets = list(self.markets.items())
            heard = set(self.heard_tickers)
            finished = set(self.finished_tickers)
            disqualified = set(self.disqualified_tickers)
        if args is None:
            raise SportsError("pick a mention market first")

        candidates: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for index, (key, market) in enumerate(markets):
            word = str(market_word(market) or key)
            if key in disqualified:
                skipped.append({"word": word, "ticker": key, "reason": "disqualified"})
                continue
            if key in heard:
                skipped.append({"word": word, "ticker": key, "reason": "heard"})
                continue
            if key in finished:
                skipped.append({"word": word, "ticker": key, "reason": "finished"})
                continue
            should_queue, reason, quote, yes_guard = should_queue_end_no_order(args, market)
            if not should_queue:
                if reason == "finished_yes_high":
                    self.drop_ticker(key, "yes_99")
                skipped.append({"word": word, "ticker": key, "reason": reason})
                continue
            no_ask = None
            if isinstance(quote, dict):
                raw = quote.get("no_ask_cents")
                if isinstance(raw, bool):
                    raw = None
                if isinstance(raw, (int, float)):
                    no_ask = int(round(raw))
            candidates.append(
                {
                    "index": index,
                    "word": word,
                    "ticker": key,
                    "market": market,
                    "quote": quote,
                    "yes_guard": yes_guard,
                    "no_ask": no_ask,
                    "reason": reason,
                }
            )
        order_mode = str(getattr(args, "end_no_order", "no-ask-low") or "no-ask-low")
        candidates.sort(key=lambda item: end_no_queue_sort_key(item, order_mode))
        public = [
            {
                "word": item["word"],
                "ticker": item["ticker"],
                "no_ask": item.get("no_ask"),
                "yes_cents": item.get("yes_guard"),
            }
            for item in candidates
        ]
        return {
            "candidates": public,
            "_markets": candidates,
            "skipped": skipped,
            "count": len(public),
            "words": self.remaining_rows(),
        }

    def sweep_nos(
        self,
        *,
        live: bool = False,
        count_no: int = 1,
        slippage_no: int = 60,
    ) -> dict[str, Any]:
        _ensure_repo_path()
        from kalshi_broadcast_word_trader import (
            flush_deferred_logs,
            make_client,
            place_order_for_market,
        )

        preview = self.end_preview()
        with self.lock:
            args = self.args
        if args is None:
            raise SportsError("pick a mention market first")
        count = max(1, min(1000, int(count_no)))
        slip = max(0, min(99, int(slippage_no)))
        args.live = bool(live)
        args.brute_force = False
        args.brute_price = None
        args.count = count
        args.count_no = count
        args.slippage_cents = slip
        args.slippage_no_cents = slip
        client = None
        if live:
            client = make_client(
                args._auth_api_key_id,
                args._auth_private_key_file,
                rest_host=args.api_host,
            )
        orders: list[dict[str, Any]] = []
        for item in preview.get("_markets") or []:
            market = item["market"]
            ticker = str(item.get("ticker") or "")
            ok, status, details = place_order_for_market(
                client=client,
                args=args,
                market=market,
                side="no",
                action="command-deck-end-no",
                trigger="command-deck-sweep-nos",
                trade_action="buy",
                count_override=count,
            )
            self.drop_ticker(ticker, "end_no")
            orders.append(
                {
                    "ok": bool(ok),
                    "word": item.get("word"),
                    "ticker": ticker,
                    "status": str(status or ""),
                    "filled_count": details.get("filled_count") if isinstance(details, dict) else None,
                }
            )
        flush_deferred_logs(args, reason="command-deck-end-no")
        queued = len(orders)
        skipped = preview.get("skipped") or []
        return {
            "ok": True,
            "live": bool(live),
            "count": count,
            "queued": queued,
            "skipped": skipped,
            "orders": orders,
            "removed": queued,
            "words": self.remaining_rows(),
            "status": (
                f"SWEEP NOS queued BUY NO x{count} for {queued}; "
                f"skipped={len(skipped)}"
            ),
        }

    @staticmethod
    def _yes_high_cents(quote: dict) -> int | None:
        from kalshi_broadcast_word_trader import quote_yes_guard_cents

        vals: list[int] = []
        guard = quote_yes_guard_cents(quote)
        if guard is not None:
            vals.append(int(guard))
        for key in ("yes_ask_cents", "yes_bid_cents", "mid_yes_cents"):
            raw = quote.get(key)
            if isinstance(raw, bool):
                continue
            if isinstance(raw, (int, float)):
                vals.append(int(round(raw)))
        return max(vals) if vals else None

    def prune_finished(
        self,
        yes_at_cents: int = AUTO_FINISH_YES_AT_CENTS,
        no_at_cents: int = AUTO_FINISH_NO_AT_CENTS,
    ) -> list[dict[str, object]]:
        """Drop YES>=99c and YES<=1c (NO finished), same as CLI auto-finish."""
        with self.lock:
            args = self.args
            markets = list(self.markets.items())
            skip = self.heard_tickers | self.finished_tickers | self.disqualified_tickers
        if args is None:
            return []
        from kalshi_broadcast_word_trader import (
            latest_quote_for_market,
            quote_yes_low_finish_cents,
        )

        dropped: list[dict[str, object]] = []
        quotes: dict[str, dict] = {}
        for key, market in markets:
            if key in skip:
                continue
            try:
                quote = latest_quote_for_market(args, market)
            except Exception:
                continue
            quotes[key] = quote if isinstance(quote, dict) else {}
            yes_high = self._yes_high_cents(quotes[key])
            yes_low = quote_yes_low_finish_cents(quotes[key])
            reason = ""
            yes_cents: int | None = None
            if yes_high is not None and int(yes_high) >= int(yes_at_cents):
                reason = "yes_99"
                yes_cents = int(yes_high)
            elif yes_low is not None and int(yes_low) <= int(no_at_cents):
                reason = "no_1"
                yes_cents = int(yes_low)
            if not reason:
                continue
            row = self.drop_ticker(key, reason)
            if row:
                dropped.append({**row, "reason": reason, "yes_cents": yes_cents})
        with self.lock:
            self.last_quotes = quotes
        return dropped

    def prune_finished_yes(self, at_cents: int = AUTO_FINISH_YES_AT_CENTS) -> list[dict[str, object]]:
        return self.prune_finished(yes_at_cents=at_cents)

    def quote(self, ticker: str) -> dict[str, Any]:
        _ensure_repo_path()
        from kalshi_broadcast_word_trader import latest_quote_for_market, market_word

        with self.lock:
            market = self.markets.get(str(ticker or "").strip().upper())
            args = self.args
            ws_total = self.ws_total
            ws_error = self.ws_error
            auth_line = self.auth_line
        if market is None or args is None:
            raise SportsError("pick a mention market first")
        ws_ready = self._refresh_ws_ready(args)
        quote = latest_quote_for_market(args, market)
        word = str(market_word(market) or "")
        line = f"{word} [{market.get('ticker')}] | {_plain_book_line(quote, args)}"
        if auth_line:
            line += f" | {auth_line}"
        if ws_error:
            line += f" | ws_error={ws_error}"
        line += f" | WS {ws_ready}/{ws_total}"
        return {
            "word": word,
            "ticker": market.get("ticker"),
            "line": line,
            "quote": quote,
            "ws_ready": ws_ready,
            "ws_total": ws_total,
            "ws_error": ws_error,
            "auth": auth_line,
        }

    def buy_yes(
        self,
        ticker: str,
        *,
        live: bool = False,
        brute_force: bool = False,
        brute_price: int | None = None,
        count_yes: int = 1,
        slippage_yes: int = 60,
    ) -> dict[str, Any]:
        _ensure_repo_path()
        from kalshi_broadcast_word_trader import (
            flush_deferred_logs,
            make_client,
            market_word,
            place_order_for_market,
        )

        count = max(1, min(1000, int(count_yes)))
        slip = max(0, min(99, int(slippage_yes)))
        with self.lock:
            key = str(ticker or "").strip().upper()
            market = self.markets.get(key)
            args = self.args
            row = next((item for item in self.rows if str(item.get("ticker") or "").upper() == key), None)
            gone = bool(row and row.get("gone"))
        if market is None or args is None:
            raise SportsError("pick a mention market first")
        if gone:
            raise SportsError("word is already done")
        args.live = bool(live)
        args.brute_force = bool(brute_force) or brute_price is not None
        args.brute_price = int(brute_price) if brute_price is not None else None
        args.count = count
        args.count_yes = count
        args.slippage_cents = slip
        args.slippage_yes_cents = slip
        client = None
        if live:
            client = make_client(
                args._auth_api_key_id,
                args._auth_private_key_file,
                rest_host=args.api_host,
            )
        ok, status, details = place_order_for_market(
            client=client,
            args=args,
            market=market,
            side="yes",
            action="command-deck-yes",
            trigger="command-deck",
            trade_action="buy",
            count_override=count,
        )
        flush_deferred_logs(args, reason="command-deck-yes")
        filled = details.get("filled_count") if isinstance(details, dict) else None
        ticker = str(market.get("ticker") or "")
        try:
            quote = self.quote(ticker)
        except SportsError:
            quote = {}
        removed = self.drop_ticker(ticker, "heard")
        return {
            "ok": bool(ok),
            "live": bool(live),
            "word": str(market_word(market) or ""),
            "ticker": market.get("ticker"),
            "count": count,
            "brute_force": bool(brute_force),
            "status": str(status or ""),
            "filled_count": filled,
            "book": quote.get("line"),
            "removed": bool(removed),
            "words": self.remaining_rows(),
            "log_file": getattr(args, "log_file", None),
            "api_log_file": getattr(args, "api_log_file", None),
            "details": details if isinstance(details, dict) else {},
        }


SESSION = WordSession()


def load_event_words(event_id: str, *, force: bool = False) -> list[dict[str, str]]:
    return SESSION.open(event_id, force=force)


def reset_word_cache() -> None:
    SESSION.stop()


def buy_yes(
    event_id: str,
    ticker: str,
    *,
    live: bool = False,
    brute_force: bool = False,
    brute_price: int | None = None,
    count_yes: int = 1,
    slippage_yes: int = 60,
) -> dict[str, Any]:
    name = validate_game_id(event_id)
    if SESSION.event_id != name:
        SESSION.open(name)
    return SESSION.buy_yes(
        ticker,
        live=live,
        brute_force=brute_force,
        brute_price=brute_price,
        count_yes=count_yes,
        slippage_yes=slippage_yes,
    )


def disqualify(event_id: str, ticker: str) -> dict[str, Any]:
    name = validate_game_id(event_id)
    if SESSION.event_id != name:
        SESSION.open(name)
    row = SESSION.drop_ticker(ticker, "disqualify")
    if row is None:
        raise SportsError("word is not on the pad")
    return {
        "ok": True,
        "removed": True,
        "reason": "disqualify",
        "word": row.get("word") or "",
        "ticker": row.get("ticker") or ticker,
        "words": SESSION.remaining_rows(),
    }


def preview_end(event_id: str) -> dict[str, Any]:
    name = validate_game_id(event_id)
    if SESSION.event_id != name:
        SESSION.open(name)
    body = SESSION.end_preview()
    return {
        "ok": True,
        "count": body["count"],
        "candidates": body["candidates"],
        "skipped": body["skipped"],
        "words": body["words"],
    }


def sweep_nos(
    event_id: str,
    *,
    live: bool = False,
    count_no: int = 1,
    slippage_no: int = 60,
) -> dict[str, Any]:
    name = validate_game_id(event_id)
    if SESSION.event_id != name:
        SESSION.open(name)
    return SESSION.sweep_nos(live=live, count_no=count_no, slippage_no=slippage_no)

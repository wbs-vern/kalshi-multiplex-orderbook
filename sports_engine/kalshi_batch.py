"""Queue Kalshi BUYs, POST them together, then read STATUS from the list.

STATUS is the submit HTTP body. Do not poll fills.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Callable, Sequence

BATCH_WORKERS = 8
KALSHI_ORDER_PATH = "/trade-api/v2/portfolio/events/orders"


@dataclass
class KalshiPending:
    ticker: str
    side: str
    summary: str
    title: str
    count: int
    limit_cents: int | None
    v2: dict[str, Any] | None
    live: bool
    error: str = ""


def run_kalshi_batch(
    items: Sequence[KalshiPending],
    *,
    echo: Callable[[str], None],
    post: Callable[[KalshiPending], Any],
    finish_live: Callable[[KalshiPending, Any, BaseException | None], tuple[bool, str]],
    record_dry: Callable[[KalshiPending], None],
    workers: int = BATCH_WORKERS,
) -> list[tuple[KalshiPending, bool, str]]:
    """Echo every SUBMITTING, POST live legs in parallel, then echo STATUS in list order."""
    results: list[tuple[bool, str] | None] = [None] * len(items)
    post_at: list[int] = []
    for i, item in enumerate(items):
        if item.error:
            results[i] = (False, item.error)
            continue
        echo(f"ORDER SUBMITTING: {item.summary}")
        if not item.live or item.v2 is None:
            record_dry(item)
            results[i] = (True, item.summary + " (not submitted; memory-log)")
            continue
        post_at.append(i)

    def _post(idx: int) -> tuple[int, Any, BaseException | None]:
        try:
            return idx, post(items[idx]), None
        except Exception as extra:  # noqa: BLE001
            return idx, None, extra

    if post_at:
        n = max(1, min(int(workers or BATCH_WORKERS), len(post_at)))
        with ThreadPoolExecutor(max_workers=n) as pool:
            futs = [pool.submit(_post, i) for i in post_at]
            for fut in as_completed(futs):
                idx, info, err = fut.result()
                results[idx] = finish_live(items[idx], info, err)

    out: list[tuple[KalshiPending, bool, str]] = []
    for i, item in enumerate(items):
        got = results[i]
        if got is None:
            ok, status = False, f"ORDER FAIL {item.ticker}: no result"
        else:
            ok, status = got
        echo(f"ORDER STATUS: {status}")
        out.append((item, ok, status))
    return out

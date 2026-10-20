from __future__ import annotations

import asyncio
import platform
import socket
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.requests import Request

from command_deck.auth import (
    COOKIE,
    PUBLIC_PATHS,
    SESSION_S,
    auth_enabled,
    check_pin,
    https_on,
    sign_session,
    valid_session,
)
from command_deck.catalog import list_games, list_leagues, list_mentions
from command_deck.jobs import get_job
from command_deck.mode import (
    WORD,
    bid_refresh_default,
    brute_default,
    brute_price_default,
    count_no_default,
    count_yes_default,
    current_mode,
    event_default,
    include_letters_default,
    kalshi_env_default,
    live_enabled,
    live_only_default,
    slippage_no_default,
    slippage_yes_default,
)
from command_deck.session import SESSION as TERM
from command_deck.sports import (
    CommandResult,
    SPORTS_PROJECT,
    SportsError,
    browse_argv,
    dispatch_sports,
    parse_backends,
    slug_csv,
)
from command_deck.mention import (
    SESSION as WORDS,
    buy_yes,
    disqualify,
    filter_words,
    load_event_words,
    next_letters,
    preview_end,
    sweep_nos,
)
from command_deck.word import cmd_adv_path, word_argv

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_PROJECT = "system"
KNOWN_PROJECTS = {"system", SPORTS_PROJECT}


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_S,
        httponly=True,
        secure=https_on(),
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


async def auth_middleware(request: Request, call_next):
    if not auth_enabled() or request.url.path in PUBLIC_PATHS:
        return await call_next(request)
    if valid_session(request.cookies.get(COOKIE)):
        return await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path.startswith("/static/"):
        return JSONResponse({"detail": "login required"}, status_code=401)
    return RedirectResponse("/login", status_code=302)


app = FastAPI(title="CommandDeck", docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(auth_middleware)


class CommandRequest(BaseModel):
    project: str | None = Field(default=None, max_length=64)
    command: str = Field(min_length=1, max_length=160)


class CommandResponse(BaseModel):
    ok: bool
    output: str
    project: str
    command: str
    job_id: str | None = None


class StartRequest(BaseModel):
    game: str = Field(min_length=4, max_length=80)
    count: int = 10
    brute_force: bool = False
    slippage: int = 10
    backends: str = "kalshi,polymarket"


class WordStartRequest(BaseModel):
    market: str = Field(min_length=4, max_length=80)
    live: bool = False
    brute_force: bool = False
    brute_price: int | None = None
    count_yes: int = 1
    count_no: int = 1
    slippage_yes: int = 60
    slippage_no: int = 60


class WordBuyRequest(BaseModel):
    market: str = Field(min_length=4, max_length=80)
    ticker: str = Field(min_length=4, max_length=80)
    live: bool = False
    brute_force: bool = False
    brute_price: int | None = None
    count_yes: int = 1
    slippage_yes: int = 60


class WordDisqualifyRequest(BaseModel):
    market: str = Field(min_length=4, max_length=80)
    ticker: str = Field(min_length=4, max_length=80)


class WordSweepRequest(BaseModel):
    market: str = Field(min_length=4, max_length=80)
    live: bool = False
    count_no: int = 1
    slippage_no: int = 60
    confirm: bool = False


class LoginRequest(BaseModel):
    pin: str = Field(min_length=8, max_length=128)


def parse_command(project: str | None, command: str) -> tuple[str, str]:
    raw = " ".join(command.strip().split())
    if not raw:
        raise ValueError("empty command")
    if project and project.strip():
        return project.strip().lower(), raw.lower()
    lowered = raw.lower()
    if lowered in KNOWN_PROJECTS:
        return lowered, "help"
    parts = raw.split()
    if len(parts) >= 2 and parts[0].lower() in KNOWN_PROJECTS:
        return parts[0].lower(), " ".join(parts[1:]).lower()
    return DEFAULT_PROJECT, lowered


def handle_ping() -> str:
    return "pong"


def handle_status() -> str:
    return f"{socket.gethostname()} online\npython {platform.python_version()}"


def handle_time() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def handle_uptime() -> str:
    text = Path("/proc/uptime").read_text().split()[0]
    secs = int(float(text))
    hours, rem = divmod(secs, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"up {hours}h {minutes}m {seconds}s"


def handle_help() -> str:
    return (
        "allowlisted commands (not a shell)\n"
        "system: ping, status, time, uptime, help\n"
        "sports: help, status, cache <game-id>, list <game-id>, play <game-id> <shorthand>\n"
        "examples: sports cache kxnhlgame-26oct01flasj"
    )


SYSTEM_HANDLERS = {
    "ping": handle_ping,
    "status": handle_status,
    "time": handle_time,
    "uptime": handle_uptime,
    "help": handle_help,
}


@app.get("/api/health")
def health() -> dict[str, object]:
    return {"ok": True, "service": "command-deck", "mode": current_mode()}


@app.get("/api/meta")
def meta() -> dict[str, object]:
    mode = current_mode()
    return {
        "mode": mode,
        "venues": {
            "kalshi": True,
            "polymarket": mode != WORD,
        },
        "polymarketEnabled": mode != WORD,
        "live": live_enabled(),
        "live_only": live_only_default(),
        "kalshi_env": kalshi_env_default() or "prod",
        "brute_force": brute_default(),
        "brute_price": brute_price_default() or 97,
        "count_yes": count_yes_default(),
        "count_no": count_no_default(),
        "slippage_yes": slippage_yes_default(),
        "slippage_no": slippage_no_default(),
        "event": event_default(),
        "bid_refresh": bid_refresh_default(),
        "include_letters": include_letters_default(),
        "auth": auth_enabled(),
    }


@app.post("/api/command", response_model=CommandResponse)
def run_command(req: CommandRequest) -> CommandResponse:
    try:
        project, command = parse_command(req.project, req.command)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        result = dispatch(project, command)
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CommandResponse(
        ok=True,
        output=result.output,
        project=project,
        command=command,
        job_id=result.job_id,
    )


def dispatch(project: str, command: str) -> CommandResult:
    if project == "system":
        handler = SYSTEM_HANDLERS.get(command)
        if handler is None:
            raise HTTPException(status_code=400, detail="unknown command")
        return CommandResult(handler())
    if project == SPORTS_PROJECT:
        return dispatch_sports(command)
    raise HTTPException(status_code=400, detail="unknown command")


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, str | None]:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    return job.as_dict()


@app.get("/api/sports/leagues")
def sports_leagues() -> dict[str, object]:
    return {"leagues": list_leagues()}


@app.get("/api/sports/games")
def sports_games(league: str = "nhl", q: str = "") -> dict[str, object]:
    try:
        games = list_games(league, q)
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"league": league, "games": games}


def _empty_event(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "0 active" in text or "no active" in text or "no markets" in text


def _pad_payload(
    market: str,
    prefix: str,
    rows: list,
    dropped: list | None = None,
    *,
    empty: bool = False,
    detail: str = "",
) -> dict[str, object]:
    words = [row["word"] for row in rows]
    kept = filter_words(words, prefix)
    keep_set = {item.lower() for item in kept}
    filtered = [row for row in rows if row["word"].lower() in keep_set]
    return {
        "market": market.strip().lower(),
        "prefix": prefix,
        "letters": next_letters(words, prefix),
        "words": filtered,
        "count": len(filtered),
        "dropped": dropped or [],
        "empty": empty,
        "detail": detail,
        "ws_ready": WORDS.ws_ready,
        "ws_total": WORDS.ws_total,
        "ws_error": WORDS.ws_error,
        "auth": WORDS.auth_line,
    }


@app.get("/api/mentions/{market}/words")
def mention_words(market: str, prefix: str = "", refresh: bool = False) -> dict[str, object]:
    try:
        rows = load_event_words(market, force=refresh)
        if WORDS.args is not None:
            WORDS.prune_finished()
            rows = WORDS.remaining_rows()
    except SportsError as exc:
        if _empty_event(exc):
            return _pad_payload(market, prefix, [], empty=True, detail=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _pad_payload(market, prefix, rows)


@app.get("/api/mentions/{market}/prune")
def mention_prune(market: str, prefix: str = "") -> dict[str, object]:
    try:
        name = market.strip().lower()
        if WORDS.event_id != name:
            load_event_words(name)
        dropped = WORDS.prune_finished()
        rows = WORDS.remaining_rows()
    except SportsError as exc:
        if _empty_event(exc):
            return _pad_payload(market, prefix, [], empty=True, detail=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _pad_payload(market, prefix, rows, dropped)


@app.get("/api/mentions/{market}/quote")
def mention_quote(market: str, ticker: str) -> dict[str, object]:
    try:
        name = market.strip().lower()
        if WORDS.event_id != name:
            load_event_words(name)
        return WORDS.quote(ticker)
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/word/stop")
def word_stop() -> dict[str, object]:
    WORDS.stop()
    return {"ok": True, "running": False}


@app.post("/api/word/buy")
def word_buy(req: WordBuyRequest) -> dict[str, object]:
    if req.live and not live_enabled():
        raise HTTPException(
            status_code=400,
            detail="LIVE requires command-deck --live",
        )
    try:
        result = buy_yes(
            req.market,
            req.ticker,
            live=req.live,
            brute_force=req.brute_force,
            brute_price=req.brute_price,
            count_yes=req.count_yes,
            slippage_yes=req.slippage_yes,
        )
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result


@app.post("/api/word/disqualify")
def word_disqualify(req: WordDisqualifyRequest) -> dict[str, object]:
    try:
        return disqualify(req.market, req.ticker)
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/mentions/{market}/end-preview")
def mention_end_preview(market: str) -> dict[str, object]:
    try:
        return preview_end(market)
    except SportsError as exc:
        if _empty_event(exc):
            return {
                "ok": True,
                "count": 0,
                "candidates": [],
                "skipped": [],
                "words": [],
                "empty": True,
                "detail": str(exc),
            }
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/word/sweep-nos")
def word_sweep_nos(req: WordSweepRequest) -> dict[str, object]:
    if not req.confirm:
        raise HTTPException(
            status_code=400,
            detail="SWEEP NOS needs confirm=true (second tap)",
        )
    if req.live and not live_enabled():
        raise HTTPException(
            status_code=400,
            detail="LIVE requires command-deck --live",
        )
    try:
        return sweep_nos(
            req.market,
            live=req.live,
            count_no=req.count_no,
            slippage_no=req.slippage_no,
        )
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/mentions")
def mentions(q: str = "", refresh: bool = False) -> dict[str, object]:
    try:
        result = list_mentions(q, refresh=refresh)
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"league": "mentions", **result}


@app.post("/api/word/start")
def word_start(req: WordStartRequest) -> dict[str, object]:
    if req.live and not live_enabled():
        raise HTTPException(
            status_code=400,
            detail="LIVE requires command-deck --live",
        )
    try:
        flags = word_argv(
            req.market,
            live=req.live,
            brute_force=req.brute_force,
            brute_price=req.brute_price,
            count_yes=req.count_yes,
            count_no=req.count_no,
            slippage_yes=req.slippage_yes,
            slippage_no=req.slippage_no,
        )
        binary = cmd_adv_path()
        argv = [str(binary), *flags]
        TERM.start_argv(
            argv,
            req.market.strip().lower(),
            cwd=str(binary.parent),
            allow_live=bool(req.live),
        )
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "argv": flags,
        "market": req.market.strip().lower(),
        "live": bool(req.live),
        "backends": "kalshi",
    }


@app.get("/api/sports/session")
def sports_session() -> dict[str, object]:
    return TERM.status()


@app.post("/api/sports/start")
def sports_start(req: StartRequest) -> dict[str, object]:
    try:
        names = parse_backends(req.backends)
        args = browse_argv(
            req.game,
            count=req.count,
            brute_force=req.brute_force,
            slippage=req.slippage,
            backends=names,
        )
        argv = TERM.start(args, req.game.strip().lower())
    except SportsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    game = req.game.strip().lower()
    names = parse_backends(req.backends)
    return {
        "ok": True,
        "argv": argv[2:],
        "game": game,
        "slugs": slug_csv(game, names),
        "backends": ",".join(names),
    }


@app.post("/api/sports/stop")
def sports_stop() -> dict[str, object]:
    TERM.stop()
    return {"ok": True, "running": False}


@app.websocket("/api/sports/term")
async def sports_term(ws: WebSocket) -> None:
    if auth_enabled() and not valid_session(ws.cookies.get(COOKIE)):
        await ws.close(code=4401)
        return
    await ws.accept()
    cursor = 0

    async def pump_out() -> None:
        nonlocal cursor
        while True:
            cursor, blob = await asyncio.to_thread(TERM.wait_chunk, cursor, 0.4)
            if blob:
                await ws.send_bytes(blob)
            elif not TERM.running():
                await ws.send_text("[session ended]\n")
                break

    async def pump_in() -> None:
        while True:
            message = await ws.receive_text()
            TERM.write(message)

    try:
        await asyncio.gather(pump_out(), pump_in())
    except (WebSocketDisconnect, SportsError):
        return


@app.get("/login")
def login_page() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "login.html",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/login")
def login(req: LoginRequest, response: Response) -> dict[str, object]:
    if not auth_enabled():
        return {"ok": True, "auth": False}
    if not check_pin(req.pin):
        raise HTTPException(status_code=401, detail="bad pin")
    set_session_cookie(response, sign_session())
    return {"ok": True, "auth": True}


@app.post("/api/logout")
def logout(response: Response) -> dict[str, object]:
    clear_session_cookie(response)
    return {"ok": True}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store"},
    )


class NoCacheStaticFiles(StaticFiles):
    def file_response(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-store"
        return response


app.mount("/static", NoCacheStaticFiles(directory=STATIC_DIR), name="static")

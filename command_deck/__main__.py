from __future__ import annotations

import argparse
import os

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="command-deck")
    parser.add_argument(
        "--host",
        default=os.environ.get("COMMAND_DECK_HOST", "0.0.0.0"),
        help="Bind address (default 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("COMMAND_DECK_PORT", "18765")),
        help="Bind port (default 18765)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--sports-trader",
        action="store_true",
        help="Sports trader UI",
    )
    mode.add_argument(
        "--word-trader",
        action="store_true",
        help="Kalshi mention / word trader UI (default)",
    )
    parser.add_argument(
        "--cmd-line",
        action="store_true",
        help="Run a CLI action instead of the web UI",
    )
    parser.add_argument(
        "--dump-markets",
        action="store_true",
        help="Dump mention markets (use with --cmd-line --word-trader)",
    )
    parser.add_argument(
        "--filter",
        default="",
        help="Optional mention filter for --dump-markets",
    )
    parser.add_argument(
        "--event",
        default=os.environ.get("COMMAND_DECK_EVENT", ""),
        metavar="SERIES-EVENT",
        help="Pin the UI to one mention event (skips the catalog scan)",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Ignore mention cache and scan Kalshi again",
    )
    env = parser.add_mutually_exclusive_group()
    env.add_argument(
        "--demo",
        dest="kalshi_env",
        action="store_const",
        const="demo",
        help="Kalshi demo REST/WS (dry-run unless --live)",
    )
    env.add_argument(
        "--prod",
        dest="kalshi_env",
        action="store_const",
        const="prod",
        help="Kalshi production REST/WS (dry-run unless --live)",
    )
    parser.set_defaults(kalshi_env=None)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Submit real orders on the chosen Kalshi env (needs --demo or --prod)",
    )
    parser.add_argument(
        "--brute-force",
        action="store_true",
        help="Turn BRUTE on by default (97c IOC YES; override with --brute-price)",
    )
    parser.add_argument(
        "--brute-price",
        default=None,
        metavar="CENTS",
        help="IOC cents for BRUTE YES (`90` and `0.90` are 90¢). Implies --brute-force. Default 97.",
    )
    parser.add_argument(
        "--count-yes",
        type=int,
        default=int(os.environ.get("COMMAND_DECK_COUNT_YES", "1")),
        metavar="N",
        help="Default BUY YES size in the UI and desktop argv (default 1)",
    )
    parser.add_argument(
        "--count-no",
        type=int,
        default=int(os.environ.get("COMMAND_DECK_COUNT_NO", "1")),
        metavar="N",
        help="Default BUY NO / SWEEP NOS size in the UI and desktop argv (default 1)",
    )
    parser.add_argument(
        "--slippage-yes",
        type=int,
        default=60,
        metavar="CENTS",
        help="Default YES slippage cents in the UI (default 60)",
    )
    parser.add_argument(
        "--slippage-no",
        type=int,
        default=60,
        metavar="CENTS",
        help="Default NO slippage cents in the UI (default 60)",
    )
    parser.add_argument(
        "--bid-refresh",
        type=int,
        default=int(os.environ.get("COMMAND_DECK_BID_REFRESH", "5")),
        metavar="SEC",
        help="Repaint chip YES asks every N seconds (default 5; 0 = with prune)",
    )
    parser.add_argument(
        "--include-letters",
        action="store_true",
        help="Show A–Z prefix buttons on the pad (off by default)",
    )
    parser.add_argument(
        "--login",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Require the single-operator PIN (default on; --https also implies it)",
    )
    parser.add_argument(
        "--https",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Serve TLS (default on; cert/key or a generated self-signed cert). --no-https for HTTP",
    )
    parser.add_argument(
        "--ssl-certfile",
        default=os.environ.get("COMMAND_DECK_SSL_CERTFILE", ""),
        help="PEM certificate for --https",
    )
    parser.add_argument(
        "--ssl-keyfile",
        default=os.environ.get("COMMAND_DECK_SSL_KEYFILE", ""),
        help="PEM private key for --https",
    )
    parser.add_argument(
        "--clear-auth",
        action="store_true",
        help="Invalidate existing login cookies so the browser must PIN again",
    )
    args = parser.parse_args()
    if args.sports_trader:
        os.environ["COMMAND_DECK_MODE"] = "sports"
    else:
        os.environ["COMMAND_DECK_MODE"] = "word"
    if os.environ["COMMAND_DECK_MODE"] == "word" and not args.kalshi_env and not args.dump_markets:
        parser.error("one of the arguments --demo --prod is required")
    if args.live and not args.kalshi_env:
        parser.error("--live requires --demo or --prod")
    if args.brute_price is not None:
        from command_deck.word import parse_deck_brute_price

        try:
            args.brute_price = parse_deck_brute_price(str(args.brute_price))
        except Exception as exc:
            parser.error(str(exc))
        args.brute_force = True
    if str(args.event or "").strip():
        from command_deck.sports import SportsError, validate_game_id

        try:
            args.event = validate_game_id(str(args.event))
        except SportsError as exc:
            parser.error(str(exc))
        os.environ["COMMAND_DECK_EVENT"] = args.event
    else:
        os.environ.pop("COMMAND_DECK_EVENT", None)
    if args.kalshi_env:
        os.environ["COMMAND_DECK_KALSHI_ENV"] = args.kalshi_env
    else:
        os.environ.pop("COMMAND_DECK_KALSHI_ENV", None)
    os.environ["COMMAND_DECK_LIVE"] = "1" if args.live else "0"
    os.environ.pop("COMMAND_DECK_PROD", None)
    os.environ["COMMAND_DECK_BRUTE"] = "1" if args.brute_force else "0"
    if args.brute_price is not None:
        os.environ["COMMAND_DECK_BRUTE_PRICE"] = str(int(args.brute_price))
    else:
        os.environ.pop("COMMAND_DECK_BRUTE_PRICE", None)
    os.environ["COMMAND_DECK_COUNT_YES"] = str(max(1, min(1000, int(args.count_yes))))
    os.environ["COMMAND_DECK_COUNT_NO"] = str(max(1, min(1000, int(args.count_no))))
    os.environ["COMMAND_DECK_SLIPPAGE_YES"] = str(max(0, min(99, int(args.slippage_yes))))
    os.environ["COMMAND_DECK_SLIPPAGE_NO"] = str(max(0, min(99, int(args.slippage_no))))
    os.environ["COMMAND_DECK_BID_REFRESH"] = str(max(0, min(60, int(args.bid_refresh))))
    os.environ["COMMAND_DECK_INCLUDE_LETTERS"] = "1" if args.include_letters else "0"
    if args.cmd_line or args.dump_markets:
        if not args.dump_markets:
            parser.error("--cmd-line currently supports --dump-markets")
        from command_deck.catalog import dump_mentions

        raise SystemExit(dump_mentions(args.filter, refresh=args.refresh))
    ssl_certfile = args.ssl_certfile.strip() or None
    ssl_keyfile = args.ssl_keyfile.strip() or None
    if args.https:
        os.environ["COMMAND_DECK_HTTPS"] = "1"
        os.environ["COMMAND_DECK_AUTH"] = "1"
        if not ssl_certfile or not ssl_keyfile:
            from command_deck.tls import ensure_self_signed

            ssl_certfile, ssl_keyfile = ensure_self_signed([args.host])
            print("self-signed TLS cert:", ssl_certfile)
    else:
        os.environ["COMMAND_DECK_HTTPS"] = "0"
        os.environ["COMMAND_DECK_AUTH"] = "1" if args.login else "0"
    if args.clear_auth:
        from command_deck.auth import clear_auth

        clear_auth()
        print("CommandDeck login cookies cleared; PIN again")
    if os.environ.get("COMMAND_DECK_AUTH") == "1":
        from command_deck.auth import ensure_pin

        pin = ensure_pin()
        if pin:
            print("CommandDeck PIN (shown once):", pin)
        else:
            print("CommandDeck login on (PIN from COMMAND_DECK_PIN or pin.hash)")
    run_kw: dict[str, object] = {
        "host": args.host,
        "port": args.port,
    }
    if ssl_certfile and ssl_keyfile:
        run_kw["ssl_certfile"] = ssl_certfile
        run_kw["ssl_keyfile"] = ssl_keyfile
    uvicorn.run("command_deck.app:app", **run_kw)


if __name__ == "__main__":
    main()

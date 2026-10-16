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
        "--refresh",
        action="store_true",
        help="Ignore mention cache and scan Kalshi again",
    )
    parser.add_argument(
        "--prod",
        action="store_true",
        help="Enable the LIVE button (real --live trades)",
    )
    parser.add_argument(
        "--brute-force",
        action="store_true",
        help="Turn BRUTE on by default (97c IOC YES)",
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
    args = parser.parse_args()
    if args.sports_trader:
        os.environ["COMMAND_DECK_MODE"] = "sports"
    else:
        os.environ["COMMAND_DECK_MODE"] = "word"
    os.environ["COMMAND_DECK_PROD"] = "1" if args.prod else "0"
    os.environ["COMMAND_DECK_BRUTE"] = "1" if args.brute_force else "0"
    os.environ["COMMAND_DECK_SLIPPAGE_YES"] = str(max(0, min(99, int(args.slippage_yes))))
    os.environ["COMMAND_DECK_SLIPPAGE_NO"] = str(max(0, min(99, int(args.slippage_no))))
    if args.cmd_line or args.dump_markets:
        if not args.dump_markets:
            parser.error("--cmd-line currently supports --dump-markets")
        from command_deck.catalog import dump_mentions

        raise SystemExit(dump_mentions(args.filter, refresh=args.refresh))
    uvicorn.run("command_deck.app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()

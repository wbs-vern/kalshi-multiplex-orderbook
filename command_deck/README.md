# CommandDeck (this repo)

Same phone UI as `command-deck`, wired to `kalshi_broadcast_word_trader.py`.

```bash
pip install -e .
python -m command_deck --word-trader --prod
python -m command_deck --word-trader --https --prod
python -m command_deck --word-trader --https --demo
python -m command_deck --word-trader --https --demo --live
python -m command_deck --word-trader --https --prod --live
python -m command_deck --word-trader --prod --slippage-yes 12 --slippage-no 12
python -m command_deck --word-trader --prod --cmd-line --dump-markets --refresh
python -m command_deck --word-trader --https --prod --event kxmelaniamention-26oct19
python -m command_deck --word-trader --prod --bid-refresh 5
python -m command_deck --word-trader --prod --include-letters
```

Open `http://<host>:18765`. Pick a mention event (e.g. `kxworldnewsmention-26oct14`).
Letter buttons filter the compact word list. Tap a word, then **SUBMIT YES**.
Submitted words leave the pad (same as CLI heard). YES at 99¢ and YES at 1¢ (NO finished) auto-drop.
Same flags as the word trader: `--prod` / `--demo` pick the Kalshi env; omit `--live` for a dry-run; `--live` submits. START opens the pad. Count defaults to 1.
BRUTE uses the existing 97¢ IOC YES path; otherwise ask+slippage.

## HTTPS and login

Single-operator PIN, no user table. Login is **on by default**. `--https` also turns it on. `--no-login` disables it.

```bash
python -m command_deck --word-trader --https
```

On first run it prints a PIN once and writes only a hash to `~/.config/command-deck/pin.hash`. To set your own, export `COMMAND_DECK_PIN` (do not put it on the argv). Keep using that env, or the hash file.

`--https` without `--ssl-certfile` / `--ssl-keyfile` makes a self-signed cert in `~/.config/command-deck/tls/`. Browsers will warn; pass a real cert when you have one:

```bash
python -m command_deck --word-trader --https \
  --ssl-certfile /path/to/cert.pem \
  --ssl-keyfile /path/to/key.pem
```

Then open `https://<host>:18765` and enter the PIN. Cookies last 7 days. To force the login form again (same PIN):

```bash
python -m command_deck --word-trader --https --clear-auth
```

Per-submit logs (same files as `cmd_adv`):

```text
~/.local/state/kalshi_broadcast_word_trader/orders.log
~/.local/state/kalshi_broadcast_word_trader/api_calls.log
```

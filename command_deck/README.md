# CommandDeck (this repo)

Same phone UI as `command-deck`, wired to `kalshi_broadcast_word_trader.py`.

```bash
pip install -e .
python -m command_deck --word-trader
python -m command_deck --word-trader --prod --brute-force
python -m command_deck --word-trader --slippage-yes 12 --slippage-no 12
```

Open `http://<host>:18765`. Pick a mention event (e.g. `kxworldnewsmention-26oct14`).
Letter buttons filter the compact word list. Tap a word, then **SUBMIT YES**.
Count defaults to 1. DEMO prints the would-be BUY YES; LIVE needs `--prod` and keys.
BRUTE uses the existing 97¢ IOC YES path; otherwise ask+slippage.

Per-submit logs (same files as `cmd_adv`):

```text
~/.local/state/kalshi_broadcast_word_trader/orders.log
~/.local/state/kalshi_broadcast_word_trader/api_calls.log
```

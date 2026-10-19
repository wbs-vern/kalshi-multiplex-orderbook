from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

COOKIE = "command_deck_session"
PIN_MIN = 8
PIN_MAX = 128
SESSION_S = 7 * 24 * 3600
PBKDF2_ROUNDS = 200_000
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"


def config_dir() -> Path:
    raw = os.environ.get("COMMAND_DECK_CONFIG_DIR")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".config" / "command-deck"


def pin_hash_path() -> Path:
    return config_dir() / "pin.hash"


def session_key_path() -> Path:
    return config_dir() / "session.key"


def auth_enabled() -> bool:
    raw = os.environ.get("COMMAND_DECK_AUTH", "").strip().lower()
    if raw in {"0", "off", "false", "no"}:
        return False
    if raw in {"1", "on", "true", "yes"}:
        return True
    return bool(os.environ.get("COMMAND_DECK_PIN")) or pin_hash_path().is_file()


def https_on() -> bool:
    raw = os.environ.get("COMMAND_DECK_HTTPS", "").strip().lower()
    return raw in {"1", "on", "true", "yes", "https"}


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass


def session_secret() -> bytes:
    path = session_key_path()
    if path.is_file():
        return path.read_bytes()
    _ensure_dir(path.parent)
    key = secrets.token_bytes(32)
    path.write_bytes(key)
    path.chmod(0o600)
    return key


def clear_auth() -> bool:
    """Drop session.key so existing login cookies fail HMAC. PIN hash stays."""
    path = session_key_path()
    if not path.is_file():
        return False
    path.unlink()
    return True


def hash_pin(pin: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"{salt.hex()}${digest.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    got = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return hmac.compare_digest(got, expected)


def generate_pin() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(10))


def load_stored_hash() -> str | None:
    env_pin = os.environ.get("COMMAND_DECK_PIN", "").strip()
    if env_pin:
        return hash_pin(env_pin)
    path = pin_hash_path()
    if not path.is_file():
        return None
    raw = path.read_text().strip()
    return raw or None


def ensure_pin() -> str | None:
    """Create a PIN hash if needed. Returns plaintext only when newly generated."""
    if os.environ.get("COMMAND_DECK_PIN", "").strip():
        return None
    path = pin_hash_path()
    if path.is_file() and path.read_text().strip():
        return None
    pin = generate_pin()
    _ensure_dir(path.parent)
    path.write_text(hash_pin(pin) + "\n")
    path.chmod(0o600)
    return pin


def check_pin(pin: str) -> bool:
    pin = pin.strip()
    if len(pin) < PIN_MIN or len(pin) > PIN_MAX:
        return False
    env_pin = os.environ.get("COMMAND_DECK_PIN", "").strip()
    if env_pin:
        if len(pin) != len(env_pin):
            return False
        return hmac.compare_digest(pin, env_pin)
    stored = load_stored_hash()
    if not stored:
        return False
    return verify_pin(pin, stored)


def sign_session(now: float | None = None) -> str:
    exp = int((now or time.time()) + SESSION_S)
    payload = f"{exp}.{secrets.token_hex(8)}"
    sig = hmac.new(session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{sig}.{payload}"


def valid_session(token: str | None, now: float | None = None) -> bool:
    if not token or token.count(".") < 2:
        return False
    sig, payload = token.split(".", 1)
    expect = hmac.new(session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        return False
    try:
        exp_s = payload.split(".", 1)[0]
        exp = int(exp_s)
    except ValueError:
        return False
    return exp >= int(now or time.time())


PUBLIC_PATHS = {"/login", "/api/login"}

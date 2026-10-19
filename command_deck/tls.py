from __future__ import annotations

import ipaddress
import os
import subprocess
from pathlib import Path

from command_deck.auth import config_dir


def cert_paths() -> tuple[Path, Path]:
    root = config_dir() / "tls"
    return root / "cert.pem", root / "key.pem"


def _san(hosts: list[str]) -> str:
    parts = ["DNS:localhost", "IP:127.0.0.1"]
    seen = {"localhost", "127.0.0.1"}
    for host in hosts:
        host = (host or "").strip()
        if not host or host in {"0.0.0.0", "::", *seen}:
            continue
        seen.add(host)
        try:
            ipaddress.ip_address(host)
            parts.append(f"IP:{host}")
        except ValueError:
            parts.append(f"DNS:{host}")
    extra = os.environ.get("COMMAND_DECK_TLS_HOST", "").strip()
    if extra and extra not in seen:
        try:
            ipaddress.ip_address(extra)
            parts.append(f"IP:{extra}")
        except ValueError:
            parts.append(f"DNS:{extra}")
    return ",".join(parts)


def ensure_self_signed(hosts: list[str] | None = None) -> tuple[str, str]:
    cert, key = cert_paths()
    if cert.is_file() and key.is_file():
        return str(cert), str(key)
    cert.parent.mkdir(parents=True, exist_ok=True)
    try:
        cert.parent.chmod(0o700)
    except OSError:
        pass
    san = _san(hosts or [])
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-days",
            "365",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-subj",
            "/CN=command-deck",
            "-addext",
            f"subjectAltName={san}",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    cert.chmod(0o600)
    key.chmod(0o600)
    return str(cert), str(key)

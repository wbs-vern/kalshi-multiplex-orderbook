#!/usr/bin/env python3
"""CommandDeck PIN cookie and optional HTTPS SAN. No network."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from command_deck.app import app
from command_deck.auth import (
    clear_auth,
    generate_pin,
    hash_pin,
    sign_session,
    valid_session,
    verify_pin,
)
from command_deck.tls import _san


class TestCommandDeckAuth(unittest.TestCase):
    def test_pin_hash_roundtrip(self) -> None:
        pin = generate_pin()
        self.assertGreaterEqual(len(pin), 8)
        stored = hash_pin(pin)
        self.assertTrue(verify_pin(pin, stored))
        self.assertFalse(verify_pin(pin + "x", stored))

    def test_session_cookie_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"COMMAND_DECK_CONFIG_DIR": tmp}):
                token = sign_session()
                self.assertTrue(valid_session(token))
                self.assertFalse(valid_session(token + "nope"))
                self.assertFalse(valid_session("not-a-token"))

    def test_login_required(self) -> None:
        client = TestClient(app)
        client.cookies.clear()
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "COMMAND_DECK_AUTH": "1",
                "COMMAND_DECK_PIN": "test-pin-ok",
                "COMMAND_DECK_CONFIG_DIR": tmp,
            }
            with mock.patch.dict(os.environ, env, clear=False):
                blocked = client.get("/", follow_redirects=False)
                self.assertEqual(blocked.status_code, 302)
                self.assertEqual(blocked.headers["location"], "/login")
                api = client.get("/api/health")
                self.assertEqual(api.status_code, 401)
                bad = client.post("/api/login", json={"pin": "wrong-pin"})
                self.assertEqual(bad.status_code, 401)
                ok = client.post("/api/login", json={"pin": "test-pin-ok"})
                self.assertEqual(ok.status_code, 200)
                home = client.get("/")
                self.assertEqual(home.status_code, 200)
                self.assertIn('id="term"', home.text)

    def test_login_page_public(self) -> None:
        client = TestClient(app)
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "COMMAND_DECK_AUTH": "1",
                "COMMAND_DECK_PIN": "test-pin-ok",
                "COMMAND_DECK_CONFIG_DIR": tmp,
            }
            with mock.patch.dict(os.environ, env, clear=False):
                res = client.get("/login")
                self.assertEqual(res.status_code, 200)
                self.assertIn("LOG IN", res.text)

    def test_clear_auth_invalidates_cookie(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"COMMAND_DECK_CONFIG_DIR": tmp}):
                token = sign_session()
                self.assertTrue(valid_session(token))
                self.assertTrue(clear_auth())
                self.assertFalse(valid_session(token))
                self.assertTrue(valid_session(sign_session()))

    def test_main_defaults_to_login(self) -> None:
        with mock.patch.dict(os.environ, {"COMMAND_DECK_AUTH": ""}, clear=False), mock.patch(
            "sys.argv", ["command-deck", "--word-trader", "--prod"]
        ), mock.patch("uvicorn.run") as run, mock.patch(
            "command_deck.auth.ensure_pin", return_value="TestPin12"
        ), mock.patch(
            "command_deck.tls.ensure_self_signed", return_value=("/tmp/deck.crt", "/tmp/deck.key")
        ):
            from command_deck.__main__ import main

            main()
            self.assertEqual(os.environ.get("COMMAND_DECK_AUTH"), "1")
            self.assertEqual(os.environ.get("COMMAND_DECK_HTTPS"), "1")
            run.assert_called_once()
            kwargs = run.call_args.kwargs
            self.assertEqual(kwargs.get("ssl_certfile"), "/tmp/deck.crt")
            self.assertEqual(kwargs.get("ssl_keyfile"), "/tmp/deck.key")

    def test_main_no_https_stays_http(self) -> None:
        with mock.patch.dict(os.environ, {"COMMAND_DECK_AUTH": "", "COMMAND_DECK_HTTPS": "1"}, clear=False), mock.patch(
            "sys.argv", ["command-deck", "--word-trader", "--prod", "--no-https"]
        ), mock.patch("uvicorn.run") as run, mock.patch(
            "command_deck.auth.ensure_pin", return_value=None
        ):
            from command_deck.__main__ import main

            main()
            self.assertEqual(os.environ.get("COMMAND_DECK_HTTPS"), "0")
            kwargs = run.call_args.kwargs
            self.assertNotIn("ssl_certfile", kwargs)
            self.assertNotIn("ssl_keyfile", kwargs)

    def test_tls_san_skips_wildcard_bind(self) -> None:
        san = _san(["0.0.0.0", "127.0.0.1", "example.internal"])
        self.assertIn("DNS:localhost", san)
        self.assertIn("IP:127.0.0.1", san)
        self.assertIn("DNS:example.internal", san)
        self.assertNotIn("0.0.0.0", san)


if __name__ == "__main__":
    unittest.main()

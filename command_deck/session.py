from __future__ import annotations

import os
import pty
import struct
import subprocess
import termios
import threading
from pathlib import Path

from command_deck.sports import SportsError, python_bin, script_path


class TermSession:
    def __init__(self) -> None:
        self.proc: subprocess.Popen[bytes] | None = None
        self.master: int | None = None
        self.argv: list[str] = []
        self.game: str | None = None
        self.lock = threading.Lock()
        self._subs: list[threading.Event] = []
        self._chunks: list[bytes] = []
        self._cv = threading.Condition(self.lock)

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def status(self) -> dict[str, object]:
        with self.lock:
            return {
                "running": self.running(),
                "game": self.game,
                "argv": self.argv,
            }

    def start(self, args: list[str], game: str) -> list[str]:
        script = script_path()
        if not script.is_file():
            raise SportsError(f"sports trader not found: {script}")
        if "--live" in args:
            raise SportsError("live is not allowlisted")
        argv = [python_bin(script), str(script), *args]
        return self.start_argv(argv, game, cwd=str(script.parent), allow_live=False)

    def start_argv(
        self,
        argv: list[str],
        game: str,
        *,
        cwd: str,
        allow_live: bool = False,
    ) -> list[str]:
        if not argv:
            raise SportsError("empty trader argv")
        if "--live" in argv and not allow_live:
            raise SportsError("live is not allowlisted")
        if not Path(argv[0]).is_file():
            raise SportsError(f"trader not found: {argv[0]}")
        self.stop()
        master, slave = pty.openpty()
        try:
            winsize = struct.pack("HHHH", 32, 120, 0, 0)
            import fcntl

            fcntl.ioctl(slave, termios.TIOCSWINSZ, winsize)
            env = os.environ.copy()
            env["TERM"] = "xterm-256color"
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                start_new_session=True,
                env=env,
                close_fds=True,
            )
        except Exception:
            os.close(master)
            os.close(slave)
            raise
        os.close(slave)
        with self.lock:
            self.proc = proc
            self.master = master
            self.argv = argv
            self.game = game
            self._chunks = []
        threading.Thread(target=self._read_loop, daemon=True).start()
        return argv

    def write(self, data: str) -> None:
        with self.lock:
            master = self.master
            alive = self.running()
        if not alive or master is None:
            raise SportsError("no trader session")
        os.write(master, data.encode("utf-8", errors="replace"))

    def stop(self) -> None:
        with self.lock:
            proc = self.proc
            master = self.master
            self.proc = None
            self.master = None
            self.game = None
            self.argv = []
            self._cv.notify_all()
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        if master is not None:
            try:
                os.close(master)
            except OSError:
                pass

    def _read_loop(self) -> None:
        master = self.master
        if master is None:
            return
        while True:
            try:
                data = os.read(master, 8192)
            except OSError:
                data = b""
            if not data:
                break
            with self.lock:
                self._chunks.append(data)
                if len(self._chunks) > 200:
                    self._chunks = self._chunks[-80:]
                self._cv.notify_all()
        with self.lock:
            self._cv.notify_all()

    def wait_chunk(self, cursor: int, timeout: float = 0.5) -> tuple[int, bytes]:
        with self._cv:
            self._cv.wait_for(lambda: cursor < len(self._chunks) or not self.running(), timeout=timeout)
            blob = b"".join(self._chunks[cursor:])
            return len(self._chunks), blob


SESSION = TermSession()

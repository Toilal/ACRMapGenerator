"""`acr-map-generator-gui --dev`: the page from its sources (frontend/), served by Vite: a file saved there shows at
once, with nothing to build. The window uses the server `npm run dev` runs in another terminal; without one, this starts
both, each line they print after [frontend] or [backend], and stops both as either ends."""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PORT = 42100  # vite.config.ts has it too: a fixed one, as the page's settings (localStorage) are kept per port
URL = f"http://127.0.0.1:{PORT}"
START_S = 30.0
STOP_S = 5.0
COLOURS = {"frontend": 35, "backend": 36}


def port_taken() -> bool:
    with socket.socket() as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def serves(frontend: Path) -> bool:
    """Whether the server there is Vite on these sources: it gives no file of another folder (another worktree's)."""
    file = frontend / "package.json"
    try:
        with urllib.request.urlopen(f"{URL}/@fs/{file.as_posix().lstrip('/')}", timeout=5) as r:
            return r.read() == file.read_bytes()
    except (urllib.error.URLError, OSError):
        return False


def vite_command(frontend: Path) -> list[str]:
    """Ends the app, saying what is missing, where Vite cannot run."""
    if not (frontend / "package.json").is_file():
        sys.exit("--dev needs the source tree: there is no frontend folder here")
    node = shutil.which("node")
    if node is None:
        sys.exit("--dev needs Node 26 (frontend/README.md)")
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite.is_file():
        sys.exit("--dev needs the page's packages: in the frontend folder, npm ci")
    # its input read, Vite ends as that closes: also when this process is killed
    return [node, "--import", "data:text/javascript,process.stdin.resume()", str(vite)]


def tagged(name: str, line: str, colour: bool) -> str:
    return f"\x1b[{COLOURS[name]}m[{name}]\x1b[0m {line}" if colour else f"[{name}] {line}"


def _start(name: str, command: list[str], cwd: Path | None = None) -> tuple[subprocess.Popen, threading.Thread]:
    colour = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    env = {**os.environ, "PYTHONUNBUFFERED": "1", **({"FORCE_COLOR": "1"} if colour else {})}
    p = subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )

    def pump() -> None:
        for line in p.stdout:
            sys.stdout.write(tagged(name, line.decode("utf-8", "replace").rstrip("\r\n") + "\n", colour))
            sys.stdout.flush()

    t = threading.Thread(target=pump, daemon=True)
    t.start()
    return p, t


def run_both(frontend: Path, backend: list[str]) -> int:
    """Vite, then the app (its command) once Vite answers, until one of them ends: the app's exit code."""
    vite = vite_command(frontend)
    if port_taken():
        sys.exit(f"--dev: port {PORT} is taken, and not by this source tree's npm run dev: close what uses it")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    started = []
    try:
        started.append(_start("frontend", vite, frontend))
        end = time.monotonic() + START_S
        while not serves(frontend):
            if started[0][0].poll() is not None or time.monotonic() > end:
                sys.exit("--dev: Vite did not start")
            time.sleep(0.1)
        started.append(_start("backend", backend))
        while all(p.poll() is None for p, _ in started):
            time.sleep(0.1)
        return started[1][0].poll() or 0
    except KeyboardInterrupt:
        return 0
    finally:
        for p, t in reversed(started):
            p.terminate()
            try:
                p.wait(STOP_S)
            except subprocess.TimeoutExpired:
                p.kill()
            t.join(1)

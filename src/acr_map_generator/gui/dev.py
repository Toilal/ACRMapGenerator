"""`acr-map-generator-gui --dev`: the page from its sources (frontend/), served by Vite: a file saved there shows at
once, with nothing to build. The window uses the server `npm run dev` runs in another terminal; without one, this starts
both, each line they print after [frontend] or [backend], and stops both as either ends.

The Python code saved is put into the running app too (reload_python): what that covers is in frontend/README.md.
The TypeScript types of the Api are made again as it changes (follow_types)."""

from __future__ import annotations

import enum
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
POLL_S = 0.5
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


def reload_python(package: Path) -> None:
    """The functions of a file saved in `package` replaced in the running app: jurigged gives the ones there their new
    code, so the objects made before, the window's Api first, have it too. A file that does not parse changes nothing."""
    try:
        from jurigged.register import registry
    except ImportError:
        print("the Python code is not reloaded: jurigged is not installed (uv sync)")
        return
    done: list = []
    registry.set_logger(done.append)
    registry.auto_register(filter=lambda f: Path(f).is_relative_to(package))

    def refresh(file: str) -> None:
        done.clear()
        name = Path(file).relative_to(package).as_posix()
        try:
            code = registry.get(file)
            if code is None:
                return
            before = dict(vars(sys.modules[code.module_name]))
            code.refresh()
            spread(package.name, code.module_name, before)
        except Exception as e:
            done.append(e)
        for line in report(name, done):
            print(line, flush=True)

    def watch() -> None:
        seen: dict[str, float] = {}
        while True:
            for file, (_, _, read_at) in list(registry.precache.items()):
                try:
                    now = os.stat(file).st_mtime
                except OSError:
                    continue  # being replaced by the editor, or gone
                if now != seen.setdefault(file, read_at):
                    seen[file] = now
                    refresh(file)
            time.sleep(POLL_S)

    threading.Thread(target=watch, name="acrmg-reload", daemon=True).start()


def follow_types(root: Path) -> None:
    """The page's types of the Api (scripts/make_api_types.py) made again as the window opens and as the files they come
    from are saved."""
    sources = [root / "src" / "acr_map_generator" / "gui" / name for name in ("api.py", "api_types.py")]

    def watch() -> None:
        made = None
        while True:
            try:
                now = [f.stat().st_mtime for f in sources]
            except OSError:
                now = made  # being replaced by the editor
            if now != made:
                made = now
                for line in make_types(root):
                    print(line, flush=True)
            time.sleep(POLL_S)

    threading.Thread(target=watch, name="acrmg-types", daemon=True).start()


def make_types(root: Path) -> list[str]:
    """In a Python of its own: in the running one, a replaced function or shape keeps its former annotations."""
    script = root / "scripts" / "make_api_types.py"
    # -B: no bytecode left, as a file saved twice in a second with the same size would be read from it
    command = [sys.executable, "-B", str(script)]
    r = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", cwd=root)
    said = (r.stderr if r.returncode else r.stdout).strip().splitlines()[-1:]
    if r.returncode:
        return [f"the page's types are not made: {line}" for line in said]
    return [f"the page's types: {line}" for line in said if line.startswith("written")]


def spread(package: str, changed: str, before: dict) -> None:
    """After module `changed` is replaced (its globals were `before`): a value the other modules have from it
    (`from x import Y`) is the new one there too, and what the functions keep (functools.cache) is computed again."""
    after = vars(sys.modules[changed])
    new = {k: v for k, v in after.items() if k in before and before[k] is not v}
    for name, module in list(sys.modules.items()):
        if module is None or not (name == package or name.startswith(package + ".")):
            continue
        for k, v in new.items():
            if vars(module).get(k) is before[k]:
                setattr(module, k, v)
        for v in list(vars(module).values()):
            if hasattr(v, "cache_clear"):
                v.cache_clear()


def fixed_fields(cls: object) -> bool:
    """Whether a class reads its fields once, as it is made: a dataclass, a pydantic model, an Enum."""
    return isinstance(cls, type) and (
        hasattr(cls, "__dataclass_fields__") or hasattr(cls, "__pydantic_fields__") or issubclass(cls, enum.Enum)
    )


def report(name: str, done: list) -> list[str]:
    """What a file saved changed, from jurigged's operations and errors: the functions and the lines run again, and what
    needs the app started again."""
    from jurigged.codetools import AddOperation, DeleteOperation, FunctionDefinition, LineDefinition

    errors, changed, added, removed, restart = [], [], set(), set(), []
    for op in done:
        if isinstance(op, Exception):
            errors.append(f"not reloaded, {name}: {type(op).__name__}: {op}")
        elif isinstance(op.defn, FunctionDefinition):
            changed.append(op.defn.name)
            if isinstance(op, AddOperation):
                added.add(op.defn.name)
            elif isinstance(op, DeleteOperation):
                removed.add(op.defn.name)
        elif isinstance(op.defn, LineDefinition):
            if op.defn.parent.name and fixed_fields(op.defn.parent.get_object()):
                restart.append(f"the fields of {op.defn.parent.name}")
            elif isinstance(op, AddOperation):
                changed.append(op.defn.text.strip().splitlines()[0][:60])
    restart += [f"{f}, if it does not follow (its decorators changed)" for f in sorted(added & removed)]
    lines = [f"reloaded {name}: {', '.join(dict.fromkeys(changed))}"] if changed else []
    return lines + [f"start the app again for {what} ({name})" for what in dict.fromkeys(restart)] + errors

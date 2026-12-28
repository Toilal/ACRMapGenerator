"""acr-map-generator-gui --dev: the page from its sources, by Vite in another terminal or started with the app."""

import shutil
import subprocess
import sys
import time

import pytest

from acr_map_generator.gui import app, dev

needs_vite = pytest.mark.skipif(
    not shutil.which("node") or not (app.FRONTEND / "node_modules").is_dir() or dev.port_taken(),
    reason="no Node, the page's packages are not there, or the port is taken",
)


def test_dev_is_an_option_and_the_file_stays_one(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["gui", "--dev", "a.acrmg"])
    args = app.parse_args()
    assert (args.dev, args.file) == (True, "a.acrmg")
    monkeypatch.setattr(sys, "argv", ["gui"])
    args = app.parse_args()
    assert (args.dev, args.file) == (False, None)


def test_it_says_what_is_missing(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="source tree"):
        dev.vite_command(tmp_path)
    (tmp_path / "package.json").write_text("{}")
    monkeypatch.setattr(shutil, "which", lambda name: "node")
    with pytest.raises(SystemExit, match="npm ci"):
        dev.vite_command(tmp_path)


def test_vite_has_the_port_the_app_asks_for():
    assert f"port: {dev.PORT}," in (app.FRONTEND / "vite.config.ts").read_text(encoding="utf-8")


@needs_vite
def test_both_in_one_command(tmp_path, capfd):
    """The app starts once Vite serves these sources (and not another folder's); its end stops Vite; lines are tagged."""
    other = tmp_path / "package.json"
    other.write_bytes((app.FRONTEND / "package.json").read_bytes())
    seen = (
        "import sys; from pathlib import Path; from acr_map_generator.gui import dev; "
        "print(*(dev.serves(Path(p)) for p in sys.argv[1:])); print('to stderr', file=sys.stderr); sys.exit(3)"
    )
    assert dev.run_both(app.FRONTEND, [sys.executable, "-c", seen, str(app.FRONTEND), str(tmp_path)]) == 3
    out = capfd.readouterr().out.splitlines()
    assert "[backend] True False" in out and "[backend] to stderr" in out
    assert any(line.startswith("[frontend] ") and "VITE" in line for line in out)
    assert not dev.port_taken()


LIVE = '''
import sys, time
from pathlib import Path
from acr_map_generator.gui import dev
folder = Path(sys.argv[1]) / "toy"
folder.mkdir()
(folder / "__init__.py").write_text("")
a, b = folder / "a.py", folder / "b.py"
CODE = """from dataclasses import dataclass
from functools import cache

LIMIT = 1

@cache
def kept():
    return 1

@dataclass
class Shape:
    side: int = 1

class Api:
    def call(self):
        return 1
"""
a.write_text(CODE)
b.write_text("from .a import LIMIT, kept\\n\\ndef limit():\\n    return LIMIT\\n")
sys.path.insert(0, sys.argv[1])
import toy.a, toy.b
api = toy.a.Api()
call = api.call  # as pywebview keeps it
toy.b.kept()
dev.POLL_S = 0.05
dev.reload_python(folder)

def saved(old, new, replaced=False):
    assert old in CODE
    target = folder / "a.tmp" if replaced else a
    target.write_text(CODE.replace(old, new))
    target.replace(a)

def becomes(what, value):
    end = time.monotonic() + 20
    while what() != value:
        assert time.monotonic() < end, (what(), value)
        time.sleep(0.02)

saved("    def call(self):\\n        return 1", "    def call(self):\\n        return 2")
becomes(call, 2)
saved("LIMIT = 1", "LIMIT = 3", replaced=True)
becomes(toy.b.limit, 3)
becomes(call, 1)
saved("def kept():\\n    return 1", "def kept():\\n    return 4")
becomes(toy.b.kept, 4)
saved("class Api:", "class Api")
time.sleep(0.5)
assert call() == 1
saved("side: int = 1", "side: int = 5")
time.sleep(1)
'''


def test_python_saved_goes_into_the_running_code(tmp_path):
    """Objects made before have it, an imported constant and a cache too; what cannot be replaced is said."""
    pytest.importorskip("jurigged")
    r = subprocess.run([sys.executable, "-c", LIVE, str(tmp_path)], capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = r.stdout.splitlines()
    assert lines[0] == "reloaded a.py: call"
    assert any(line.startswith("not reloaded, a.py: SyntaxError") for line in lines)
    assert "start the app again for the fields of Shape (a.py)" in lines


def test_the_types_follow_the_api(tmp_path, monkeypatch, capfd):
    """On a copy of what makes them: written as the Api changes, only then, and what stops it is said."""
    gui = tmp_path / "src" / "acr_map_generator" / "gui"
    (tmp_path / "scripts").mkdir()
    gui.mkdir(parents=True)
    made = tmp_path / "frontend" / "src" / "api" / "api.gen.ts"
    root = app.FRONTEND.parent
    shutil.copy(root / "scripts" / "make_api_types.py", tmp_path / "scripts")
    for package in (gui.parent, gui):
        (package / "__init__.py").write_text("")
    (gui / "api_types.py").write_text("from typing import TypedDict\n\nclass Shape(TypedDict):\n    side: int\n")
    api = "class Api:\n    def call(self, a: str) -> int:\n        return 1\n"
    (gui / "api.py").write_text(api)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "src"))
    assert dev.make_types(tmp_path) == ["the page's types: written: api.gen.ts"]
    assert "call(a: string): Promise<number>;" in made.read_text()
    (gui / "api.py").write_text(api.replace("return 1", "return 2"))
    assert dev.make_types(tmp_path) == []
    (gui / "api.py").write_text(api.replace("a: str", "a: set"))
    assert dev.make_types(tmp_path) == [
        "the page's types are not made: TypeError: no TypeScript type for <class 'set'>"
    ]

    monkeypatch.setattr(dev, "POLL_S", 0.05)
    (gui / "api.py").write_text(api)
    dev.follow_types(tmp_path)
    (gui / "api_types.py").write_text("from typing import TypedDict\n\nclass Shape(TypedDict):\n    height: int\n")
    end = time.monotonic() + 20
    while "height: number;" not in made.read_text():
        assert time.monotonic() < end, capfd.readouterr()
        time.sleep(0.05)

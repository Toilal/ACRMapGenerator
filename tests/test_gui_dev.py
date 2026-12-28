"""acr-map-generator-gui --dev: the page from its sources, by Vite in another terminal or started with the app."""

import shutil
import sys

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

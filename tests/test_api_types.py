"""The Vue page's types (frontend/src/api/api.gen.ts) follow gui/api.py, and gui/api_types.py what it answers."""

import runpy
import typing
import zipfile
from pathlib import Path

import pytest
from pydantic import ConfigDict, TypeAdapter

from acr_map_generator.core import stage as stage_mod
from acr_map_generator.gui import api_types
from acr_map_generator.gui.api import Api

ROOT = Path(__file__).parent.parent


def test_the_generated_types_are_up_to_date():
    made = runpy.run_path(str(ROOT / "scripts" / "make_api_types.py"))
    assert made["OUT"].read_text(encoding="utf-8") == made["render"](), "run scripts/make_api_types.py"


@pytest.fixture
def check(monkeypatch):
    for t in vars(api_types).values():
        if typing.is_typeddict(t):
            monkeypatch.setattr(t, "__pydantic_config__", ConfigDict(extra="forbid"), raising=False)

    def check(method, answer):
        TypeAdapter(typing.get_type_hints(method.typed)["return"]).validate_python(answer)

    return check


def test_the_answers_have_the_shapes_declared(check, tmp_path, monkeypatch):
    monkeypatch.setattr(stage_mod, "PROJECTS_DIR", tmp_path)
    with zipfile.ZipFile(ROOT / "examples" / "la_fauge.zip") as z:
        z.extractall(tmp_path)
    api = Api()
    check(Api.info, api.info())
    opened = api.open_file(str(tmp_path / "la_fauge"))
    check(Api.open_file, opened)
    outlines = api.outlines()
    check(Api.outlines, outlines)
    assert outlines["stages"]
    check(Api.outline, api.outline(outlines["stages"][0]["label"]))

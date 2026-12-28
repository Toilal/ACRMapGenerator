"""Write frontend/src/api/api.gen.ts: the methods of the GUI's Api (gui/api.py) and what they answer, as TypeScript.

    uv run python scripts/make_api_types.py

Run after changing a public method's signature in gui/api.py or a shape in gui/api_types.py; a test checks that the
file is up to date (tests/test_api_types.py). `acr-map-generator-gui --dev` runs it as either is saved. The file is
written only when it changes.
"""

from __future__ import annotations

import inspect
import types
import typing
from pathlib import Path
from typing import Any, Literal, NotRequired, Union, get_args, get_origin, get_type_hints

from acr_map_generator.gui import api_types
from acr_map_generator.gui.api import Api

OUT = Path(__file__).parent.parent / "frontend" / "src" / "api" / "api.gen.ts"
PLAIN = {str: "string", int: "number", float: "number", bool: "boolean", type(None): "null", Any: "unknown"}
PLAIN |= {dict: "Record<string, unknown>", list: "unknown[]"}


def ts(t: Any) -> str:
    """A Python annotation as a TypeScript type; TypeError for one with no equivalent here."""
    if typing.is_typeddict(t):
        return t.__name__
    if get_origin(t) is None and t in PLAIN:
        return PLAIN[t]
    origin, args = get_origin(t), get_args(t)
    if origin in (Union, types.UnionType):
        return " | ".join(ts(a) for a in args)
    if origin is Literal:
        return " | ".join(f'"{a}"' for a in args)
    if origin is list:
        item = ts(args[0])
        return f"({item})[]" if " | " in item else f"{item}[]"
    if origin is tuple:
        return f"[{', '.join(ts(a) for a in args)}]"
    if origin is dict and args[0] is str:
        return f"Record<string, {ts(args[1])}>"
    raise TypeError(f"no TypeScript type for {t!r}")


def interface(cls: type) -> str:
    lines = [f"export interface {cls.__name__} {{"]
    for name, t in get_type_hints(cls, include_extras=True).items():
        optional = get_origin(t) is NotRequired
        lines.append(f"  {name}{'?' if optional else ''}: {ts(get_args(t)[0] if optional else t)};")
    return "\n".join([*lines, "}"])


def method(name: str, member: Any) -> str:
    fn = getattr(member, "typed", member)
    hints = get_type_hints(fn)
    params = []
    for p in list(inspect.signature(fn).parameters.values())[1:]:
        optional = "?" if p.default is not p.empty else ""
        params.append(f"{p.name}{optional}: {ts(hints[p.name])}")
    answer = ts(hints["return"])
    if fn is not member:  # @_safe: an exception comes back as {"error"}
        answer += " | ApiError"
    return f"  {name}({', '.join(params)}): Promise<{answer}>;"


def render() -> str:
    shapes = [v for v in vars(api_types).values() if typing.is_typeddict(v)]
    methods = [(n, m) for n, m in vars(Api).items() if not n.startswith("_") and inspect.isfunction(m)]
    return (
        "\n\n".join(
            [
                "// Made by scripts/make_api_types.py from gui/api.py and gui/api_types.py: do not edit.",
                *(interface(c) for c in shapes),
                "\n".join(["export interface Api {", *(method(n, m) for n, m in methods), "}"]),
            ]
        )
        + "\n"
    )


if __name__ == "__main__":
    made = render()
    if OUT.is_file() and OUT.read_text(encoding="utf-8") == made:
        print("up to date")
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(made, encoding="utf-8", newline="\n")
        print(f"written: {OUT.name}")

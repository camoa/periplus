"""A Python call through a module's own import, and a call to a builtin."""

from __future__ import annotations

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant


def test_a_call_through_a_module_reaches_what_its_import_names(tmp_path: Path) -> None:
    plant(tmp_path, {
        "app/__init__.py": "",
        "app/base.py": "class Token:\n    pass\n\n\ndef decode():\n    pass\n",
        "app/tokens/__init__.py": "from ..base import Token, decode\nfrom outside import sign\n",
        "app/use.py": "from app import tokens\n\n\ndef run():\n    tokens.Token()\n"
        "    tokens.decode()\n    tokens.sign()\n    tokens.absent()\n",
    })
    pin(tmp_path, "python_basic@0.1.3")
    document = mapped(tmp_path)
    uses = {(k, t) for k, f, t in edges(document)
            if f == "py::app.use.run" and k in ("py_calls", "py_instantiates")}
    assert uses == {
        ("py_instantiates", "py.class::app.base.Token"),
        ("py_calls", "py::app.base.decode"),
        ("py_calls", "py::outside.sign"),
        ("py_calls", "py::app.tokens.absent"),
    }
    ids = nodes(document)
    assert "py::app.tokens.Token" not in ids and "py::app.tokens.decode" not in ids


def test_a_call_to_a_builtin_ends_at_its_boundary_node(tmp_path: Path) -> None:
    plant(tmp_path, {
        "app/__init__.py": "",
        "app/use.py": "def filter(x):\n    return x\n\n\ndef run(next):\n    float(1)\n"
        "    setattr(run, 'a', bytes(2))\n    filter(3)\n    next()\n",
    })
    pin(tmp_path, "python_basic@0.1.3")
    document = mapped(tmp_path)
    ends = {t for _, f, t in edges(document, "py_calls") if f == "py::app.use.run"}
    assert ends == {
        "py::builtins.float", "py::builtins.setattr", "py::builtins.bytes", "py::app.use.filter",
    }
    assert {nodes(document)[t]["state"] for t in ends if "builtins" in t} == {"boundary"}

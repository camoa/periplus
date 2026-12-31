"""The type syntax of Python 3.12: a `type` statement and a type parameter name a thing here."""

from pathlib import Path

from test_demo_a_support import edges, mapped, nodes, pin, plant

CODE = """type Fn = object
type Pairs[K] = dict[K, int]


def use(fn: Fn, pairs: Pairs) -> Fn: ...


def same[T: int, *Ts](x: T) -> T: ...


class Box[U]:
    def get(self) -> U: ...

    def turn[V](self, v: V) -> V: ...


def missing(x: Nowhere) -> int: ...
"""


def test_a_type_statement_and_a_type_parameter_end_nothing_unresolved(tmp_path: Path) -> None:
    plant(tmp_path, {"shop/__init__.py": "", "shop/a.py": CODE})
    pin(tmp_path, "python_basic@0.1.3")
    document = mapped(tmp_path)
    ids = nodes(document)
    assert ids["py.variable::shop.a.Fn"]["state"] == "mapped"
    assert ids["py.variable::shop.a.Pairs"]["state"] == "mapped"
    assert ("py_defined_in", "py.variable::shop.a.Fn", "py::shop.a") in edges(document)
    assert {i for i, n in ids.items() if n["state"] == "unresolved"} == {"py::shop.a.Nowhere"}

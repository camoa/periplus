"""The short names and owners a printed slice uses, each table built once a run."""

from __future__ import annotations

import re

import pytest
from _navigate import _node

from periplus.navigate.mapfile import MapIndex
from periplus.navigate.names import Names

NODES = [
    _node("t.class::app.Box", "t.class", "referenced"),
    _node("u.class::app.Box", "u.class", line=1),
    _node("v.class::app.Box", "v.class", line=1),
    _node("t.method::app.Box::open", "t.method", line=2),
    _node("t.method::app.Bin::open", "t.method", line=3),
    _node("t.method::lib-x.y_z::go", "t.method", line=4),
    _node("w.x::a..b", "w.x", line=5),
    _node("w.x::c-b", "w.x", line=6),
]


def _names() -> Names:
    return Names(MapIndex({"nodes": NODES, "edges": []}))


def test_an_owner_is_the_mapped_node_of_that_name_with_the_smallest_id() -> None:
    names = _names()

    assert names.owner("t.method::app.Box::open") == "u.class::app.Box"
    assert names.owner("t.method::app.Bin::open") is None
    assert names.owner("t.class::app.Box") is None


def test_a_short_name_is_the_shortest_unique_tail_that_keeps_the_name_whole() -> None:
    names = _names()

    assert names.short("t.method::app.Box::open") == "app.Box::open"
    assert names.short("t.method::lib-x.y_z::go") == "go"
    assert names.short("u.class::app.Box") == "u.class::app.Box"
    assert names.short("w.x::a..b") == "a..b"


def test_a_short_name_does_not_start_inside_a_bracketed_part() -> None:
    names = Names(
        MapIndex(
            {
                "nodes": [
                    _node("p.path::/node/{id}", "p.path", line=1),
                    _node("p.path::/api/posts/{}", "p.path", line=2),
                    _node("p.call::run(arg)", "p.call", line=3),
                ],
                "edges": [],
            }
        )
    )

    assert names.short("p.path::/node/{id}") == "/node/{id}"
    assert names.short("p.path::/api/posts/{}") == "/api/posts/{}"
    assert names.short("p.call::run(arg)") == "run(arg)"


def test_a_short_name_does_not_start_inside_square_brackets() -> None:
    names = Names(
        MapIndex(
            {
                "nodes": [
                    _node("p.key::settings[form.id]", "p.key", line=1),
                    _node("p.key::list[0].name", "p.key", line=2),
                ],
                "edges": [],
            }
        )
    )

    assert names.short("p.key::settings[form.id]") == "settings[form.id]"
    assert names.short("p.key::list[0].name") == "list[0].name"


def _scanned(name: str) -> set[str]:
    """The tails a cut may start, each checked by its own scan for a bracket it never opened."""
    kept = {name}
    for cut in re.finditer(r"\W(?=\w)", name):
        tail, depth = name[cut.end() :], {"{": 0, "(": 0, "[": 0}
        for character in tail:
            if character in depth:
                depth[character] += 1
            elif character in "})]":
                opening = {"}": "{", ")": "(", "]": "["}[character]
                depth[opening] -= 1
                if depth[opening] < 0:
                    break
        else:
            kept.add(tail)
    return kept


@pytest.mark.parametrize(
    "node_id",
    [
        "p.x::a/{b}/c",
        "p.x::f(a, g(b), [c])::h",
        "p.x::a]b(c{d)e}f[g",
        "p.x::{{a}}}b.c((d)",
        "p.x::m[a[b]c].d(e).f",
        "p.x::)(][}{.a",
        "p.x::q.a).b(c",
        "p.x::q.a]x[y.z",
        "p.x::" + "a(b.[c{d" * 50 + "}])" * 50,
    ],
)
def test_the_tails_are_those_a_scan_of_each_tail_keeps(node_id: str) -> None:
    assert Names._tail_set(node_id) == _scanned(node_id.split("::", 1)[-1])

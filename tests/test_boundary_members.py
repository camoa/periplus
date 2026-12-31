"""A boundary group's ``members`` and ``names_from``: a name inside a listed one is listed with it,
and a node the project's own files give names a package that is outside."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_boundary import RULES, SHAPE, TYPES, _nodes, _run

from periplus.map import MapReport

SOURCE = """\
<?php

namespace App;

class Mine extends \\Fw\\Deep\\Base {}

class Near extends \\Fwx\\Base {}

class Kit extends \\App\\Lib\\Kit {}

class Yours extends \\Other\\Plain {}
"""

GROUP = """\
boundary:
  framework:
    type: own.class_like
    ancestry: [inherits]
    names: {{Fw: ~}}
{extra}"""

MEMBERS = "    members: [{type: own.class_like, separator: '\\'}]\n"
FROM = "    names_from: [own.package]\n"

PACKAGE = """\
- {name: own.package, id_namespace: own.package, internal: true}
"""
#: A function names a package here, as an entry of a dependency file does.
PACKAGE_RULE = """\
- rule: package
  reads: file
  in: [code]
  match: {declaration: function_definition, name_child: name, filetype: php}
  id: {from: qualified_name}
  emits: [{node: {type: own.package}}]
  confidence: declared
"""


def _map(root: Path, extra: str, source: str = SOURCE, rule: str = "") -> MapReport:
    types = TYPES.replace("edge_kinds:", PACKAGE + "edge_kinds:")
    return _run(
        root, boundary=GROUP.format(extra=extra), types=types, source=source, rules=RULES + rule
    )


def _state(root: Path, name: str) -> str:
    return str(_nodes(root)[f"own.type::{name}"]["state"])


def test_a_name_inside_a_listed_one_is_a_boundary_with_members(tmp_path: Path) -> None:
    report = _map(tmp_path, MEMBERS)
    assert report.problems == (), report
    node = _nodes(tmp_path)["own.type::Fw\\Deep\\Base"]
    assert (node["state"], node["type"]) == ("boundary", "own.class_like"), node
    assert [row["rule"] for row in node["provenance"]] == ["boundary.framework"]
    # The separator ends the listed name: Fwx is another name, not a member of Fw.
    assert _state(tmp_path, "Fwx\\Base") == "referenced"
    assert _state(tmp_path, "Other\\Plain") == "referenced"


def test_without_members_only_the_listed_name_itself_is_a_boundary(tmp_path: Path) -> None:
    _map(tmp_path, "")
    assert _state(tmp_path, "Fw\\Deep\\Base") == "referenced"


def test_a_name_a_found_node_gives_is_listed_too(tmp_path: Path) -> None:
    source = SOURCE + "\nfunction Lib() {}\n"
    report = _map(tmp_path, MEMBERS + FROM, source, PACKAGE_RULE)
    assert report.problems == (), report
    assert _state(tmp_path, "App\\Lib\\Kit") == "boundary"
    assert _state(tmp_path, "Fw\\Deep\\Base") == "boundary"
    assert _state(tmp_path, "Other\\Plain") == "referenced"


@pytest.mark.parametrize(
    ("extra", "said"),
    [
        ("    members: [{type: own.gone, separator: '.'}]\n", "the members type own.gone"),
        ("    names_from: [own.gone]\n", "the names_from type own.gone"),
    ],
)
def test_an_undeclared_type_is_refused(tmp_path: Path, extra: str, said: str) -> None:
    report = _map(tmp_path, extra)
    (problem,) = report.problems
    assert said in problem.message and SHAPE in problem.message, problem

"""A node type's ``place_in_id``: the map writes an id that stays when the code only moves, in place
of one a rule built from the line and column it found the thing at."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from periplus.map import MapReport, run
from periplus.preflight import check_runtime_dependencies

PACK = """\
pack: yard
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    fleet:
      endings: [fleet]
      reader: text
"""
RULES = r"""node_types:
- {name: yard.dock, id_namespace: yard.dock}
- name: yard.crane
  id_namespace: yard.crane
  place_in_id: {text: '^:\d+$', written: '{holder}|crane#{ordinal}', holder: [crane_at]}
- name: yard.route
  id_namespace: yard.route
  place_in_id: {text: '^\d+(?=\|)', written: '{holder}', holder: [route_by, route_at]}
- {name: yard.load, id_namespace: yard.load}
edge_kinds:
- {kind: crane_at, from: yard.crane, to: yard.dock}
- {kind: route_at, from: yard.route, to: yard.dock}
- {kind: route_by, from: yard.route, to: yard.crane}
- {kind: load_of, from: yard.load, to: yard.crane}
rules:
- rule: dock
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^dock (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: yard.dock}}]
  confidence: declared
- rule: crane
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^crane (?<dock>\w+)?'}
  id: {template: ':{line}'}
  emits:
  - node: {type: yard.crane}
  confidence: declared
- rule: crane_joined
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^crane (?<dock>\w+)?'}
  id: {template: ':{line}'}
  emits:
  - edge: {kind: crane_at, from: this_node, to: {template: '{dock}', types: [yard.dock]}}
  confidence: declared
- rule: load
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^crane \w* (?<load>\w+)'}
  id: {template: ':{line}::{load}'}
  emits:
  - node: {type: yard.load}
  confidence: declared
- rule: load_joined
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^crane \w* (?<load>\w+)'}
  id: {template: ':{line}::{load}'}
  emits:
  - edge: {kind: load_of, from: this_node, to: {template: ':{line}', types: [yard.crane]}}
  confidence: declared
- rule: route
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^route (?<dock>\w+) (?<path>\S+)'}
  id: {template: '{line}|{path}'}
  emits:
  - node: {type: yard.route}
  confidence: declared
- rule: route_joined
  reads: file
  in: [yard]
  match: {file: '*', filetype: fleet, text: '(?m)^route (?<dock>\w+) (?<path>\S+)'}
  id: {template: '{line}|{path}'}
  emits:
  - edge: {kind: route_at, from: this_node, to: {template: '{dock}', types: [yard.dock]}}
  confidence: declared
"""
FLEET = """\
dock north
dock south
crane north steel
crane south
crane north
route north /a
route north /b
route south /a
route north /a
"""


def _map(root: Path, fleet: str = FLEET, rules: str = RULES) -> MapReport:
    pack = root / ".periplus" / "packs" / "yard@0.0.1"
    (pack / "rules").mkdir(parents=True)
    (root / ".periplus" / "settings.yml").write_text("periplus_version: 0\npacks: [yard@0.0.1]\n")
    (pack / "pack.yaml").write_text(PACK)
    (pack / "rules" / "yard.yaml").write_text(rules)
    (root / "yard").mkdir()
    (root / "yard" / "one.fleet").write_text(fleet)
    return run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config")},
        dependencies=check_runtime_dependencies(),
        output=Path("map.json"),
    )


def _found(root: Path, fleet: str = FLEET) -> tuple[dict[str, int], set[tuple[str, str, str]]]:
    root.mkdir()
    report = _map(root, fleet)
    assert report.problems == (), report
    document = json.loads((root / "map.json").read_text())
    return (
        {n["id"]: n["locations"][0]["line"] for n in document["nodes"]},
        {(e["kind"], e["from"], e["to"]) for e in document["edges"]},
    )


def test_a_place_is_written_as_the_holder_and_the_count_inside_it(tmp_path: Path) -> None:
    nodes, edges = _found(tmp_path / "a")

    assert nodes == {
        "yard.dock::north": 1,
        "yard.dock::south": 2,
        "yard.crane::north|crane#1": 3,
        "yard.crane::south|crane#1": 4,
        "yard.crane::north|crane#2": 5,
        "yard.load::north|crane#1::steel": 3,
        "yard.route::north|/a": 6,
        "yard.route::north|/b": 7,
        "yard.route::south|/a": 8,
        "yard.route::north|/a#2": 9,
    }
    assert ("load_of", "yard.load::north|crane#1::steel", "yard.crane::north|crane#1") in edges
    assert ("crane_at", "yard.crane::north|crane#2", "yard.dock::north") in edges


def test_code_that_only_moves_keeps_every_id(tmp_path: Path) -> None:
    before, edges = _found(tmp_path / "a")
    after, moved = _found(tmp_path / "b", "\n\n" + FLEET)

    assert set(after) == set(before)
    assert moved == edges


def test_a_thing_with_no_holder_is_counted_in_its_file(tmp_path: Path) -> None:
    nodes, _ = _found(tmp_path / "a", "crane \ncrane \n")

    assert set(nodes) == {
        "yard.crane::yard/one.fleet|crane#1",
        "yard.crane::yard/one.fleet|crane#2",
    }


@pytest.mark.parametrize(
    ("was", "given", "said"),
    [
        ("holder: [crane_at]", "holder: [lifts]", "lists the edge kind lifts, which no rutter"),
        ("{holder}|crane#{ordinal}", "{holder}|{side}", "names side"),
        ("text: '^:\\d+$'", "text: '^:(\\d+$'", "does not compile"),
        (", holder: [crane_at]", "", "names holder, and lists no holder"),
    ],
)
def test_a_place_the_engine_cannot_write_is_refused(
    tmp_path: Path, was: str, given: str, said: str
) -> None:
    assert was in RULES
    report = _map(tmp_path, rules=RULES.replace(was, given, 1))

    assert any(said in p.message for p in report.problems), report.problems
    assert not (tmp_path / "map.json").exists()

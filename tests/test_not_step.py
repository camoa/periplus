"""A map rule's ``not`` step: a candidate is refused when its side walk reaches a node, and the
walk moves on to the next candidate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_demo_a_support import plant

from periplus.map import run
from periplus.preflight import check_runtime_dependencies

MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders:
  yard: ./yard
files:
  types:
    yard:
      endings: [yard]
      reader: text
"""

#: ``class <name> [extends <parent>]`` declares a class, ``part <owner> <name>`` a member of it,
#: ``blank <owner> <name>`` marks that member as declared without a body, ``sealed <owner>
#: <name>`` marks it as closed to subclasses, and ``ask <owner> <name>`` asks a class for a member.
#: MAP is the ``match`` of the map rule under test, ``lookup``, which emits ``finds``.
RULES = r"""node_types:
- {name: own.class, id_namespace: own.class}
- {name: own.part, id_namespace: own.part}
- {name: own.blank, id_namespace: own.blank}
- {name: own.sealed, id_namespace: own.sealed}
- {name: own.ask, id_namespace: own.ask}
edge_kinds:
- {kind: inherits, from: own.class, to: own.class}
- {kind: finds, from: own.ask, to: own.part}
rules:
- rule: class
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^class (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.class}}]
  confidence: declared
- rule: class_extends
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^class (?<name>\w+) extends (?<parent>\w+)'}
  id: {from: {capture: name}}
  emits: [{edge: {kind: inherits, from: this_node, to: {from: {capture: parent}}}}]
  confidence: declared
- rule: part
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^part (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: own.part}}]
  confidence: declared
- rule: blank
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^blank (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: own.blank}}]
  confidence: declared
- rule: sealed
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^sealed (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: own.sealed}}]
  confidence: declared
- rule: ask
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^ask (?<owner>\w+) (?<name>\w+)'}
  id: {template: '{owner}.{name}'}
  emits: [{node: {type: own.ask}}]
  confidence: declared
- rule: lookup
  reads: map
  match:
MAP
  emits: [{edge: {kind: finds, from: this_node, to: matched_node}}]
  confidence: inferred
"""

#: The climb from the asked class to the nearest class holding the part, a ``not`` step before
#: the part. STEP is the ``not`` step.
CLIMB = r"""    node_type: own.ask
    where: [{id_matches: '^own\.ask::(?<owner>\w+)\.(?<name>\w+)$'}]
    follow:
    - node: 'own.class::{owner}'
    - ancestors: [inherits]
    - id_matches: '^own\.class::(?<declarer>\w+)$'
    - STEP
    - node: 'own.part::{declarer}.{name}'"""

SKIP_BLANK = "not: [{node: 'own.blank::{declarer}.{name}'}]"

#: Refuse a sealed part only when the walk climbed: the inner ``not`` holds on any class but the
#: asked one.
SKIP_SEALED_ABOVE = (
    r"not: [{not: [{id_matches: '^own\.class::{owner}$'}]}, "
    "{node: 'own.sealed::{declarer}.{name}'}]"
)

LINE = "class Base\npart Base go\nclass Mid extends Base\npart Mid go\nclass Leaf extends Mid\n"


def _map(
    root: Path,
    match: str,
    yard: str,
    output: str = "map.json",
    manifest: str = MANIFEST,
    rules: str = RULES,
):
    """The report and map of one run, the map rule's ``match`` given as indented YAML lines."""
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": manifest,
            ".periplus/packs/own@0.0.1/rules/own.yaml": rules.replace("MAP", match),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": yard,
        },
    )
    report = run(
        start=root,
        env={"PERIPLUS_CONFIG_DIR": str(root / "config-dir")},
        dependencies=check_runtime_dependencies(),
        output=Path(output),
    )
    document = json.loads((root / output).read_text()) if report.map_path else {}
    return report, document


def _finds(document) -> list[tuple[str, str]]:
    return sorted((e["from"], e["to"]) for e in document.get("edges", []) if e["kind"] == "finds")


def _refused(report) -> list[str]:
    return [p.message for p in report.problems if "lookup" in p.message]


def _clean(report) -> None:
    assert report.problems == () and report.not_executed == (), report


# A refused candidate: the walk moves on to the next one.


def test_a_refused_candidate_passes_to_the_next_ancestor(tmp_path: Path) -> None:
    yard = LINE + "blank Mid go\nask Leaf go\n"
    report, doc = _map(tmp_path, CLIMB.replace("STEP", SKIP_BLANK), yard)
    _clean(report)
    assert _finds(doc) == [("own.ask::Leaf.go", "own.part::Base.go")]


def test_a_candidate_the_side_walk_does_not_reach_is_kept(tmp_path: Path) -> None:
    yard = LINE + "blank Base go\nask Leaf go\n"
    report, doc = _map(tmp_path, CLIMB.replace("STEP", SKIP_BLANK), yard)
    _clean(report)
    assert _finds(doc) == [("own.ask::Leaf.go", "own.part::Mid.go")]


def test_every_candidate_refused_reaches_nothing(tmp_path: Path) -> None:
    yard = LINE + "blank Mid go\nblank Base go\nask Leaf go\n"
    report, doc = _map(tmp_path, CLIMB.replace("STEP", SKIP_BLANK), yard)
    _clean(report)
    assert _finds(doc) == []


def test_a_not_inside_a_not_tells_the_start_from_a_class_climbed_to(tmp_path: Path) -> None:
    yard = (
        "class Base\npart Base go\nsealed Base go\nclass Leaf extends Base\n"
        "ask Leaf go\nask Base go\n"
    )
    report, doc = _map(tmp_path, CLIMB.replace("STEP", SKIP_SEALED_ABOVE), yard)
    _clean(report)
    assert _finds(doc) == [("own.ask::Base.go", "own.part::Base.go")]


def test_a_not_runs_inside_try_and_unless(tmp_path: Path) -> None:
    match = (
        r"""    node_type: own.ask
    where: [{id_matches: '^own\.ask::(?<owner>\w+)\.(?<name>\w+)$'}]
    follow:
    - node: 'own.class::{owner}'
    - try:
      - ancestors: [inherits]
      - id_matches: '^own\.class::(?<declarer>\w+)$'
      - """
        + SKIP_BLANK
        + """
      - node: 'own.part::{declarer}.{name}'
    unless: [[{node: 'own.class::{owner}'}, {not: [{edge: inherits}]}]]"""
    )
    yard = LINE + "blank Mid go\nask Leaf go\nask Base go\n"
    report, doc = _map(tmp_path, match, yard)
    _clean(report)
    assert _finds(doc) == [("own.ask::Leaf.go", "own.part::Base.go")]


def test_an_edge_attribute_step_inside_not_reads_the_values_the_file_rules_wrote(
    tmp_path: Path,
) -> None:
    # Leaf and Mid each climb an inherits edge that carries a via value, so both are refused.
    rules = RULES.replace(
        "to: {from: {capture: parent}}}}]",
        "to: {from: {capture: parent}}, attributes: {via: {template: '{parent}'}}}}]",
    )
    step = "not: [{edge: inherits}, {edge_attribute: via}]"
    report, doc = _map(tmp_path, CLIMB.replace("STEP", step), LINE + "ask Leaf go\n", rules=rules)
    _clean(report)
    assert _finds(doc) == [("own.ask::Leaf.go", "own.part::Base.go")]


def test_a_name_an_in_table_step_inside_not_gives_may_be_captured_after_it(
    tmp_path: Path,
) -> None:
    match = r"""    node_type: own.ask
    where: [{id_matches: '^own\.ask::(?<owner>\w+)\.(?<name>\w+)$'}]
    follow:
    - not: [{in_table: {table: sorts, capture: name, value: sort}}, {node: 'own.class::Nope'}]
    - id_matches: '^own\.ask::(?<sort>\w+)\.'
    - node: 'own.part::{sort}.{name}'"""
    manifest = MANIFEST + "tables:\n  sorts: {go: own.part}\n"
    yard = "class Base\npart Base go\nask Base go\n"
    report, doc = _map(tmp_path, match, yard, manifest=manifest)
    _clean(report)
    assert _finds(doc) == [("own.ask::Base.go", "own.part::Base.go")]


def test_two_runs_give_the_same_map(tmp_path: Path) -> None:
    yard = LINE + "blank Mid go\nask Leaf go\n"
    _map(tmp_path, CLIMB.replace("STEP", SKIP_BLANK), yard, "one.json")
    _map(tmp_path, CLIMB.replace("STEP", SKIP_BLANK), yard, "two.json")
    assert (tmp_path / "one.json").read_bytes() == (tmp_path / "two.json").read_bytes()


# What is refused before any file is read.


@pytest.mark.parametrize("value", ["'not a list'", "[]"])
def test_a_not_that_is_not_a_list_of_steps_is_refused(tmp_path: Path, value: str) -> None:
    report, doc = _map(tmp_path, CLIMB.replace("STEP", "not: " + value), LINE + "ask Leaf go\n")
    assert any(m.endswith("not is not a list of follow steps") for m in _refused(report)), report
    assert _finds(doc) == []


def test_a_capture_made_inside_not_is_not_known_after_it(tmp_path: Path) -> None:
    step = (
        r"not: [{id_matches: '^own\.class::(?<inner>\w+)$'}, {node: 'own.blank::{inner}.x'}]"
        "\n    - node: 'own.class::{inner}'"
    )
    report, doc = _map(tmp_path, CLIMB.replace("STEP", step), LINE + "ask Leaf go\n")
    assert any(
        "the follow step node own.class::{inner} names inner, which no id_matches captures "
        "before it" in m
        for m in _refused(report)
    ), report
    assert _finds(doc) == []


def test_a_place_step_inside_not_is_refused(tmp_path: Path) -> None:
    step = "not: [{edge: inherits}, {place: edge}]"
    report, _ = _map(tmp_path, CLIMB.replace("STEP", step), LINE + "ask Leaf go\n")
    assert any(m.endswith("the follow step place sits outside not") for m in _refused(report))


def test_an_undeclared_kind_inside_not_is_refused(tmp_path: Path) -> None:
    step = "not: [{edge: nowhere}]"
    report, _ = _map(tmp_path, CLIMB.replace("STEP", step), LINE + "ask Leaf go\n")
    assert any(
        "the rule lookup follows the edge kind nowhere, which neither own nor a rutter it depends "
        "on declares" in m
        for m in _refused(report)
    ), report

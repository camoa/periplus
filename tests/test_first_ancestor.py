"""A ``first_ancestor`` step stops at the first ancestor, in the order a class writes its bases and
the C3 merge gives, that one of its chains holds for."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_demo_a_support import map_project, mapped, plant

MANIFEST = """\
pack: own
version: 0.0.1
depends: []
folders: {yard: ./yard}
files: {types: {yard: {endings: [yard], reader: text}}}
"""

#: ``kin Name: A, B`` is a class and its bases as written, ``has Name.part`` a part it declares and
#: ``ask Name.part`` a request for a part.
RULES = r"""node_types:
- {name: own.kin, id_namespace: own.kin}
- {name: own.part, id_namespace: own.part}
- {name: own.ask, id_namespace: own.ask}
edge_attributes:
- {name: position, on: [child_of, writes_base], description: the place of the base as written}
edge_kinds:
- {kind: writes_base, from: own.kin, to: own.kin}
- {kind: child_of, from: own.kin, to: own.kin}
- {kind: in_kin, from: own.ask, to: own.kin}
- {kind: gets, from: own.ask, to: own.part}
- {kind: stops_outside, from: own.ask, to: own.kin}
rules:
- rule: kin
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^kin (?<name>\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: own.kin}}]
  confidence: declared
- rule: writes_base
  reads: file
  in: [yard]
  match:
    file: '*'
    filetype: yard
    text: '(?m)^kin (?<name>\w+): (?<bases>.+)'
    split: {group: bases, on: ',\s*'}
  id: {from: {capture: name}}
  emits:
  - edge:
      kind: writes_base
      from: this_node
      to: {template: '{bases}'}
      attributes: {position: {template: '{index}'}}
  confidence: declared
# A map rule makes the kind the climb reads, as one that joins a written base to its class does.
- rule: child_of
  reads: map
  match:
    node_type: own.kin
    follow: [{edge: writes_base}, {place: edge}, {edge_attribute: position}]
  emits:
  - edge:
      kind: child_of
      from: this_node
      to: matched_node
      attributes: {position: {template: '{position}'}}
  confidence: declared
- rule: in_kin
  reads: map
  match:
    node_type: own.ask
    where: [{id_matches: '::(?<kin>\w+)\.\w+$'}]
    follow: [{node: 'own.kin::{kin}'}]
  emits: [{edge: {kind: in_kin, from: this_node, to: matched_node}}]
  confidence: declared
- rule: part
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^has (?<part>\w+\.\w+)'}
  id: {from: {capture: part}}
  emits: [{node: {type: own.part}}]
  confidence: declared
- rule: ask
  reads: file
  in: [yard]
  match: {file: '*', filetype: yard, text: '(?m)^ask (?<ask>\w+\.\w+)'}
  id: {from: {capture: ask}}
  emits: [{node: {type: own.ask}}]
  confidence: declared
- rule: gets
  reads: map
  match:
    node_type: own.ask
    where: [{id_matches: '::(?<kin>\w+)\.(?<part>\w+)$'}]
    follow:
    - {edge: in_kin}
    - first_ancestor: STEP
    - {id_matches: '::(?<owner>\w+)$'}
    - {node: 'own.part::{owner}.{part}'}
  emits: [{edge: {kind: gets, from: this_node, to: matched_node}}]
  confidence: inferred
- rule: stops_outside
  reads: map
  match:
    node_type: own.ask
    where: [{id_matches: '::(?<kin>\w+)\.(?<part>\w+)$'}]
    follow: [{edge: in_kin}]
    unless_matched: [[{first_ancestor: STEP}, {id_matches: '^own\.kin::(?!Out)'}]]
  emits: [{edge: {kind: stops_outside, from: this_node, to: matched_node}}]
  confidence: inferred
"""

STEP = (
    "{kinds: [child_of], order: position, until: ["
    "[{id_matches: '::(?<k>\\w+)$'}, {node: 'own.part::{k}.{part}'}], "
    "[{id_matches: '::Out'}]]}"
)


def _plant(root: Path, yard: str, step: str = STEP) -> None:
    plant(
        root,
        {
            ".periplus/packs/own@0.0.1/pack.yaml": MANIFEST,
            ".periplus/packs/own@0.0.1/rules/own.yaml": RULES.replace("STEP", step),
            ".periplus/settings.yml": "periplus_version: 0\npacks: [own@0.0.1]\n",
            "yard/a.yard": yard,
        },
    )


def _gets(root: Path, yard: str) -> list[str]:
    _plant(root, yard)
    return [e["to"].split("::")[1] for e in mapped(root)["edges"] if e["kind"] == "gets"]


def test_the_ancestor_of_the_first_base_comes_before_a_second_base(tmp_path: Path) -> None:
    yard = (
        "kin Deep\nkin First: Deep\nkin Second\nkin Low: First, Second\n"
        "has Deep.p\nhas Second.p\nask Low.p\n"
    )
    assert _gets(tmp_path, yard) == ["Deep.p"]


def test_a_shared_ancestor_comes_after_every_class_below_it(tmp_path: Path) -> None:
    yard = (
        "kin Top\nkin Left: Top\nkin Right: Top\nkin Low: Left, Right\n"
        "has Top.p\nhas Right.p\nask Low.p\n"
    )
    assert _gets(tmp_path, yard) == ["Right.p"]


def test_the_walk_stops_at_the_first_ancestor_a_chain_holds_for(tmp_path: Path) -> None:
    yard = "kin Outer\nkin Second\nkin Low: Outer, Second\nhas Second.p\nask Low.p\n"
    assert _gets(tmp_path, yard) == []
    assert "stops_outside" in {e["kind"] for e in mapped(tmp_path)["edges"]}


def test_a_part_of_the_class_itself_needs_no_order_of_its_bases(tmp_path: Path) -> None:
    yard = "kin A\nkin B\nkin Low: A\nkin Low: B\nhas Low.p\nhas A.p\nask Low.p\n"
    assert _gets(tmp_path, yard) == ["Low.p"]


@pytest.mark.parametrize(
    ("mix", "part", "found"),
    [
        # A base written before the one that states two bases of one number wins whatever they are.
        ("Mix: Top", "has Mix.p\nhas X.p\n", ["Mix.p"]),
        ("Mix", "has Base.p\nhas X.p\n", ["Base.p"]),
        # X or Y may inherit from Top, so whether Top or Base comes next is not known.
        ("Mix: Top", "has Top.p\n", []),
        ("Mix: Top", "has Base.p\n", []),
        ("Mix", "has X.p\n", []),
    ],
)
def test_the_order_is_read_as_far_as_the_code_states_it(
    tmp_path: Path, mix: str, part: str, found: list[str]
) -> None:
    yard = f"kin Top\nkin {mix}\nkin X\nkin Y\nkin Base: X\nkin Base: Y\nkin Low: Mix, Base\n"
    assert _gets(tmp_path, f"{yard}{part}ask Low.p\n") == found


@pytest.mark.parametrize(
    "bases",
    [
        "kin A: B\nkin B: A\nkin Low: A\n",
        "kin A\nkin B: A\nkin Low: A, B\n",
        "kin A\nkin B\nkin Low: A\nkin Low: B\n",
    ],
)
def test_bases_the_merge_cannot_order_give_nothing(tmp_path: Path, bases: str) -> None:
    assert _gets(tmp_path, bases + "has B.p\nask Low.p\n") == []


@pytest.mark.parametrize(
    ("step", "said"),
    [
        ("{kinds: [child_of], order: position}", "until"),
        ("{kinds: [], order: position, until: [[{id_matches: a}]]}", "kinds"),
        ("{kinds: [child_of], order: position, until: [[]]}", "until"),
        ("{kinds: [child_of], order: position, until: [[{node: 'own.part::{no}'}]]}", "names no"),
        ("{kinds: [unborn], order: position, until: [[{id_matches: a}]]}", "unborn"),
        ("{kinds: [child_of], order: place, until: [[{id_matches: a}]]}", "place"),
        ("{kinds: [child_of], order: position, until: [[{place: edge}]]}", "place"),
    ],
)
def test_a_step_written_wrong_is_refused(tmp_path: Path, step: str, said: str) -> None:
    _plant(tmp_path, "kin A\nask A.p\n", step)
    report, _ = map_project(tmp_path)
    said_by = [p.message for p in report.problems] + [str(rule) for rule in report.not_executed]
    assert any(said in text for text in said_by), said_by

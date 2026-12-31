"""The type of an end no rule finds, when the end lists several: the type ``on_miss_type`` names,
else the nearest parent the listed types share. A rule that states neither is refused at load."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from test_demo_a_support import map_project, mapped, pin, plant, rutter

from periplus.errors import ExitCode

MANIFEST = """\
pack: box
version: 0.0.1
depends: []
folders: {yard: ./**}
files:
  types:
    box: {endings: [box], reader: text}
"""

LISTED = """\
boundary:
  bags:
    type: box.bag
    ancestry: [holds]
    names: {sack: ~}
"""

RULES = """\
node_types:
- {name: box.thing, id_namespace: box.thing, abstract: true}
- {name: box.cup, id_namespace: box.cup, parent: box.thing}
- {name: box.bag, id_namespace: box.bag, parent: box.thing}
- {name: box.tool, id_namespace: box.tool}
- {name: box.name, id_namespace: box.name}
- {name: box.shelf, id_namespace: box.shelf}
edge_kinds:
- {kind: holds, from: box.shelf, to: [box.thing, box.tool, box.name]}
rules:
- rule: shelf
  reads: file
  in: [yard]
  match: {file: '**', filetype: box, text: 'shelf (?<shelf>\\w+)'}
  id: {from: {capture: shelf}}
  emits: [{node: {type: box.shelf}}]
  confidence: declared
- rule: cup
  reads: file
  in: [yard]
  match: {file: '**', filetype: box, text: 'cup (?<name>\\w+)'}
  id: {from: {capture: name}}
  emits: [{node: {type: box.cup}}]
  confidence: declared
- rule: holds
  reads: file
  in: [yard]
  match: {file: '**', filetype: box, text: 'shelf (?<shelf>\\w+) holds (?<name>\\w+)'}
  id: {from: {capture: shelf}}
  emits: [{edge: {kind: holds, from: this_node, to: {from: {capture: name}, END}}}]
  confidence: declared
"""

YARD = "cup mug\nshelf a holds mug\nshelf b holds sack\n"


def _project(root: Path, end: str, rules: str = RULES) -> None:
    rutter(root, "box", MANIFEST, {"box.yaml": rules.replace("END", end)})
    pin(root, "box@0.0.1")
    plant(root, {"a.box": YARD})


def _held(document: dict[str, Any]) -> list[tuple[str, str, str]]:
    nodes = {node["id"]: node for node in document["nodes"]}
    ends = [edge["to"] for edge in document["edges"] if edge["kind"] == "holds"]
    return [(end, nodes[end]["type"], nodes[end]["state"]) for end in sorted(ends)]


def _refusal(root: Path, end: str, rules: str = RULES) -> str:
    _project(root, end, rules)
    report, document = map_project(root)
    assert document == {}
    assert [p.code for p in report.problems] == [ExitCode.RULE_NOT_EXECUTABLE], report.problems
    return report.problems[0].message


@pytest.mark.parametrize("state", ["unresolved", "referenced"])
def test_an_end_no_rule_finds_takes_the_nearest_parent_its_types_share(
    tmp_path: Path, state: str
) -> None:
    miss = ", on_miss: unresolved" if state == "unresolved" else ""
    _project(tmp_path, "types: [box.cup, box.bag]" + miss)
    assert _held(mapped(tmp_path)) == [
        ("box.cup::mug", "box.cup", "mapped"),
        ("box.thing::sack", "box.thing", state),
    ]


def test_an_end_no_rule_finds_takes_the_type_on_miss_type_names(tmp_path: Path) -> None:
    """The key wins over the shared parent, and one listed type may have it too."""
    for at, listed in enumerate(("types: [box.cup, box.bag]", "type: box.cup")):
        root = tmp_path / str(at)
        _project(root, f"{listed}, on_miss: unresolved, on_miss_type: box.name")
        assert _held(mapped(root)) == [
            ("box.cup::mug", "box.cup", "mapped"),
            ("box.name::sack", "box.name", "unresolved"),
        ]


def test_types_that_share_no_parent_need_on_miss_type(tmp_path: Path) -> None:
    message = _refusal(tmp_path, "types: [box.cup, box.tool], on_miss: unresolved")
    assert message == (
        "box/rules/box.yaml: the rule holds cannot be executed: the to end of holds lists box.cup "
        "and box.tool, which share no parent type with an id namespace, so an end no rule finds "
        "has no type: name it with on_miss_type"
    )


def test_an_on_miss_type_the_kind_does_not_allow_is_refused(tmp_path: Path) -> None:
    end = "types: [box.cup, box.bag], on_miss: unresolved, on_miss_type: box.shelf"
    assert _refusal(tmp_path, end).endswith(
        "the to end of holds names on_miss_type box.shelf, and the kind allows box.name, "
        "box.thing, box.tool there"
    )


def test_an_on_miss_type_without_a_type_is_refused(tmp_path: Path) -> None:
    assert _refusal(tmp_path, "on_miss: unresolved, on_miss_type: box.name").endswith(
        "on_miss_type needs type or types in the same end"
    )


def test_a_bare_end_takes_no_abstract_types_own_namespace(tmp_path: Path) -> None:
    """No rule finds a node of the abstract box.thing, so an id under it would find none of the
    cups the kind allows."""
    rules = RULES.replace("to: [box.thing, box.tool, box.name]", "to: box.thing")
    assert _refusal(tmp_path, "on_miss: unresolved", rules).endswith(
        "the types at the to end of holds do not share one id namespace"
    )


def test_a_map_rules_end_takes_its_miss_type_too(tmp_path: Path) -> None:
    rules = RULES + """\
- rule: again
  reads: map
  match:
    node_type: box.shelf
    where: [{id_matches: '::(?<name>\\w+)$'}]
  emits: [{edge: {kind: holds, from: this_node, to: {template: '{name}', types: [box.cup, box.tool], on_miss: unresolved, on_miss_type: box.name}}}]
  confidence: declared
"""  # noqa: E501
    _project(tmp_path, "types: [box.cup, box.bag], on_miss: unresolved", rules)
    held = _held(mapped(tmp_path))
    assert ("box.name::a", "box.name", "unresolved") in held
    assert ("box.name::b", "box.name", "unresolved") in held


def test_two_claims_on_one_end_give_the_nearest_shared_parent(tmp_path: Path) -> None:
    """One rule claims a box.big and another a box.small of one id namespace: the end states only
    what both hold, not the type that sorts first."""
    kinds = """\
- {name: box.big, parent: box.cup}
- {name: box.small, parent: box.cup}
edge_kinds:
"""
    second = """\
- rule: holds_small
  reads: file
  in: [yard]
  match: {file: '**', filetype: box, text: 'shelf (?<shelf>\\w+) holds (?<name>\\w+)'}
  id: {from: {capture: shelf}}
  emits: [{edge: {kind: holds, from: this_node, to: {from: {capture: name}, type: box.small}}}]
  confidence: declared
"""
    _project(tmp_path, "type: box.big", RULES.replace("edge_kinds:\n", kinds) + second)
    assert ("box.cup::sack", "box.cup", "referenced") in _held(mapped(tmp_path))


def test_a_name_a_boundary_group_lists_is_found_under_the_type_that_lists_it(
    tmp_path: Path,
) -> None:
    """The listing states the type, so the end takes the listed id, not the shared parent's."""
    end = "types: [box.cup, box.bag], on_miss: unresolved"
    rutter(tmp_path, "box", MANIFEST + LISTED, {"box.yaml": RULES.replace("END", end)})
    pin(tmp_path, "box@0.0.1")
    plant(tmp_path, {"a.box": YARD})
    assert ("box.bag::sack", "box.bag", "boundary") in _held(mapped(tmp_path))
